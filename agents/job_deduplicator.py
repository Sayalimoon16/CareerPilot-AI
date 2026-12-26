
import sqlite3
import hashlib
import json
import re

from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse

from agents.job_monitor import JobMonitor
from agents.job_extractor import JobExtractor


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

DB_PATH = BASE_DIR / "data" / "jobs.db"


# ==========================================
# JOB DEDUPLICATION AGENT
# ==========================================

class JobDeduplicator:

    def __init__(self):

        DB_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.initialize_database()

    # ======================================
    # DATABASE CONNECTION
    # ======================================

    def connect(self):

        return sqlite3.connect(
            str(DB_PATH),
            timeout=30
        )

    # ======================================
    # CREATE DATABASE TABLE
    # ======================================

    def initialize_database(self):

        with self.connect() as conn:

            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (

                    job_id TEXT PRIMARY KEY,

                    job_title TEXT,

                    company TEXT,

                    location TEXT,

                    apply_link TEXT,

                    source TEXT,

                    first_seen TEXT,

                    last_seen TEXT,

                    verification_status TEXT
                        DEFAULT 'Not verified',

                    notification_sent INTEGER
                        DEFAULT 0,

                    notification_date TEXT,

                    job_data TEXT
                )
            """)

            conn.commit()

        print("Job database initialized")

    # ======================================
    # NORMALIZE TEXT
    # ======================================

    def normalize_text(self, text):

        text = str(text or "").casefold()

        text = re.sub(
            r"[^\w\s]",
            " ",
            text
        )

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip()

    # ======================================
    # GENERATE UNIQUE JOB ID
    # ======================================

    def generate_job_id(self, job):

        link = job.get(
            "apply_link", ""
        ).strip()

        if link:

            parsed = urlparse(link)

            domain = parsed.hostname or ""

            path = parsed.path.rstrip("/")

            # LinkedIn unique job ID

            if (
                domain == "linkedin.com"
                or domain.endswith(".linkedin.com")
            ):

                match = re.search(
                    r"/jobs/view/(?:[^/]*-)?(\d+)$",
                    path
                )

                if match:

                    identity = (
                        f"linkedin:{match.group(1)}"
                    )

                else:

                    identity = (
                        f"{domain}{path}"
                    )

            else:

                identity = (
                    f"{domain}{path}"
                )

        else:

            # Fallback when no job link exists

            identity = "|".join([

                self.normalize_text(
                    job.get("job_title", "")
                ),

                self.normalize_text(
                    job.get("company", "")
                ),

                self.normalize_text(
                    job.get("location", "")
                ),

                self.normalize_text(
                    job.get("source", "")
                )

            ])

        return hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()

    # ======================================
    # SAVE JOB AND DETECT DUPLICATE
    # ======================================

    def save_job(self, job):

        job_id = self.generate_job_id(job)

        current_time = datetime.now(
            timezone.utc
        ).isoformat()

        job_record = dict(job)

        job_record["job_id"] = job_id

        job_data = json.dumps(
            job_record,
            ensure_ascii=False
        )

        with self.connect() as conn:

            cursor = conn.execute("""
                INSERT OR IGNORE INTO jobs (

                    job_id,
                    job_title,
                    company,
                    location,
                    apply_link,
                    source,
                    first_seen,
                    last_seen,
                    verification_status,
                    notification_sent,
                    job_data

                )

                VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (

                job_id,

                job.get("job_title", ""),

                job.get("company", ""),

                job.get("location", ""),

                job.get("apply_link", ""),

                job.get("source", ""),

                current_time,

                current_time,

                job.get(
                    "verification_status",
                    "Not verified"
                ),

                0,

                job_data

            ))

            is_new = cursor.rowcount == 1

            if not is_new:

                conn.execute("""
                    UPDATE jobs

                    SET last_seen = ?,
                        job_data = ?

                    WHERE job_id = ?
                """, (

                    current_time,

                    job_data,

                    job_id

                ))

            conn.commit()

        return is_new, job_record

    # ======================================
    # PROCESS EXTRACTED JOBS
    # ======================================

    def process_jobs(self, jobs):

        new_jobs = []

        duplicate_count = 0

        for job in jobs:

            is_new, job_record = (
                self.save_job(job)
            )

            if is_new:

                new_jobs.append(
                    job_record
                )

                print(
                    f"NEW JOB: "
                    f"{job.get('job_title', '')} "
                    f"| {job.get('company', '')}"
                )

            else:

                duplicate_count += 1

                print(
                    f"DUPLICATE: "
                    f"{job.get('job_title', '')} "
                    f"| {job.get('company', '')}"
                )

        print("\n===== DEDUPLICATION SUMMARY =====")

        print(f"Total input jobs: {len(jobs)}")

        print(f"New jobs: {len(new_jobs)}")

        print(f"Duplicate jobs: {duplicate_count}")

        return new_jobs

    # ======================================
    # GET PENDING NOTIFICATIONS
    # ======================================

    def get_pending_jobs(self):

        with self.connect() as conn:

            cursor = conn.execute("""
                SELECT job_data

                FROM jobs

                WHERE notification_sent = 0

                ORDER BY first_seen DESC
            """)

            records = cursor.fetchall()

        return [
            json.loads(record[0])
            for record in records
        ]

    # ======================================
    # MARK NOTIFICATION AS SENT
    # ======================================

    def mark_notification_sent(self, job_id):

        current_time = datetime.now(
            timezone.utc
        ).isoformat()

        with self.connect() as conn:

            cursor = conn.execute("""
                UPDATE jobs

                SET notification_sent = 1,

                    notification_date = ?

                WHERE job_id = ?
            """, (

                current_time,

                job_id

            ))

            conn.commit()

            return cursor.rowcount == 1

    # ======================================
    # DATABASE STATISTICS
    # ======================================

    def get_statistics(self):

        with self.connect() as conn:

            cursor = conn.execute("""
                SELECT

                    COUNT(*),

                    COALESCE(
                        SUM(notification_sent), 0
                    ),

                    COALESCE(
                        SUM(
                            CASE
                                WHEN notification_sent = 0
                                THEN 1
                                ELSE 0
                            END
                        ), 0
                    )

                FROM jobs
            """)

            total, notified, pending = (
                cursor.fetchone()
            )

        return {

            "total_saved_jobs": total,

            "notifications_sent": notified,

            "pending_notifications": pending

        }


# ==========================================
# TEST DUPLICATE DETECTION AGENT
# ==========================================

if __name__ == "__main__":

    try:

        print(
            "\n===== CAREERPILOT JOB DEDUPLICATOR ====="
        )

        # Step 1: Monitor job emails

        monitor = JobMonitor()

        alerts = monitor.fetch_job_alerts()

        # Step 2: Extract job details

        extractor = JobExtractor()

        jobs = extractor.process_alerts(alerts)

        # Step 3: Detect duplicate jobs

        deduplicator = JobDeduplicator()

        new_jobs = deduplicator.process_jobs(jobs)

        # Step 4: Display database statistics

        statistics = deduplicator.get_statistics()

        print("\n===== DATABASE STATISTICS =====")

        print(
            json.dumps(
                statistics,
                indent=4
            )
        )

        print("\n===== NEW JOBS =====")

        for index, job in enumerate(
            new_jobs,
            start=1
        ):

            print(
                f"{index}. "
                f"{job.get('job_title', '')} "
                f"| {job.get('company', '')}"
            )

        if not new_jobs:

            print("No new jobs found.")

        if extractor.failed_emails:

            print(
                "\nCompleted with extraction errors."
            )

            raise SystemExit(1)

        print(
            "\nDuplicate detection completed successfully."
        )

    except Exception as e:

        print(
            f"\nDeduplication failed: "
            f"{type(e).__name__}"
        )

        raise SystemExit(1)
