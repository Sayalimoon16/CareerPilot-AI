
import os
import ssl
import smtplib

from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()


# ==========================================
# GMAIL NOTIFICATION AGENT
# ==========================================

class GmailNotifier:

    def __init__(self):

        self.sender = os.getenv("GMAIL_EMAIL")

        self.password = os.getenv(
            "GMAIL_APP_PASSWORD", ""
        ).replace(" ", "")

        self.receiver = os.getenv(
            "GMAIL_RECEIVER"
        ) or self.sender

        self.smtp_server = "smtp.gmail.com"
        self.smtp_port = 465

        if not self.sender:
            raise ValueError("Gmail email missing")

        if not self.password:
            raise ValueError("Gmail app password missing")

        if not self.receiver:
            raise ValueError("Receiver email missing")

    # ======================================
    # SEND EMAIL
    # ======================================

    def send_email(self, subject, body):

        message = EmailMessage()

        message["Subject"] = subject
        message["From"] = self.sender
        message["To"] = self.receiver

        message.set_content(body)

        context = ssl.create_default_context()

        try:

            with smtplib.SMTP_SSL(
                self.smtp_server,
                self.smtp_port,
                context=context,
                timeout=30
            ) as server:

                server.login(
                    self.sender,
                    self.password
                )

                server.send_message(message)

            print("Gmail notification sent successfully")

            return True

        except smtplib.SMTPAuthenticationError:

            print(
                "Gmail authentication failed. "
                "Check email and app password."
            )

            return False

        except (smtplib.SMTPException, OSError) as e:

            print(
                f"Email delivery failed: "
                f"{type(e).__name__}"
            )

            return False

    # ======================================
    # SEND JOB ALERT
    # ======================================

    def send_job_alert(self, job):

        title = job.get("job_title", "Unknown Role")
        company = job.get("company", "Unknown Company")
        location = job.get("location", "Not specified")
        score = job.get("skill_match_score")
        priority = job.get("recommendation", "")
        link = job.get("apply_link", "")

        score_text = (
            f"{score}%" if score is not None
            else "Not available"
        )

        matched = ", ".join(
            job.get("matched_skills", [])
        )

        missing = ", ".join(
            job.get("missing_skills", [])
        )

        subject = (
            f"New Job Alert | {title} | "
            f"{company} | Match: {score_text}"
        )

        body = f"""
Hello Sayali,

CareerPilot AI has detected a job opportunity.

========================================
JOB DETAILS
========================================

Role: {title}
Company: {company}
Location: {location}
Skill Match: {score_text}
Priority: {priority}

Experience:
{job.get("experience_status", "Not specified")}

Matched Skills:
{matched or "Not available"}

Missing Skills:
{missing or "None identified"}

Verification Status:
{job.get("verification_status", "Not verified")}

Apply Link:
{link or "Not available"}

========================================

Please review the job requirements before applying.

Regards,
CareerPilot AI Agent

This is an automated job notification.
"""

        return self.send_email(subject, body)


# ==========================================
# TEST GMAIL NOTIFICATION
# ==========================================

if __name__ == "__main__":

    notifier = GmailNotifier()

    success = notifier.send_email(

        subject="CareerPilot AI - Gmail Connection Test",

        body="""
Hello Sayali,

Your CareerPilot AI Agent is connected to Gmail.

System Status:

Resume Analysis: Working
Resume Caching: Working
Job Matching: Working

This is a test notification.

Regards,
CareerPilot AI Agent
"""
    )

    if not success:
        raise SystemExit(1)
