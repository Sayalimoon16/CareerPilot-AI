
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
# NOTIFICATION PIPELINE V2
# ==========================================

from datetime import timedelta
from zoneinfo import ZoneInfo


class NotificationPipelineV2(NotificationPipeline):

    MAX_MANUAL_JOBS = 5
    MANUAL_LOOKBACK_DAYS = 7

    REVIEW_STATUSES = {
        "Active evidence",
        "Listing found",
        "Manual review",
        "Access restricted",
        "Unsupported link",
        "Not verified"
    }

    OFFICIAL_ATS_DOMAINS = {
        "jobs.lever.co",
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "jobs.ashbyhq.com"
    }

    COMPANY_DOMAINS = {
        "jobs.gartner.com",
        "soothsayeranalytics.com",
        "www.soothsayeranalytics.com"
    }

    def parse_date(self, value):

        if not value:
            return None

        try:
            date = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )

            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)

            return date.astimezone(timezone.utc)

        except (TypeError, ValueError):
            return None

    def recent_date(self, value, hours):

        date = self.parse_date(value)

        if date is None:
            return False

        age = datetime.now(timezone.utc) - date

        return timedelta(0) <= age <= timedelta(hours=hours)

    def safe_url(self, link):

        if not isinstance(link, str):
            return None

        if any(ord(char) <= 32 for char in link):
            return None

        try:
            parsed = urlsplit(link)

            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in (None, 443)
            ):
                return None

            return parsed

        except (ValueError, TypeError):
            return None

    # ======================================
    # APPLICATION LINK VALIDATION
    # ======================================

    def valid_apply_link(self, link):

        if super().valid_apply_link(link):
            return True

        parsed = self.safe_url(link)

        if parsed is None:
            return False

        domain = parsed.hostname
        path = parsed.path

        if domain == "in.linkedin.com":
            return bool(
                re.search(
                    r"/jobs/view/(?:[^/]*-)?[0-9]+/?$",
                    path
                )
            )

        if domain in self.OFFICIAL_ATS_DOMAINS:
            return len(path.strip("/").split("/")) >= 2

        if domain == "jobs.gartner.com":
            return path.startswith("/jobs/job/")

        if domain in {
            "soothsayeranalytics.com",
            "www.soothsayeranalytics.com"
        }:
            return path.startswith("/careers/") and bool(
                path.removeprefix("/careers/").strip("/")
            )

        return False

    def valid_review_link(self, link):

        if self.valid_apply_link(link):
            return True

        parsed = self.safe_url(link)

        if parsed is None:
            return False

        if parsed.hostname in {
            "jooble.org",
            "in.jooble.org",
            "www.jooble.org"
        }:
            return parsed.path.startswith(
                ("/desc/", "/jdp/")
            )

        return False

    # ======================================
    # VERIFIED FRESHER JOB FILTER
    # ======================================

    def check_fresher_eligibility(self, job):

        return (
            super().check_fresher_eligibility(job)

            and job.get("freshness_eligible") is True

            and job.get("experience_source") == "Job posting"

            and self.recent_date(
                job.get("job_posting_date"),
                24
            )
        )

    def check_verification(self, job):

        if job.get("verification_status") != "Active evidence":
            return False

        if not self.recent_date(
            job.get("verification_checked_at"), 24
        ):
            return False

        expiry = job.get("job_valid_through")

        if expiry:
            return self.has_valid_expiry(job)

        # Current official ATS listing evidence
        # can be accepted without an expiry date.
        parsed = self.safe_url(job.get("apply_link"))

        if parsed is None:
            return False

        return (
            parsed.hostname in self.OFFICIAL_ATS_DOMAINS

            and job.get("verification_reason") ==
            "Matching job ID and title found in current official public board."
        )

    def select_jobs(self):

        jobs = super().select_jobs()

        self.verified_selected_ids = {
            job["job_id"] for job in jobs
        }

        return jobs

    # ======================================
    # MANUAL REVIEW JOB FILTER
    # ======================================

    def review_date_allowed(self, job):

        hours = self.MANUAL_LOOKBACK_DAYS * 24

        posting_date = job.get("job_posting_date")

        if posting_date:
            return self.recent_date(posting_date, hours)

        # Last updated is not a posting date.
        # Avoid old aggregator records where possible.
        if job.get("date_type") in {
            "last_updated", "created_at"
        }:
            source_date = self.parse_date(job.get("source_date"))

            if source_date and not self.recent_date(
                job.get("source_date"), hours
            ):
                return False

        for field in ("collected_at", "email_date"):
            if self.recent_date(job.get(field), hours):
                return True

        return False

    def select_review_jobs(self):

        pending_ids = {
            job["job_id"]
            for job in self.deduplicator.get_pending_jobs()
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

            if job_id in self.verified_selected_ids:
                continue

            if self.already_sent(f"job:{job_id}"):
                continue

            if self.already_sent(f"review:{job_id}"):
                continue

            if job.get("role_relevant") is not True:
                continue

            if job.get("senior_role") is not False:
                continue

            if job.get("location_status") != "Preferred":
                continue

            if job.get("rejection_reasons"):
                continue

            if job.get("fresher_status") == "Rejected":
                continue

            if job.get("experience_status") == (
                "Above target experience"
            ):
                continue

            if job.get("verification_status") not in (
                self.REVIEW_STATUSES
            ):
                continue

            expiry = job.get("job_valid_through")

            if expiry and not self.has_valid_expiry(job):
                continue

            # Require at least some entry-level evidence.
            if not (
                job.get("entry_level_role") is True

                or job.get("experience_status") ==
                "Within target range"
            ):
                continue

            score = job.get("relevance_score", 0)

            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
                or not 60 <= score <= 100
            ):
                continue

            if not self.valid_review_link(
                job.get("apply_link")
            ):
                continue

            if not self.review_date_allowed(job):
                continue

            # Do not downgrade otherwise eligible verified
            # jobs just because the verified email reached
            # its maximum capacity.
            if (
                self.check_fresher_eligibility(job)

                and self.check_verification(job)

                and self.valid_apply_link(job.get("apply_link"))

                and job.get("recommendation") in
                ALLOWED_RECOMMENDATIONS
            ):
                continue

            seen.add(job_id)
            selected.append(job)

        selected.sort(
            key=lambda job: (
                job.get("verification_status") ==
                "Active evidence",

                job.get("experience_status") ==
                "Within target range",

                self.recent_date(
                    job.get("job_posting_date"), 24
                ),

                job.get("relevance_score", 0)
            ),
            reverse=True
        )

        return selected[:self.MAX_MANUAL_JOBS]

    # ======================================
    # MANUAL REVIEW EMAIL
    # ======================================

    def build_review_email(self, jobs):

        lines = [
            "Hello Sayali,",
            "",
            "CareerPilot AI found potential opportunities",
            "that need manual verification.",
            "",
            "IMPORTANT:",
            "These are not confirmed fresher openings.",
            "Check the employer, experience requirements,",
            "posting date and availability before applying.",
            "Never pay any recruitment or application fee",
            "without independently verifying its legitimacy.",
            "",
            f"Opportunities: {len(jobs)}",
            ""
        ]

        for index, job in enumerate(jobs, 1):

            lines.extend([
                "=" * 50,
                f"JOB {index} - MANUAL REVIEW",
                "=" * 50,

                f"Role: {job.get('job_title') or 'Unknown'}",

                f"Company: {job.get('company') or 'Unknown'}",

                f"Location: {job.get('location') or 'Unknown'}",

                f"Source: {job.get('source') or 'Unknown'}",

                f"Experience reported: "
                f"{job.get('experience') or 'Unknown'}",

                f"Experience status: "
                f"{job.get('experience_status') or 'Unknown'}",

                f"Experience evidence source: "
                f"{job.get('experience_source') or 'Unavailable'}",

                f"Posting date: "
                f"{job.get('job_posting_date') or 'Unknown'}",

                f"Source date: "
                f"{job.get('source_date') or 'Unavailable'}",

                f"Source date type: "
                f"{job.get('date_type') or 'Unknown'}",

                f"Relevance score: "
                f"{job.get('relevance_score', 0)}/100",

                f"Verification: "
                f"{job.get('verification_status')}",

                f"Reason: "
                f"{job.get('verification_reason') or 'Review required'}",

                "Listing link (requires manual confirmation):",

                str(job.get("apply_link", "")),

                "",
                "Relevance score is not an ATS score.",
                ""
            ])

        lines.extend([
            "Regards,",
            "CareerPilot AI Agent"
        ])

        return "\n".join(lines)

    # ======================================
    # DAILY MANUAL REVIEW STATE
    # ======================================

    def review_digest_id(self):

        today = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).date().isoformat()

        return f"review-digest:{today}"

    def record_review_digest(self, jobs, digest_id):

        sent_at = datetime.now(
            timezone.utc
        ).isoformat()

        records = [
            (
                f"review:{job['job_id']}",
                "manual_review",
                sent_at
            )
            for job in jobs
        ]

        records.append((
            digest_id,
            "manual_review_digest",
            sent_at
        ))

        with sqlite3.connect(STATE_PATH) as connection:

            connection.executemany(
                """
                INSERT OR IGNORE INTO notifications
                VALUES (?, ?, ?)
                """,
                records
            )

        # Do NOT mark the main job notification as sent.
        # A later verified alert must remain possible.

    # ======================================
    # EXECUTE V2 NOTIFICATION PIPELINE
    # ======================================

    def run(self):

        # Existing verified job alerts and profile
        # recommendation logic remain unchanged.
        report = super().run()

        digest_id = self.review_digest_id()

        digest_sent_today = self.already_sent(digest_id)

        review_jobs = (
            [] if digest_sent_today
            else self.select_review_jobs()
        )

        report["manual_review_selected"] = len(review_jobs)
        report["manual_review_notifications_sent"] = 0
        report["manual_review_digest_sent"] = False

        print("\n===== MANUAL REVIEW NOTIFICATIONS =====")

        print(
            f"Daily digest already sent: {digest_sent_today}"
        )

        print(
            f"Manual review jobs selected: {len(review_jobs)}"
        )

        for index, job in enumerate(review_jobs, 1):

            print(
                f"{index}. {job.get('job_title')} | "
                f"{job.get('company')} | "
                f"{job.get('location')}"
            )

        if review_jobs:

            body = self.build_review_email(review_jobs)

            if not self.send:

                print(
                    "Dry run: Manual review email was not sent."
                )

            else:

                try:

                    success = self.notifier.send_email(
                        subject=(
                            "CareerPilot AI | "
                            f"{len(review_jobs)} Jobs to Review"
                        ),
                        body=body
                    )

                    if success:

                        self.record_review_digest(
                            review_jobs,
                            digest_id
                        )

                        report[
                            "manual_review_notifications_sent"
                        ] = len(review_jobs)

                        report[
                            "manual_review_digest_sent"
                        ] = True

                        print(
                            "Manual review digest sent successfully."
                        )

                    else:

                        report["errors"].append(
                            "Manual review email delivery failed."
                        )

                except Exception as error:

                    report["errors"].append(
                        f"Manual review error: "
                        f"{type(error).__name__}"
                    )

        else:

            print("No new manual review notifications.")

        self.save_report(report)

        print("\n===== V2 FINAL NOTIFICATION SUMMARY =====")

        print(
            "Verified job notifications sent:",
            report["job_notifications_sent"]
        )

        print(
            "Manual review notifications sent:",
            report["manual_review_notifications_sent"]
        )

        print(
            "Profile notification sent:",
            report["profile_notification_sent"]
        )

        print("Errors:", len(report["errors"]))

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

    pipeline = NotificationPipelineV2(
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
