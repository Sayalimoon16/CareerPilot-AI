
import argparse
import json
import hashlib
import sqlite3
import re
import math

from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit

from agents.job_deduplicator import JobDeduplicator


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

JOBS_PATH = DATA_DIR / "verified_jobs.json"
PROFILE_PATH = DATA_DIR / "naukri_comparison_report.json"
STATE_PATH = DATA_DIR / "notification_state.db"
OUTPUT_PATH = DATA_DIR / "notification_report.json"

MIN_MATCH_SCORE = 60
MAX_JOBS_PER_EMAIL = 10

ALLOWED_RECOMMENDATIONS = {
    "High Priority Candidate",
    "Review Required"
}

ALLOWED_VERIFICATION_STATUSES = {
    "Active evidence"
}

ALLOWED_DOMAINS = {
    "linkedin.com",
    "www.linkedin.com",
    "naukri.com",
    "www.naukri.com"
}


# ==========================================
# NOTIFICATION PIPELINE
# ==========================================

class NotificationPipeline:

    def __init__(self, send=False):

        self.send = send

        DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        self.jobs = self.load_json(
            JOBS_PATH, list
        )

        self.profile = self.load_json(
            PROFILE_PATH, dict
        )

        self.deduplicator = JobDeduplicator()

        self.initialize_database()

        self.notifier = None

        if self.send:

            from notifications.email_alert import GmailNotifier

            self.notifier = GmailNotifier()

    # ======================================
    # LOAD JSON
    # ======================================

    def load_json(self, path, expected_type):

        if not path.exists():

            raise FileNotFoundError(
                f"File not found: {path}"
            )

        with path.open(
            "r", encoding="utf-8-sig"
        ) as file:

            data = json.load(file)

        if not isinstance(data, expected_type):

            raise ValueError(
                f"Invalid JSON structure: {path.name}"
            )

        return data

    # ======================================
    # NOTIFICATION STATE DATABASE
    # ======================================

    def initialize_database(self):

        with sqlite3.connect(STATE_PATH) as connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS notifications (
                    notification_id TEXT PRIMARY KEY,
                    notification_type TEXT NOT NULL,
                    sent_at TEXT NOT NULL
                )
            """)

    # ======================================
    # CHECK DUPLICATE NOTIFICATION
    # ======================================

    def already_sent(self, notification_id):

        with sqlite3.connect(STATE_PATH) as connection:

            result = connection.execute(
                """
                SELECT notification_id
                FROM notifications
                WHERE notification_id = ?
                """,
                (notification_id,)
            ).fetchone()

        return result is not None

    # ======================================
    # RECORD SENT NOTIFICATION
    # ======================================

    def record_notification(
        self,
        notification_id,
        notification_type
    ):

        with sqlite3.connect(STATE_PATH) as connection:

            connection.execute(
                """
                INSERT OR IGNORE INTO notifications
                VALUES (?, ?, ?)
                """,
                (
                    notification_id,
                    notification_type,
                    datetime.now(timezone.utc).isoformat()
                )
            )

    # ======================================
    # VALIDATE APPLICATION LINK
    # ======================================

    def valid_apply_link(self, link):

        if not isinstance(link, str):

            return False

        try:

            parsed = urlsplit(link.strip())

            if (
                parsed.scheme != "https"
                or parsed.hostname not in ALLOWED_DOMAINS
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in (None, 443)
            ):

                return False

            path = parsed.path.lower()

            if parsed.hostname in {
                "linkedin.com",
                "www.linkedin.com"
            }:

                return bool(
                    re.search(
                        r"/jobs/view/(?:[^/]*-)?\d+/?$",
                        path
                    )
                )

            if parsed.hostname in {
                "naukri.com",
                "www.naukri.com"
            }:

                return path.startswith(
                    "/job-listings-"
                )

            return False

        except (ValueError, TypeError):

            return False

    # ======================================
    # CHECK JOB EXPIRY
    # ======================================

    def has_valid_expiry(self, job):

        valid_through = job.get(
            "job_valid_through"
        )

        if not valid_through:

            return False

        try:

            expiry = datetime.fromisoformat(
                str(valid_through).replace(
                    "Z", "+00:00"
                )
            )

            if expiry.tzinfo is None:

                expiry = expiry.replace(
                    tzinfo=timezone.utc
                )

            return expiry >= datetime.now(
                timezone.utc
            )

        except (ValueError, TypeError):

            return False

    # ======================================
    # CHECK FRESHER ELIGIBILITY
    # ======================================

    def check_fresher_eligibility(self, job):

        if job.get("fresher_eligible") is not True:

            return False

        if job.get("senior_role") is not False:

            return False

        if job.get("role_relevant") is not True:

            return False

        if (
            job.get("experience_status")
            != "Within target range"
        ):

            return False

        if job.get("location_status") != "Preferred":

            return False

        return True

    # ======================================
    # CHECK JOB VERIFICATION
    # ======================================

    def check_verification(self, job):

        status = job.get(
            "verification_status"
        )

        if status not in ALLOWED_VERIFICATION_STATUSES:

            return False

        if not self.has_valid_expiry(job):

            return False

        return True

    # ======================================
    # FILTER RELEVANT FRESHER JOBS
    # ======================================

    def select_jobs(self):

        pending_jobs = (
            self.deduplicator.get_pending_jobs()
        )

        pending_ids = {
            job["job_id"]
            for job in pending_jobs
            if job.get("job_id")
        }

        selected = []
        seen = set()

        filter_summary = {
            "not_pending": 0,
            "duplicate": 0,
            "not_fresher_eligible": 0,
            "invalid_recommendation": 0,
            "not_verified": 0,
            "low_score": 0,
            "invalid_link": 0,
            "selected": 0
        }

        for job in self.jobs:

            job_id = job.get("job_id")

            # Check pending job

            if not job_id or job_id not in pending_ids:

                filter_summary["not_pending"] += 1

                continue

            # Prevent duplicate notifications

            if (
                job_id in seen
                or self.already_sent(f"job:{job_id}")
            ):

                filter_summary["duplicate"] += 1

                continue

            # Strict fresher filtering

            if not self.check_fresher_eligibility(job):

                filter_summary[
                    "not_fresher_eligible"
                ] += 1

                continue

            # Check recommendation

            if job.get("recommendation") not in (
                ALLOWED_RECOMMENDATIONS
            ):

                filter_summary[
                    "invalid_recommendation"
                ] += 1

                continue

            # Check active listing evidence

            if not self.check_verification(job):

                filter_summary["not_verified"] += 1

                continue

            # Check relevance score

            score = job.get(
                "relevance_score", 0
            )

            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
                or not MIN_MATCH_SCORE <= score <= 100
            ):

                filter_summary["low_score"] += 1

                continue

            # Check direct application link

            if not self.valid_apply_link(
                job.get("apply_link")
            ):

                filter_summary["invalid_link"] += 1

                continue

            selected.append(job)

            seen.add(job_id)

        # Sort best matching jobs first

        selected.sort(
            key=lambda job: (
                job.get("recommendation")
                == "High Priority Candidate",

                job.get("relevance_score", 0)
            ),
            reverse=True
        )

        selected = selected[:MAX_JOBS_PER_EMAIL]

        filter_summary["selected"] = len(selected)

        self.filter_summary = filter_summary

        # Display filtering results

        print("\n===== JOB NOTIFICATION FILTER =====")

        print(f"Total loaded jobs: {len(self.jobs)}")

        print(
            f"Not pending: "
            f"{filter_summary['not_pending']}"
        )

        print(
            f"Duplicate jobs skipped: "
            f"{filter_summary['duplicate']}"
        )

        print(
            f"Fresher eligibility not established: "
            f"{filter_summary['not_fresher_eligible']}"
        )

        print(
            f"Invalid recommendation: "
            f"{filter_summary['invalid_recommendation']}"
        )

        print(
            f"Unverified jobs skipped: "
            f"{filter_summary['not_verified']}"
        )

        print(
            f"Invalid or low match score: "
            f"{filter_summary['low_score']}"
        )

        print(
            f"Invalid application links: "
            f"{filter_summary['invalid_link']}"
        )

        print(
            f"Eligible jobs selected: "
            f"{filter_summary['selected']}"
        )

        return selected

    # ======================================
    # FORMAT SKILLS
    # ======================================

    def format_skills(self, skills):

        if not isinstance(skills, list):

            return "Not available"

        values = [
            str(skill)
            for skill in skills
            if skill
        ]

        return (
            ", ".join(values)
            if values
            else "Not available"
        )

    # ======================================
    # BUILD FRESHER JOB EMAIL
    # ======================================

    def build_job_email(self, jobs):

        lines = [
            "Hello Sayali,",
            "",
            "CareerPilot AI has identified relevant "
            "entry-level job opportunities.",
            "",
            f"Total opportunities: {len(jobs)}",
            "",
            "Target experience: 0-2 years",
            "",
            "Selection criteria:",
            "- Relevant AI, ML, Data Science or Python role",
            "- Target experience range",
            "- Preferred location",
            "- Active listing evidence",
            "- Valid application link",
            "- No duplicate notifications",
            "",
            "The relevance score is a local ranking, "
            "not an ATS score or confirmed eligibility.",
            "",
            "Please confirm all requirements before applying.",
            ""
        ]

        for index, job in enumerate(jobs, 1):

            skill_score = job.get(
                "skill_match_score"
            )

            skill_score_text = (
                f"{skill_score}%"
                if skill_score is not None
                else "Unknown"
            )

            matched_skills = self.format_skills(
                job.get("matched_skills", [])
            )

            missing_skills = self.format_skills(
                job.get("missing_skills", [])
            )

            lines.extend([
                "=" * 50,
                f"JOB {index}",
                "=" * 50,

                f"Role: "
                f"{job.get('job_title', 'Unknown')}",

                f"Company: "
                f"{job.get('company', 'Unknown')}",

                f"Location: "
                f"{job.get('location', 'Unknown')}",

                f"Experience required: "
                f"{job.get('experience') or 'Unknown'}",

                f"Experience status: "
                f"{job.get('experience_status', 'Unknown')}",

                "Target-range filter: Passed",

                f"Employment type: "
                f"{job.get('employment_type') or 'Not available'}",

                f"Posted date: "
                f"{job.get('job_posting_date') or 'Not available'}",

                f"Valid through: "
                f"{job.get('job_valid_through') or 'Not available'}",

                f"Relevance score: "
                f"{job.get('relevance_score', 0)}/100",

                f"Skill match: {skill_score_text}",

                f"Recommendation: "
                f"{job.get('recommendation', 'Review')}",

                f"Matched skills: {matched_skills}",

                f"Missing skills: {missing_skills}",

                f"Verification: "
                f"{job.get('verification_status', 'Unknown')}",

                f"Verification reason: "
                f"{job.get('verification_reason', '')}",

                f"Checked at: "
                f"{job.get('verification_checked_at', '')}",

                "",
                f"Apply link: {job.get('apply_link', '')}",
                "",
                "Note: Active listing evidence does not "
                "guarantee current availability or eligibility.",
                ""
            ])

        lines.extend([
            "",
            "Regards,",
            "CareerPilot AI Agent"
        ])

        return "\n".join(lines)

    # ======================================
    # BUILD NAUKRI PROFILE EMAIL
    # ======================================

    def build_profile_email(self):

        quality = self.profile.get(
            "recruiter_data_quality", {}
        )

        priority = self.profile.get(
            "skill_priority", {}
        )

        employment = self.profile.get(
            "employment_analysis", {}
        )

        career = self.profile.get(
            "career_profile_analysis", {}
        )

        lines = [
            "Hello Sayali,",
            "",
            "Your Naukri profile review is ready.",
            "",
            f"Recruiter confidence: "
            f"{quality.get('confidence', 'Unknown')}",

            "These are profile review suggestions only.",
            "No live Naukri changes have been made.",
            "",
            "HIGH PRIORITY SKILL SUGGESTIONS",
            "Based on configured AI role preferences:",
            ""
        ]

        high_priority = priority.get(
            "high_priority", []
        )

        if high_priority:

            for skill in high_priority:

                lines.append(f"- {skill}")

        else:

            lines.append(
                "- No new high-priority skill suggestions."
            )

        # Employment warnings

        lines.extend([
            "",
            "EMPLOYMENT WARNINGS",
            ""
        ])

        warnings = employment.get(
            "warnings", []
        )

        if warnings:

            for warning in warnings:

                lines.append(f"- {warning}")

        else:

            lines.append(
                "- No employment warnings reported."
            )

        # Preserve important information

        lines.extend([
            "",
            "INFORMATION TO PRESERVE",
            ""
        ])

        for item in self.profile.get(
            "comparisons", []
        ):

            information = item.get(
                "important_information_to_preserve",
                {}
            )

            if not isinstance(information, dict):

                continue

            for key, value in information.items():

                lines.append(
                    f"- {item.get('field', 'Profile')}: "
                    f"{key}: {value}"
                )

        # Career recommendations

        lines.extend([
            "",
            "CAREER PROFILE RECOMMENDATIONS",
            ""
        ])

        recommendations = career.get(
            "recommendations", []
        )

        if recommendations:

            for recommendation in recommendations:

                lines.append(
                    f"- {recommendation}"
                )

        else:

            lines.append(
                "- No additional recommendations."
            )

        lines.extend([
            "",
            "Review all skills and employment details "
            "before updating your profile.",
            "",
            "Only add skills that you actually possess.",
            "",
            "Regards,",
            "CareerPilot AI Agent"
        ])

        return "\n".join(lines)

    # ======================================
    # PROFILE NOTIFICATION HASH
    # ======================================

    def profile_notification_id(self, body):

        digest = hashlib.sha256(
            body.encode("utf-8")
        ).hexdigest()

        return f"profile:{digest}"

    # ======================================
    # SAVE EXECUTION REPORT
    # ======================================

    def save_report(self, report):

        OUTPUT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temp_path = OUTPUT_PATH.with_suffix(
            ".tmp"
        )

        with temp_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(OUTPUT_PATH)

    # ======================================
    # EXECUTE NOTIFICATION PIPELINE
    # ======================================

    def run(self):

        jobs = self.select_jobs()

        profile_body = self.build_profile_email()

        profile_id = self.profile_notification_id(
            profile_body
        )

        profile_pending = not self.already_sent(
            profile_id
        )

        report = {

            "generated_at":
                datetime.now(timezone.utc).isoformat(),

            "dry_run": not self.send,

            "total_loaded_jobs": len(self.jobs),

            "selected_jobs": len(jobs),

            "job_notifications_sent": 0,

            "profile_notification_pending":
                profile_pending,

            "profile_notification_sent": False,

            "filter_summary": self.filter_summary,

            "live_naukri_profile_updated": False,

            "automatic_job_application": False,

            "errors": []
        }

        print("\n===== NOTIFICATION PIPELINE =====")

        print(f"Dry run: {not self.send}")

        print(f"Total loaded jobs: {len(self.jobs)}")

        print(f"Selected jobs: {len(jobs)}")

        print(
            f"Profile notification pending: "
            f"{profile_pending}"
        )

        # ==================================
        # SEND FRESHER JOB NOTIFICATIONS
        # ==================================

        if jobs:

            job_body = self.build_job_email(jobs)

            print("\n===== JOB EMAIL PREVIEW =====")

            print(
                f"Prepared email for {len(jobs)} "
                "eligible opportunities."
            )

            if self.send:

                try:

                    success = self.notifier.send_email(
                        subject=(
                            f"CareerPilot AI | "
                            f"{len(jobs)} Fresher Job Opportunities"
                        ),
                        body=job_body
                    )

                    if success:

                        for job in jobs:

                            job_id = job["job_id"]

                            self.record_notification(
                                f"job:{job_id}",
                                "job"
                            )

                            self.deduplicator.mark_notification_sent(
                                job_id
                            )

                            report[
                                "job_notifications_sent"
                            ] += 1

                        print(
                            "Fresher job email sent successfully."
                        )

                    else:

                        report["errors"].append(
                            "Job email delivery failed."
                        )

                except Exception as error:

                    report["errors"].append(
                        f"Job notification error: "
                        f"{type(error).__name__}"
                    )

            else:

                print(
                    "Dry run: Job email was not sent."
                )

        else:

            print(
                "\nNo new eligible fresher job notifications."
            )

        # ==================================
        # SEND PROFILE NOTIFICATIONS
        # ==================================

        if profile_pending:

            print("\n===== PROFILE EMAIL PREVIEW =====")

            print(
                "New profile recommendation email prepared."
            )

            if self.send:

                try:

                    success = self.notifier.send_email(
                        subject=(
                            "CareerPilot AI | "
                            "Naukri Profile Recommendations"
                        ),
                        body=profile_body
                    )

                    if success:

                        self.record_notification(
                            profile_id,
                            "profile"
                        )

                        report[
                            "profile_notification_sent"
                        ] = True

                        print(
                            "Profile recommendation email sent."
                        )

                    else:

                        report["errors"].append(
                            "Profile email delivery failed."
                        )

                except Exception as error:

                    report["errors"].append(
                        f"Profile notification error: "
                        f"{type(error).__name__}"
                    )

            else:

                print(
                    "Dry run: Profile email was not sent."
                )

        else:

            print(
                "\nProfile recommendations already notified."
            )

        # ==================================
        # SAVE FINAL REPORT
        # ==================================

        self.save_report(report)

        print("\n===== NOTIFICATION SUMMARY =====")

        print(
            f"Total loaded jobs: "
            f"{report['total_loaded_jobs']}"
        )

        print(
            f"Eligible jobs selected: "
            f"{report['selected_jobs']}"
        )

        print(
            f"Job notifications sent: "
            f"{report['job_notifications_sent']}"
        )

        print(
            f"Profile notification sent: "
            f"{report['profile_notification_sent']}"
        )

        print(
            f"Errors: {len(report['errors'])}"
        )

        if report["errors"]:

            print("\n===== ERRORS =====")

            for error in report["errors"]:

                print(f"- {error}")

        print("\n===== SAFETY STATUS =====")

        print("Strict fresher filtering: Enabled")

        print("Active listing evidence required: Enabled")

        print("Duplicate notification prevention: Enabled")

        print("Live Naukri profile update: Disabled")

        print("Automatic job application: Disabled")

        print(
            "\nOutput: data/notification_report.json"
        )

        return report


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--send",
        action="store_true",
        help="Send actual Gmail notifications"
    )

    args = parser.parse_args()

    print(
        "\n===== CAREERPILOT NOTIFICATION PIPELINE ====="
    )

    pipeline = NotificationPipeline(
        send=args.send
    )

    report = pipeline.run()

    if report["errors"]:

        raise SystemExit(1)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nError: {type(error).__name__}: {error}"
        )

        raise SystemExit(1)
