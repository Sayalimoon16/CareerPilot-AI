
import json
import re
import time
import requests

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_PATH = BASE_DIR / "data" / "matched_jobs.json"

OUTPUT_PATH = BASE_DIR / "data" / "verified_jobs.json"

REQUEST_TIMEOUT = 20

REQUEST_DELAY = 3

MAX_REDIRECTS = 3

ALLOWED_DOMAINS = {
    "linkedin.com",
    "www.linkedin.com",
    "naukri.com",
    "www.naukri.com"
}


# ==========================================
# JOB VERIFICATION AGENT
# ==========================================

class JobVerifier:

    def __init__(self):

        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": "CareerPilotAI/1.0",
            "Accept": "text/html,application/xhtml+xml"
        })

    # ======================================
    # LOAD MATCHED JOBS
    # ======================================

    def load_jobs(self):

        if not INPUT_PATH.exists():

            raise FileNotFoundError(
                "matched_jobs.json not found. "
                "Run job matching pipeline first."
            )

        with open(
            INPUT_PATH,
            "r",
            encoding="utf-8"
        ) as file:

            jobs = json.load(file)

        if not isinstance(jobs, list):

            raise ValueError(
                "Invalid matched jobs format."
            )

        return jobs

    # ======================================
    # VALIDATE JOB URL
    # ======================================

    def validate_url(self, url):

        try:

            parsed = urlparse(url)

            return (
                parsed.scheme == "https"
                and parsed.hostname in ALLOWED_DOMAINS
                and not parsed.username
                and not parsed.password
                and parsed.port in (None, 443)
            )

        except ValueError:

            return False

    # ======================================
    # CHECK DIRECT JOB LINK
    # ======================================

    def is_job_link(self, url):

        parsed = urlparse(url)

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
                "/job-listings"
            )

        return False

    # ======================================
    # SAFE PAGE REQUEST
    # ======================================

    def fetch_page(self, url):

        for _ in range(MAX_REDIRECTS + 1):

            if not self.validate_url(url):

                raise ValueError(
                    "Redirect outside allowed domains."
                )

            response = self.session.get(
                url,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False
            )

            if response.status_code in {
                301, 302, 303, 307, 308
            }:

                location = response.headers.get(
                    "Location"
                )

                if not location:

                    raise ValueError(
                        "Redirect location missing."
                    )

                url = urljoin(url, location)

                continue

            return response

        raise ValueError(
            "Too many redirects."
        )

    # ======================================
    # NORMALIZE TEXT
    # ======================================

    def normalize_text(self, text):

        text = str(text or "").casefold()

        text = re.sub(
            r"[\W_]+",
            " ",
            text
        )

        return text.strip()

    # ======================================
    # EXTRACT STRUCTURED JOB DATA
    # ======================================

    def extract_job_posting(self, soup):

        def search_node(node):

            if isinstance(node, dict):

                node_type = node.get("@type", [])

                if isinstance(node_type, str):

                    node_type = [node_type]

                if "JobPosting" in node_type:

                    return node

                for value in node.values():

                    result = search_node(value)

                    if result:

                        return result

            elif isinstance(node, list):

                for item in node:

                    result = search_node(item)

                    if result:

                        return result

            return None

        for script in soup.find_all(
            "script",
            type="application/ld+json"
        ):

            try:

                data = json.loads(
                    script.get_text()
                )

                result = search_node(data)

                if result:

                    return result

            except (ValueError, TypeError):

                continue

        return {}

    # ======================================
    # CHECK JOB EXPIRY DATE
    # ======================================

    def is_expired(self, valid_through):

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

            return expiry < datetime.now(
                timezone.utc
            )

        except (ValueError, TypeError):

            return False

    # ======================================
    # VERIFY INDIVIDUAL JOB
    # ======================================

    def verify_job(self, job):

        result = dict(job)

        result.update({
            "verification_status": "Manual review",
            "verification_reason": "",
            "verification_checked_at": (
                datetime.now(timezone.utc).isoformat()
            ),
            "http_status": None,
            "verified_job_description": "",
            "job_posting_date": "",
            "job_valid_through": ""
        })

        url = str(
            job.get("apply_link") or ""
        ).strip()

        if not url:

            result["verification_status"] = (
                "Missing apply link"
            )

            result["verification_reason"] = (
                "No direct job link available."
            )

            return result

        if not self.validate_url(url):

            result["verification_status"] = (
                "Unsupported link"
            )

            result["verification_reason"] = (
                "URL is outside supported domains."
            )

            return result

        if not self.is_job_link(url):

            result["verification_reason"] = (
                "URL is not a recognized job listing."
            )

            return result

        try:

            response = self.fetch_page(url)

            status = response.status_code

            result["http_status"] = status

            if status in {401, 403, 429, 999}:

                result["verification_status"] = (
                    "Access restricted"
                )

                result["verification_reason"] = (
                    f"Website returned HTTP {status}."
                )

                return result

            if status in {404, 410}:

                result["verification_status"] = (
                    "Listing unavailable"
                )

                result["verification_reason"] = (
                    f"Job URL returned HTTP {status}."
                )

                return result

            if status != 200:

                result["verification_reason"] = (
                    f"Unexpected HTTP status: {status}"
                )

                return result

            if not self.is_job_link(response.url):

                result["verification_reason"] = (
                    "Redirected away from job listing."
                )

                return result

            soup = BeautifulSoup(
                response.text,
                "html.parser"
            )

            posting = self.extract_job_posting(soup)

            page_text = soup.get_text(
                " ",
                strip=True
            ).casefold()

            # Detect login and access restrictions

            blocked_phrases = [
                "verify you are human",
                "unusual traffic",
                "access denied",
                "security verification",
                "sign in to view this job",
                "captcha"
            ]

            if not posting and any(
                phrase in page_text
                for phrase in blocked_phrases
            ):

                result["verification_status"] = (
                    "Access restricted"
                )

                result["verification_reason"] = (
                    "Login or security check required."
                )

                return result

            # Check explicit closure messages

            closed_phrases = [
                "no longer accepting applications",
                "this job is no longer available",
                "this job has expired",
                "this job is no longer active",
                "this job posting has expired"
            ]

            # Restrict text check to main content

            main = soup.find("main")

            main_text = (
                main.get_text(" ", strip=True).casefold()
                if main else ""
            )

            if any(
                phrase in main_text
                for phrase in closed_phrases
            ):

                result["verification_status"] = (
                    "Expired evidence"
                )

                result["verification_reason"] = (
                    "Job page contains a closure message."
                )

                return result

            if not posting:

                result["verification_reason"] = (
                    "Page accessible, but structured "
                    "job information unavailable."
                )

                return result

            # Validate job identity

            expected_title = self.normalize_text(
                job.get("job_title", "")
            )

            actual_title = self.normalize_text(
                posting.get("title", "")
            )

            organization = posting.get(
                "hiringOrganization", {}
            )

            if not isinstance(organization, dict):

                organization = {}

            expected_company = self.normalize_text(
                job.get("company", "")
            )

            actual_company = self.normalize_text(
                organization.get("name", "")
            )

            title_match = (
                bool(expected_title)
                and expected_title == actual_title
            )

            company_match = (
                bool(expected_company)
                and expected_company == actual_company
            )

            if not title_match or not company_match:

                result["verification_reason"] = (
                    "Job title or company identity "
                    "requires manual confirmation."
                )

                return result

            # Extract verified-page information

            result["job_posting_date"] = (
                posting.get("datePosted", "")
            )

            result["job_valid_through"] = (
                posting.get("validThrough", "")
            )

            description = posting.get(
                "description", ""
            )

            result["verified_job_description"] = (
                BeautifulSoup(
                    str(description or ""),
                    "html.parser"
                ).get_text(" ", strip=True)
            )

            if self.is_expired(
                result["job_valid_through"]
            ):

                result["verification_status"] = (
                    "Expired evidence"
                )

                result["verification_reason"] = (
                    "Job validity date has passed."
                )

                return result

            if result["job_valid_through"]:

                try:

                    datetime.fromisoformat(
                        str(
                            result["job_valid_through"]
                        ).replace("Z", "+00:00")
                    )

                except ValueError:

                    result["verification_reason"] = (
                        "Invalid job expiry date."
                    )

                    return result

                result["verification_status"] = (
                    "Active evidence"
                )

                result["verification_reason"] = (
                    "Matching job posting found "
                    "with a non-expired validity date."
                )

            else:

                result["verification_status"] = (
                    "Listing found"
                )

                result["verification_reason"] = (
                    "Matching job posting found, "
                    "but current availability unconfirmed."
                )

        except requests.exceptions.Timeout:

            result["verification_reason"] = (
                "Website request timed out."
            )

        except requests.exceptions.RequestException:

            result["verification_reason"] = (
                "Website connection failed."
            )

        except ValueError as error:

            result["verification_reason"] = str(error)

        return result

    # ======================================
    # VERIFY ALL MATCHED JOBS
    # ======================================

    def process_jobs(self, jobs):

        results = []

        restricted_domains = set()

        for index, job in enumerate(
            jobs,
            start=1
        ):

            print(
                f"\nChecking job {index}/{len(jobs)}"
            )

            print(
                f"Title: {job.get('job_title', '')}"
            )

            print(
                f"Company: {job.get('company', '')}"
            )

            url = str(
                job.get("apply_link") or ""
            )

            try:

                domain = urlparse(url).hostname

            except ValueError:

                domain = None

            if domain in restricted_domains:

                result = dict(job)

                result.update({
                    "verification_status": (
                        "Access restricted"
                    ),
                    "verification_reason": (
                        "Further requests skipped "
                        "after website restriction."
                    ),
                    "verification_checked_at": (
                        datetime.now(
                            timezone.utc
                        ).isoformat()
                    ),
                    "http_status": None,
                    "verified_job_description": ""
                })

            else:

                result = self.verify_job(job)

                if (
                    result["verification_status"]
                    == "Access restricted"
                    and domain
                ):

                    restricted_domains.add(domain)

                if result["http_status"] is not None:

                    time.sleep(REQUEST_DELAY)

            results.append(result)

            print(
                f"Status: "
                f"{result['verification_status']}"
            )

            print(
                f"Reason: "
                f"{result['verification_reason']}"
            )

            print("-" * 60)

        return results

    # ======================================
    # SAVE VERIFICATION RESULTS
    # ======================================

    def save_results(self, results):

        OUTPUT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temp_path = OUTPUT_PATH.with_suffix(".tmp")

        with open(
            temp_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                results,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(OUTPUT_PATH)

        print(
            "\nVerification results saved successfully."
        )

    # ======================================
    # DISPLAY SUMMARY
    # ======================================

    def display_summary(self, results):

        counts = Counter(
            job["verification_status"]
            for job in results
        )

        print("\n===== VERIFICATION SUMMARY =====")

        print(f"Total jobs: {len(results)}")

        statuses = [
            "Active evidence",
            "Listing found",
            "Expired evidence",
            "Listing unavailable",
            "Access restricted",
            "Missing apply link",
            "Unsupported link",
            "Manual review"
        ]

        for status in statuses:

            print(
                f"{status}: {counts.get(status, 0)}"
            )

        print(
            "\nOutput: data/verified_jobs.json"
        )


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    print(
        "\n===== CAREERPILOT JOB VERIFICATION ====="
    )

    verifier = JobVerifier()

    try:

        jobs = verifier.load_jobs()

        print(f"Matched jobs loaded: {len(jobs)}")

        results = verifier.process_jobs(jobs)

        verifier.save_results(results)

        verifier.display_summary(results)

        print(
            "\nJob verification completed."
        )

    finally:

        verifier.session.close()


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nVerification failed: "
            f"{type(error).__name__}: {error}"
        )

        raise SystemExit(1)
