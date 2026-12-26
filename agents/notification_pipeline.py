
import argparse
import json
import hashlib
import sqlite3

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

EXCLUDED_STATUSES = {
    "Expired evidence",
    "Listing unavailable"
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

        # Correct Gmail import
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
    # NOTIFICATION STATE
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
    # SAFE APPLY LINK
    # ======================================

    def valid_apply_link(self, link):

        try:

            parsed = urlsplit(link or "")

            return (
                parsed.scheme == "https"
                and parsed.hostname in {
                    "linkedin.com",
                    "www.linkedin.com",
                    "naukri.com",
                    "www.naukri.com"
                }
                and parsed.username is None
                and parsed.password is None
                and parsed.port in (None, 443)
                and (
                    parsed.path.startswith("/jobs/view/")
                    or parsed.path.startswith("/job-listings")
                )
            )

        except ValueError:

            return False

    # ======================================
    # FILTER RELEVANT JOBS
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

        for job in self.jobs:

            job_id = job.get("job_id")

            if not job_id or job_id not in pending_ids:

                continue

            if job_id in seen:

                continue

            if self.already_sent(f"job:{job_id}"):

                continue

            if job.get("recommendation") not in (
                ALLOWED_RECOMMENDATIONS
            ):

                continue

            if job.get("verification_status") in (
                EXCLUDED_STATUSES
            ):

                continue

            score = job.get("relevance_score", 0)

            if not isinstance(score, (int, float)):

                continue

            if score < MIN_MATCH_SCORE:

                continue

            if not self.valid_apply_link(
                job.get("apply_link")
            ):

                continue

            selected.append(job)

            seen.add(job_id)

        selected.sort(
            key=lambda job: (
                job.get("verification_status")
                == "Active evidence",

                job.get("relevance_score", 0)
            ),
            reverse=True
        )

        return selected[:MAX_JOBS_PER_EMAIL]

    # ======================================
    # JOB EMAIL FORMAT
    # ======================================

    def build_job_email(self, jobs):

        lines = [
            "Hello Sayali,",
            "",
            "CareerPilot AI has identified relevant jobs.",
            "",
            f"Total opportunities: {len(jobs)}",
            "",
            "Important: Relevance score is a local ranking,",
            "not a verified eligibility or ATS score.",
            "",
            "Please confirm job availability and requirements",
            "before applying.",
            ""
        ]

        for index, job in enumerate(jobs, 1):

            status = job.get(
                "verification_status",
                "Not verified"
            )

            if status == "Active evidence":

                verification_note = (
                    "Active listing evidence found. "
                    "Availability is not guaranteed."
                )

            else:

                verification_note = (
                    "Job availability is not confirmed."
                )

            lines.extend([
                "=" * 45,
                f"JOB {index}",
                "=" * 45,

                f"Role: {job.get('job_title', 'Unknown')}",

                f"Company: {job.get('company', 'Unknown')}",

                f"Location: {job.get('location', 'Unknown')}",

                f"Relevance score: "
                f"{job.get('relevance_score', 0)}/100",

                f"Recommendation: "
                f"{job.get('recommendation', 'Review')}",

                f"Experience: "
                f"{job.get('experience_status', 'Unknown')}",

                f"Verification: {status}",

                f"Note: {verification_note}",

                f"Reason: "
                f"{job.get('verification_reason', '')}",

                f"Apply link: {job.get('apply_link', '')}",

                ""
            ])

        lines.extend([
            "Regards,",
            "CareerPilot AI Agent"
        ])

        return "\n".join(lines)

    # ======================================
    # PROFILE EMAIL FORMAT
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

        for skill in priority.get(
            "high_priority", []
        ):

            lines.append(f"- {skill}")

        lines.extend([
            "",
            "EMPLOYMENT WARNINGS",
            ""
        ])

        for warning in employment.get(
            "warnings", []
        ):

            lines.append(f"- {warning}")

        lines.extend([
            "",
            "INFORMATION TO PRESERVE",
            ""
        ])

        for item in self.profile.get(
            "comparisons", []
        ):

            for key, value in item.get(
                "important_information_to_preserve", {}
            ).items():

                lines.append(
                    f"- {item['field']}: {value}"
                )

        lines.extend([
            "",
            "CAREER PROFILE RECOMMENDATIONS",
            ""
        ])

        for recommendation in career.get(
            "recommendations", []
        ):

            lines.append(f"- {recommendation}")

        lines.extend([
            "",
            "Review all skills and employment details",
            "before updating your profile.",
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

        temp_path = OUTPUT_PATH.with_suffix(".tmp")

        with temp_path.open(
            "w", encoding="utf-8"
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

            "errors": []
        }

        print(f"Dry run: {not self.send}")

        print(f"Total loaded jobs: {len(self.jobs)}")

        print(f"Selected jobs: {len(jobs)}")

        print(
            f"Profile notification pending: "
            f"{profile_pending}"
        )

        # ==================================
        # SEND JOB NOTIFICATIONS
        # ==================================

        if jobs:

            job_body = self.build_job_email(jobs)

            print("\n===== JOB EMAIL PREVIEW =====")

            print(job_body)

            if self.send:

                success = self.notifier.send_email(
                    subject=(
                        f"CareerPilot AI | "
                        f"{len(jobs)} Job Opportunities"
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

                else:

                    report["errors"].append(
                        "Job email delivery failed."
                    )

        else:

            print(
                "\nNo new eligible job notifications."
            )

        # ==================================
        # SEND PROFILE NOTIFICATIONS
        # ==================================

        if profile_pending:

            print("\n===== PROFILE EMAIL PREVIEW =====")

            print(profile_body)

            if self.send:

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

                else:

                    report["errors"].append(
                        "Profile email delivery failed."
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
