import argparse
import os
import re

from pathlib import Path
from dotenv import load_dotenv

from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError
)

from config import (
    NAUKRI_LOGIN_URL,
    NAUKRI_PROFILE_URL,
    RESUME_FILE_PATH
)

load_dotenv(Path(__file__).resolve().parent / ".env")


# ==========================================
# READ CURRENT RESUME DETAILS
# ==========================================

def read_resume_details(page):

    details = {
        "filename": None,
        "uploaded_on": None
    }

    try:

        filename = page.get_by_text(
            re.compile(
                r"^[^\r\n]+\.(pdf|docx|doc|rtf)$",
                re.IGNORECASE
            )
        ).first

        filename.wait_for(
            state="visible",
            timeout=10000
        )

        details["filename"] = (
            filename.inner_text().strip()
        )

    except PlaywrightTimeoutError:

        pass

    try:

        upload_date = page.get_by_text(
            re.compile(
                r"^Uploaded on\s+",
                re.IGNORECASE
            )
        ).first

        upload_date.wait_for(
            state="visible",
            timeout=10000
        )

        details["uploaded_on"] = (
            upload_date.inner_text().strip()
        )

    except PlaywrightTimeoutError:

        pass

    return details


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="CareerPilot Resume Updater"
    )

    parser.add_argument(
        "--upload",
        action="store_true"
    )

    args = parser.parse_args()

    print(
        "\n===== CAREERPILOT RESUME UPDATER =====\n"
    )

    allowed = (
        os.getenv(
            "NAUKRI_AUTOMATION_ALLOWED",
            "false"
        ).strip().lower() == "true"
    )

    print(f"Upload requested: {args.upload}")
    print(f"Automation enabled: {allowed}")

    if args.upload and not allowed:

        print("Automatic upload disabled.")

        return 1

    # ======================================
    # VALIDATE RESUME
    # ======================================

    resume_path = Path(RESUME_FILE_PATH)

    if not resume_path.is_file():

        print("Resume file not found.")

        return 1

    with resume_path.open("rb") as file:

        if file.read(5) != b"%PDF-":

            print("Invalid PDF file.")

            return 1

    if resume_path.stat().st_size > 2 * 1024 * 1024:

        print("Resume exceeds 2 MB limit.")

        return 1

    print("Resume file validated successfully.")

    # ======================================
    # START BROWSER
    # ======================================

    with sync_playwright() as playwright:

        browser = playwright.chromium.launch(
            headless=False
        )

        try:

            page = browser.new_page()

            page.goto(
                NAUKRI_LOGIN_URL,
                wait_until="domcontentloaded"
            )

            print(
                "Please login to your Naukri account."
            )

            input("After login, press Enter: ")

            # ==================================
            # OPEN PROFILE
            # ==================================

            page.goto(
                NAUKRI_PROFILE_URL,
                wait_until="domcontentloaded"
            )

            upload_input = page.locator("#attachCV")

            upload_input.wait_for(
                state="attached",
                timeout=30000
            )

            print("Profile accessible: True")
            print("Resume upload input found: True")

            # ==================================
            # READ EXISTING RESUME
            # ==================================

            before = read_resume_details(page)

            print("\n===== EXISTING RESUME =====")

            print(
                "Filename:",
                before["filename"] or "Unknown"
            )

            print(
                "Upload date:",
                before["uploaded_on"] or "Unknown"
            )

            # ==================================
            # DRY RUN
            # ==================================

            if not args.upload:

                print("\n===== FINAL RESULT =====")

                print("Profile modified: False")
                print("Compatibility check successful.")

                return 0

            # ==================================
            # UPLOAD RESUME
            # ==================================

            print("\nUploading resume...")

            upload_input.set_input_files(
                str(resume_path)
            )

            print("Resume file submitted.")

            # ==================================
            # CHECK SUCCESS MESSAGE
            # ==================================

            confirmation = page.get_by_text(
                re.compile(
                    r"resume uploaded successfully"
                    r"|resume updated successfully"
                    r"|upload successful",
                    re.IGNORECASE
                )
            ).first

            upload_confirmed = False

            try:

                confirmation.wait_for(
                    state="visible",
                    timeout=20000
                )

                upload_confirmed = True

                print("Upload confirmation received.")

            except PlaywrightTimeoutError:

                print(
                    "Upload confirmation message unavailable."
                )

                print("Checking saved profile...")

            # ==================================
            # VERIFY SAVED PROFILE
            # ==================================

            page.reload(
                wait_until="domcontentloaded"
            )

            try:

                page.get_by_text(
                    resume_path.name,
                    exact=True
                ).first.wait_for(
                    state="visible",
                    timeout=15000
                )

                filename_verified = True

            except PlaywrightTimeoutError:

                filename_verified = False

            after = read_resume_details(page)

            print("\n===== UPDATED RESUME =====")

            print(
                "Filename:",
                after["filename"] or "Unknown"
            )

            print(
                "Upload date:",
                after["uploaded_on"] or "Unknown"
            )

            filename_changed = bool(
                before["filename"]
                and after["filename"]
                and before["filename"] != after["filename"]
                and after["filename"] == resume_path.name
            )

            date_changed = bool(
                before["uploaded_on"]
                and after["uploaded_on"]
                and before["uploaded_on"] != after["uploaded_on"]
            )

            refresh_evidence = (
                upload_confirmed
                or filename_changed
                or date_changed
            )

            success = (
                filename_verified
                and refresh_evidence
            )

            # ==================================
            # FINAL REPORT
            # ==================================

            print("\n===== VERIFICATION SUMMARY =====")

            print(
                f"Success message received: "
                f"{upload_confirmed}"
            )

            print(
                f"Resume filename verified: "
                f"{filename_verified}"
            )

            print(
                f"Resume filename changed: "
                f"{filename_changed}"
            )

            print(
                f"Upload date changed: "
                f"{date_changed}"
            )

            print(
                f"Resume refresh evidence: "
                f"{success}"
            )

            print(
                "Other profile fields modified: False"
            )

            if success:

                print(
                    "\nResume upload verified successfully."
                )

                return 0

            print(
                "\nFresh upload could not be confirmed."
            )

            print(
                "Manual verification required."
            )

            return 1

        except Exception as error:
            print(str(error))

            print(
                f"\nOperation failed: "
                f"{type(error).__name__}"
            )

            print("Manual verification required.")

            return 1

        finally:

            browser.close()


if __name__ == "__main__":

    raise SystemExit(main())
