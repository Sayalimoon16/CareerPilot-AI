import os
import ssl
import imaplib
import email
import json
import re
import html

from email.header import decode_header
from email.utils import parsedate_to_datetime, parseaddr
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

load_dotenv()


# ==========================================
# JOB MONITORING AGENT
# ==========================================

class JobMonitor:

    def __init__(self):

        # Gmail account for reading job alerts

        self.gmail_email = os.getenv("JOB_SOURCE_EMAIL")

        self.gmail_password = os.getenv(
            "JOB_SOURCE_APP_PASSWORD", ""
        ).replace(" ", "")

        self.imap_server = "imap.gmail.com"
        self.imap_port = 993

        self.lookback_hours = int(
            os.getenv("JOB_ALERT_LOOKBACK_HOURS", "24")
        )

        self.monitor_interval = int(
            os.getenv("JOB_MONITOR_INTERVAL_MINUTES", "5")
        )

        self.sources = {
            "Naukri": "naukri.com",
            "LinkedIn": "linkedin.com"
        }

        if not self.gmail_email:

            raise ValueError(
                "JOB_SOURCE_EMAIL is missing in .env"
            )

        if not self.gmail_password:

            raise ValueError(
                "JOB_SOURCE_APP_PASSWORD is missing in .env"
            )

        if len(self.gmail_password) != 16:

            raise ValueError(
                "Gmail App Password must contain 16 characters"
            )

        if self.lookback_hours <= 0:

            raise ValueError(
                "Lookback hours must be greater than zero"
            )

    # ======================================
    # DECODE EMAIL SUBJECT
    # ======================================

    def decode_subject(self, subject):

        parts = decode_header(subject or "")

        decoded = []

        for content, encoding in parts:

            if isinstance(content, bytes):

                try:

                    decoded.append(
                        content.decode(
                            encoding or "utf-8",
                            errors="replace"
                        )
                    )

                except LookupError:

                    decoded.append(
                        content.decode(
                            "utf-8",
                            errors="replace"
                        )
                    )

            else:

                decoded.append(content)

        return "".join(decoded)

    # ======================================
    # EXTRACT EMAIL BODY
    # ======================================

    def extract_body(self, message):

        plain_parts = []
        html_parts = []

        for part in message.walk():

            if part.get_content_disposition() == "attachment":
                continue

            content_type = part.get_content_type()

            if content_type not in [
                "text/plain",
                "text/html"
            ]:
                continue

            payload = part.get_payload(decode=True)

            if not payload:
                continue

            try:

                text = payload.decode(
                    part.get_content_charset() or "utf-8",
                    errors="replace"
                )

            except LookupError:

                text = payload.decode(
                    "utf-8",
                    errors="replace"
                )

            if content_type == "text/plain":

                plain_parts.append(text)

            else:

                html_parts.append(text)

        return "\n".join(plain_parts + html_parts)

    # ======================================
    # EXTRACT EMAIL LINKS
    # ======================================

    def extract_links(self, text):

        text = html.unescape(text)

        links = re.findall(
            r'https?://[^\s<>"\']+',
            text
        )

        links = [
            link.rstrip(".,);]")
            for link in links
        ]

        return list(dict.fromkeys(links))

    # ======================================
    # VALIDATE SENDER DOMAIN
    # ======================================

    def validate_sender(self, sender, domain):

        sender_address = parseaddr(sender)[1].lower()

        if "@" not in sender_address:
            return False

        sender_domain = sender_address.rsplit("@", 1)[-1]

        return (
            sender_domain == domain
            or sender_domain.endswith("." + domain)
        )


    # ======================================
    # FILTER RELEVANT JOB EMAILS
    # ======================================

    def is_relevant_email(self, subject):

        subject = " ".join(
            subject.casefold().split()
        )

        blocked_keywords = [
            "otp",
            "verification code",
            "security alert",
            "password",
            "sign-in",
            "login",
            "logging in",
            "application was sent",
            "your application to",
            "application submitted",
            "application confirmation",
            "application received",
            "i want to connect",
            "connection request",
            "accepted your invitation",
            "popular in your network",
            "hired near you",
            "profile views",
            "people you may know",
            "premium subscription",
            "unsubscribe"
        ]

        if any(
            keyword in subject
            for keyword in blocked_keywords
        ):
            return False

        job_keywords = [
            "job alert",
            "new jobs",
            "job opportunity",
            "job opening",
            "jobs for you",
            "hiring",
            "urgent requirement",
            "vacancy",
            "recruitment",
            "recently posted",
            "walk-in",
            "ai engineer",
            "ai developer",
            "ai automation",
            "ai & data",
            "artificial intelligence",
            "machine learning",
            "deep learning",
            "generative ai",
            "genai",
            "agentic ai",
            "python developer",
            "data scientist",
            "data analyst",
            "data science",
            "computer vision",
            "nlp engineer",
            "software engineer",
            "internship",
            "trainee",
            "rag",
            "llm",
            "ai/ml",
            "job recommendation",
            "jobs matching"
        ]

        return any(
            re.search(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", subject)
            for keyword in job_keywords
        )

    # ======================================
    # FETCH JOB ALERT EMAILS
    # ======================================

    def fetch_job_alerts(self):

        alerts = []

        cutoff = (
            datetime.now(timezone.utc)
            - timedelta(hours=self.lookback_hours)
        )

        # IMAP SINCE works at date-level precision

        since_date = (
            cutoff - timedelta(days=1)
        ).strftime("%d-%b-%Y")

        print("\nConnecting to Gmail inbox...")

        print("Source account configured")

        print(
            f"Checking last {self.lookback_hours} hours"
        )

        context = ssl.create_default_context()

        with imaplib.IMAP4_SSL(
            self.imap_server,
            self.imap_port,
            ssl_context=context,
            timeout=30
        ) as mail:

            # Gmail authentication

            mail.login(
                self.gmail_email,
                self.gmail_password
            )

            print("Gmail authentication successful")

            # Open inbox in read-only mode

            status, _ = mail.select(
                "INBOX",
                readonly=True
            )

            if status != "OK":

                raise RuntimeError(
                    "Cannot open Gmail inbox"
                )

            # Search each job source

            for source, domain in self.sources.items():

                print(
                    f"\nChecking {source} job alerts..."
                )

                status, data = mail.uid(
                    "search",
                    None,
                    f'(SINCE {since_date} FROM "{domain}")'
                )

                if status != "OK":

                    raise RuntimeError(
                        f"Search failed for {source}"
                    )

                if not data or not data[0]:

                    print(f"No emails found for {source}")

                    continue

                email_ids = data[0].split()

                print(
                    f"{source} candidate emails: "
                    f"{len(email_ids)}"
                )

                # Fetch candidate emails

                for email_id in reversed(email_ids):

                    status, response = mail.uid(
                        "fetch",
                        email_id,
                        "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE MESSAGE-ID)])"
                    )

                    if status != "OK":
                        continue

                    for item in response:

                        if not isinstance(item, tuple):
                            continue

                        message = email.message_from_bytes(
                            item[1]
                        )

                        subject = self.decode_subject(
                            message.get("Subject", "")
                        )

                        sender = parseaddr(
                            message.get("From", "")
                        )[1].lower()

                        # Check sender domain

                        if not self.validate_sender(
                            sender,
                            domain
                        ):
                            continue

                        # Check email date

                        try:

                            received = parsedate_to_datetime(
                                message.get("Date", "")
                            )

                            if received.tzinfo is None:

                                received = received.replace(
                                    tzinfo=timezone.utc
                                )

                            if received < cutoff:
                                continue

                        except (
                            ValueError,
                            TypeError,
                            OverflowError,
                            AttributeError
                        ):

                            continue

                        # Filter headers before fetching full email content.
                        if not self.is_relevant_email(subject):
                            continue

                        status, full_response = mail.uid(
                            "fetch", email_id, "(BODY.PEEK[])"
                        )
                        if status != "OK":
                            continue

                        raw_message = next(
                            (part[1] for part in full_response
                             if isinstance(part, tuple)), None
                        )
                        if not raw_message:
                            continue

                        message = email.message_from_bytes(raw_message)
                        body = self.extract_body(message)

                        if not body.strip():
                            continue

                        links = self.extract_links(body)

                        alert = {

                            "email_id": email_id.decode(),

                            "message_id": message.get(
                                "Message-ID", ""
                            ),

                            "source": source,

                            "subject": subject,

                            "sender": sender,

                            "date": received.isoformat(),

                            "description": body[:20000],

                            "links": links,

                            "verification_status": "Not verified"
                        }

                        alerts.append(alert)

        # Sort newest emails first

        alerts.sort(
            key=lambda alert: datetime.fromisoformat(
                alert["date"]
            ),
            reverse=True
        )

        print(
            f"\nTotal candidate alert emails: {len(alerts)}"
        )

        return alerts


# ==========================================
# TEST JOB MONITORING AGENT
# ==========================================

if __name__ == "__main__":

    try:

        print("\n===== CAREERPILOT JOB MONITOR =====")

        monitor = JobMonitor()

        alerts = monitor.fetch_job_alerts()

        print("\n===== JOB MONITOR RESULT =====\n")

        for index, alert in enumerate(alerts, start=1):

            print(f"Email Number: {index}")

            result = {

                "source": alert["source"],

                "subject": alert["subject"],

                "date": alert["date"],

                "links_found": len(alert["links"]),

                "verification_status": (
                    alert["verification_status"]
                )
            }

            print(
                json.dumps(
                    result,
                    indent=4,
                    ensure_ascii=False
                )
            )

            print("-" * 50)

        if not alerts:

            print(
                "No recent candidate alert emails found."
            )

        print(
            "\nJob monitoring completed successfully."
        )

    except imaplib.IMAP4.error:

        print("\nGmail IMAP authentication or server error.")

        print(
            "Check JOB_SOURCE_EMAIL and "
            "JOB_SOURCE_APP_PASSWORD."
        )

        raise SystemExit(1)

    except Exception as e:

        print(
            f"\nJob monitoring failed: "
            f"{type(e).__name__}"
        )

        if isinstance(e, ValueError):
            print(str(e))

        raise SystemExit(1)
