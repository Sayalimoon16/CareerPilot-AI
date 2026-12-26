
import json
import re
import time
import requests

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

from agents.job_matching_pipeline import JobMatchingPipeline


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_PATH = BASE_DIR / "data" / "matched_jobs.json"
OUTPUT_PATH = BASE_DIR / "data" / "verified_jobs.json"

REQUEST_TIMEOUT = 20
REQUEST_DELAY = 3
MAX_REDIRECTS = 3

MAX_JOB_AGE_HOURS = 24

ALLOWED_DOMAINS = {
    "in.linkedin.com",
    "jobs.gartner.com",
    "soothsayeranalytics.com",
    "linkedin.com",
    "www.linkedin.com",
    "naukri.com",
    "www.naukri.com"
}

EXPERIENCE_PATTERN = (
    r"\d+(?:\.\d+)?"
    r"(?:\s*(?:years?|yrs?|months?)\s*)?"
    r"(?:\s*(?:-|to)\s*\d+(?:\.\d+)?)?"
    r"\s*\+?\s*(?:years?|yrs?|months?)\b"
)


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

        self.matcher = JobMatchingPipeline()

    # ======================================
    # LOAD MATCHED JOBS
    # ======================================

    def load_jobs(self):

        if not INPUT_PATH.exists():

            raise FileNotFoundError(
                "matched_jobs.json not found. "
                "Run job matching pipeline first."
            )

        with INPUT_PATH.open(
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
    # VALIDATE URL
    # ======================================

    def validate_url(self, url):

        if not isinstance(url, str):

            return False

        try:

            parsed = urlparse(url)

            return (
                parsed.scheme == "https"
                and parsed.hostname in ALLOWED_DOMAINS
                and not parsed.username
                and not parsed.password
                and parsed.port in (None, 443)
            )

        except (ValueError, TypeError):

            return False

    # ======================================
    # CHECK DIRECT JOB LINK
    # ======================================

    def is_job_link(self, url):

        if not self.validate_url(url):

            return False

        parsed = urlparse(url)


        path = parsed.path.lower()

        if parsed.hostname == "jobs.gartner.com":

            return path == (
                "/jobs/job/116937-associate-forward-deployed-data-scientist/"
            )

        if parsed.hostname == "soothsayeranalytics.com":

            return path.rstrip("/") == (
                "/careers/junior-ai-engineer"
            )

        if parsed.hostname == "in.linkedin.com":

            return bool(
                re.search(
                    r"/jobs/view/(?:[^/]*-)?\d+/?$",
                    path
                )
            )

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

    # ======================================
    # GET DOMAIN GROUP
    # ======================================

    def get_domain(self, url):

        try:

            domain = urlparse(url).hostname or ""

            return domain.removeprefix("www.")

        except (ValueError, TypeError):

            return ""

    # ======================================
    # SAFE WEBSITE REQUEST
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

                response.close()

                continue

            return response

        raise ValueError(
            "Too many redirects."
        )

    # ======================================
    # EXTRACT STRUCTURED JOB POSTING
    # ======================================

    def extract_job_posting(self, soup):

        def search_node(node):

            if isinstance(node, dict):

                node_type = node.get("@type", [])

                if isinstance(node_type, str):

                    node_type = [node_type]

                if (
                    isinstance(node_type, list)
                    and "JobPosting" in node_type
                ):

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

                raw = (
                    script.string
                    or script.get_text()
                )

                data = json.loads(raw)

                result = search_node(data)

                if result:

                    return result

            except (ValueError, TypeError):

                continue

        return {}

    # ======================================
    # PARSE DATE
    # ======================================

    def parse_date(self, value):

        if not value:

            return None

        try:

            parsed = datetime.fromisoformat(
                str(value).replace(
                    "Z", "+00:00"
                )
            )

            if parsed.tzinfo is None:

                parsed = parsed.replace(
                    tzinfo=timezone.utc
                )

            return parsed.astimezone(
                timezone.utc
            )

        except (ValueError, TypeError):

            return None

    # ======================================
    # CHECK EXPIRY
    # ======================================

    def is_expired(self, valid_through):

        expiry = self.parse_date(
            valid_through
        )

        if expiry is None:

            return False

        return expiry < datetime.now(
            timezone.utc
        )

    # ======================================
    # CHECK JOB POSTING AGE
    # ======================================

    def check_job_age(self, date_posted):

        posted = self.parse_date(
            date_posted
        )

        if posted is None:

            return "Posting date unknown"

        # Date-only values do not establish
        # the exact posting hour.

        if re.fullmatch(
            r"\d{4}-\d{2}-\d{2}",
            str(date_posted)
        ):

            return "Posting time unknown"

        now = datetime.now(
            timezone.utc
        )

        age = now - posted

        if age.total_seconds() < 0:

            return "Invalid posting date"

        if age <= timedelta(
            hours=MAX_JOB_AGE_HOURS
        ):

            return "Within last 24 hours"

        return "Older than 24 hours"

    # ======================================
    # EXTRACT JOB DESCRIPTION
    # ======================================

    def extract_description(self, posting):

        description = posting.get(
            "description", ""
        )

        return BeautifulSoup(
            str(description or ""),
            "html.parser"
        ).get_text(
            "\n",
            strip=True
        )

    # ======================================
    # EXTRACT EXPERIENCE REQUIREMENTS
    # ======================================

    def extract_experience(
        self,
        posting,
        description
    ):

        evidence = []

        structured = posting.get(
            "experienceRequirements"
        )

        if isinstance(structured, dict):

            months = structured.get(
                "monthsOfExperience"
            )

            try:

                if (
                    months is not None
                    and not isinstance(months, bool)
                    and float(months) >= 0
                ):

                    evidence.append(
                        f"Minimum {float(months):g} months"
                    )

            except (ValueError, TypeError):

                pass

            text = structured.get(
                "description", ""
            )

            if isinstance(text, str) and text.strip():

                evidence.append(text.strip())

        elif isinstance(structured, str):

            if structured.strip():

                evidence.append(
                    structured.strip()
                )

        text = str(description or "").casefold()

        text = (
            text.replace("–", "-")
            .replace("—", "-")
        )

        # Explicit fresher exclusion

        if re.search(
            r"\b(?:no freshers|"
            r"freshers not allowed|"
            r"freshers not eligible|"
            r"freshers need not apply)\b",
            text
        ):

            evidence.append(
                "Freshers not eligible"
            )

        # Explicit entry-level requirements

        fresher_patterns = [
            r"\bfreshers?\s+(?:are\s+)?welcome\b",
            r"\bfreshers?\s+(?:can|may)\s+apply\b",
            r"\bno prior experience required\b",
            r"\bno experience required\b",
            r"\bzero experience\b",
            r"\bexperience\s*:\s*freshers?\b"
        ]

        for pattern in fresher_patterns:

            match = re.search(
                pattern,
                text
            )

            if match:

                evidence.append(
                    match.group(0)
                )

        # Find experience-related sentences.
        # Keep context to preserve words such
        # as minimum, preferred and required.

        sentences = re.split(
            r"[\n;]+|(?<=[.!?])\s+",
            text
        )

        for sentence in sentences:

            if not re.search(
                r"\b(?:experience|experienced|"
                r"professional experience|"
                r"work experience|"
                r"hands-on|expertise|"
                r"minimum|required)\b",
                sentence
            ):

                continue

            matches = list(
                re.finditer(
                    EXPERIENCE_PATTERN,
                    sentence
                )
            )

            for match in matches:

                start = max(
                    0,
                    match.start() - 35
                )

                end = min(
                    len(sentence),
                    match.end() + 45
                )

                context = sentence[start:end].strip()

                evidence.append(context)

        evidence = list(
            dict.fromkeys(evidence)
        )

        if not evidence:

            return {
                "experience": "",
                "experience_evidence": [],
                "experience_source": "Unavailable"
            }

        return {
            "experience": "; ".join(evidence),
            "experience_evidence": evidence,
            "experience_source": "Job posting"
        }

    # ======================================
    # EXTRACT STRUCTURED SKILLS
    # ======================================

    def extract_skills(self, posting):

        raw_skills = posting.get(
            "skills", []
        )

        if isinstance(raw_skills, str):

            raw_skills = re.split(
                r"[,;\n]+",
                raw_skills
            )

        if not isinstance(raw_skills, list):

            return []

        skills = []

        for skill in raw_skills:

            if isinstance(skill, dict):

                skill = skill.get("name", "")

            if isinstance(skill, str):

                skill = skill.strip()

                if skill:

                    skills.append(skill)

        return list(
            dict.fromkeys(skills)
        )

    # ======================================
    # DETECT RESUME SKILLS IN DESCRIPTION
    # ======================================

    def detect_mentioned_skills(
        self,
        description
    ):

        text = str(
            description or ""
        ).casefold()

        detected = []

        for skill in sorted(
            self.matcher.resume_skills
        ):

            pattern = (
                r"(?<!\w)"
                + re.escape(skill)
                + r"(?!\w)"
            )

            if re.search(
                pattern,
                text
            ):

                detected.append(skill)

        return detected

    # ======================================
    # EXTRACT EMPLOYMENT TYPE
    # ======================================

    def extract_employment_type(self, posting):

        employment = posting.get(
            "employmentType", ""
        )

        if isinstance(employment, list):

            return ", ".join(
                str(item)
                for item in employment
            )

        return str(employment or "")

    # ======================================
    # CHECK JOB IDENTITY
    # ======================================

    def check_identity(self, job, posting):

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

        return (
            bool(expected_title)
            and bool(expected_company)
            and expected_title == actual_title
            and expected_company == actual_company
        )

    # ======================================
    # CREATE VERIFICATION RESULT
    # ======================================

    def initialize_result(self, job):

        result = dict(job)

        result.update({

            "verification_status": "Manual review",

            "verification_reason": "",

            "verification_checked_at":
                datetime.now(timezone.utc).isoformat(),

            "http_status": None,

            "verified_job_description": "",

            "job_posting_date": "",

            "job_valid_through": "",

            "job_age_status": "Posting date unknown",

            "experience_evidence": [],

            "experience_source": "Unavailable",

            "description_mentioned_skills": [],

            "required_skills_source": "Existing job data",

            "fresher_eligible": False,
            "freshness_eligible": False,
            "rematching_completed": False

        })

        return result

    # ======================================
    # RE-MATCH JOB WITH NEW INFORMATION
    # ======================================

    def rematch_job(self, result):

        verification_fields = {

            "verification_status":
                result.get("verification_status"),

            "verification_reason":
                result.get("verification_reason")

        }

        updated = self.matcher.match_job(
            result
        )

        updated.update(
            verification_fields
        )

        updated["rematching_completed"] = True

        return updated

    # ======================================
    # VERIFY INDIVIDUAL JOB
    # ======================================

    def verify_job(self, job):

        result = self.initialize_result(job)

        # Avoid unnecessary website requests
        # for clearly unsuitable roles.

        if job.get("senior_role") is True:

            result["verification_status"] = (
                "Skipped - unsuitable role"
            )

            result["verification_reason"] = (
                "Senior-level position."
            )

            return result

        if job.get("role_relevant") is False:

            result["verification_status"] = (
                "Skipped - unsuitable role"
            )

            result["verification_reason"] = (
                "Role does not match target roles."
            )

            return result

        if job.get("location_status") == (
            "Outside preferred locations"
        ):

            result["verification_status"] = (
                "Skipped - unsuitable location"
            )

            result["verification_reason"] = (
                "Outside preferred locations."
            )

            return result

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

            # Respect website restrictions.
            # Do not bypass CAPTCHA or rate limits.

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

            posting = self.extract_job_posting(
                soup
            )

            page_text = soup.get_text(
                " ",
                strip=True
            ).casefold()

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

            # Detect expired job messages

            closed_phrases = [
                "no longer accepting applications",
                "this job is no longer available",
                "this job has expired",
                "this job is no longer active",
                "this job posting has expired"
            ]

            main = soup.find("main")

            main_text = (
                main.get_text(
                    " ",
                    strip=True
                ).casefold()
                if main
                else ""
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
                    "Page accessible but structured "
                    "job information unavailable."
                )

                return result

            # Validate title and company identity

            if not self.check_identity(
                job,
                posting
            ):

                result["verification_reason"] = (
                    "Job title or company identity "
                    "requires manual confirmation."
                )

                return result

            # ==================================
            # EXTRACT VERIFIED JOB INFORMATION
            # ==================================

            result["job_posting_date"] = (
                posting.get("datePosted", "")
            )

            result["job_valid_through"] = (
                posting.get("validThrough", "")
            )

            result["job_age_status"] = (
                self.check_job_age(
                    result["job_posting_date"]
                )
            )

            description = self.extract_description(
                posting
            )

            result["verified_job_description"] = (
                description
            )

            employment_type = (
                self.extract_employment_type(
                    posting
                )
            )

            if employment_type:

                result["employment_type"] = (
                    employment_type
                )

            # ==================================
            # EXTRACT EXPERIENCE
            # ==================================

            experience_data = (
                self.extract_experience(
                    posting,
                    description
                )
            )

            result["experience_evidence"] = (
                experience_data[
                    "experience_evidence"
                ]
            )

            result["experience_source"] = (
                experience_data[
                    "experience_source"
                ]
            )

            if experience_data["experience"]:

                result["original_experience"] = (
                    result.get("experience", "")
                )

                result["experience"] = (
                    experience_data["experience"]
                )

            else:

                # Do not treat email-only experience
                # as confirmed by the job page.

                result["original_experience"] = (
                    result.get("experience", "")
                )

                result["experience"] = ""

            # ==================================
            # EXTRACT SKILLS
            # ==================================

            structured_skills = (
                self.extract_skills(posting)
            )

            if structured_skills:

                result["required_skills"] = (
                    structured_skills
                )

                result["required_skills_source"] = (
                    "Structured job posting"
                )

            # Mentioned resume skills are kept
            # separate from actual requirements.

            result["description_mentioned_skills"] = (
                self.detect_mentioned_skills(
                    description
                )
            )

            # ==================================
            # CHECK EXPIRY
            # ==================================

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

            expiry = self.parse_date(
                result["job_valid_through"]
            )

            if expiry is None:

                result["verification_status"] = (
                    "Listing found"
                )

                result["verification_reason"] = (
                    "Matching listing found, but "
                    "valid expiry date unavailable."
                )

            else:

                result["verification_status"] = (
                    "Active evidence"
                )

                result["verification_reason"] = (
                    "Matching job posting found with "
                    "a non-expired validity date."
                )

            # ==================================
            # RE-MATCH USING JOB PAGE DATA
            # ==================================

            result = self.rematch_job(result)

            # ==================================
            # STRICT EXPERIENCE EVIDENCE
            # ==================================

            if not result["experience_evidence"]:

                result["fresher_eligible"] = False

                result["fresher_status"] = (
                    "Manual Review"
                )

                result["recommendation"] = (
                    "Needs More Information"
                )

            # ==================================
            # STRICT 24-HOUR POSTING FILTER
            # ==================================

            if result["job_age_status"] != (
                "Within last 24 hours"
            ):

                result["freshness_eligible"] = False

                result["fresher_eligible"] = False

                if result.get("fresher_status") != "Rejected":

                    result["fresher_status"] = (
                        "Manual Review"
                    )

                    result["recommendation"] = (
                        "Needs More Information"
                    )

                result.setdefault(
                    "review_reasons", []
                ).append(
                    result["job_age_status"]
                )

            else:

                result["freshness_eligible"] = True

        except requests.exceptions.Timeout:

            result["verification_reason"] = (
                "Website request timed out."
            )

        except requests.exceptions.RequestException:

            result["verification_reason"] = (
                "Website connection failed."
            )

        except (ValueError, TypeError) as error:

            result["verification_reason"] = (
                f"Invalid job page data: "
                f"{type(error).__name__}"
            )

        return result

    # ======================================
    # PROCESS ALL MATCHED JOBS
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

            domain = self.get_domain(url)

            if domain in restricted_domains:

                result = self.initialize_result(job)

                result["verification_status"] = (
                    "Access restricted"
                )

                result["verification_reason"] = (
                    "Further requests skipped "
                    "after website restriction."
                )

            else:

                result = self.verify_job(job)

                if (
                    result["verification_status"]
                    == "Access restricted"
                    and domain
                ):

                    restricted_domains.add(
                        domain
                    )

                if result["http_status"] is not None:

                    time.sleep(
                        REQUEST_DELAY
                    )

            results.append(result)

            print(
                f"Verification: "
                f"{result['verification_status']}"
            )

            print(
                f"Reason: "
                f"{result['verification_reason']}"
            )

            print(
                f"Experience status: "
                f"{result.get('experience_status', 'Unknown')}"
            )

            print(
                f"Experience source: "
                f"{result.get('experience_source', 'Unavailable')}"
            )

            print(
                f"Posting age: "
                f"{result.get('job_age_status', 'Unknown')}"
            )

            print(
                f"Fresher eligible: "
                f"{result.get('fresher_eligible', False)}"
            )

            print(
                f"Re-matching completed: "
                f"{result.get('rematching_completed', False)}"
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

        temp_path = OUTPUT_PATH.with_suffix(
            ".tmp"
        )

        with temp_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                results,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(
            OUTPUT_PATH
        )

        print(
            "\nVerification results saved successfully."
        )

    # ======================================
    # DISPLAY FINAL SUMMARY
    # ======================================

    def display_summary(self, results):

        counts = Counter(
            job["verification_status"]
            for job in results
        )

        print(
            "\n===== VERIFICATION SUMMARY ====="
        )

        print(
            f"Total jobs: {len(results)}"
        )

        statuses = [

            "Active evidence",

            "Listing found",

            "Expired evidence",

            "Listing unavailable",

            "Access restricted",

            "Missing apply link",

            "Unsupported link",

            "Manual review",

            "Skipped - unsuitable role",

            "Skipped - unsuitable location"

        ]

        for status in statuses:

            print(
                f"{status}: "
                f"{counts.get(status, 0)}"
            )

        rematched = sum(
            job.get(
                "rematching_completed"
            ) is True
            for job in results
        )

        fresh_jobs = sum(
            job.get("job_age_status")
            == "Within last 24 hours"
            for job in results
        )

        eligible = sum(
            job.get("fresher_eligible") is True
            and job.get("freshness_eligible") is True
            and job.get("verification_status")
            == "Active evidence"
            for job in results
        )

        print(
            "\n===== ADVANCED FILTER SUMMARY ====="
        )

        print(
            f"Jobs re-matched: {rematched}"
        )

        print(
            f"Jobs posted within 24 hours: {fresh_jobs}"
        )

        print(
            f"Eligible jobs with active evidence: "
            f"{eligible}"
        )

        print(
            "\nOutput: data/verified_jobs.json"
        )

        print(
            "\nNote: Active listing evidence does not "
            "guarantee candidate eligibility."
        )


# ==========================================
# MAIN EXECUTION
# ==========================================



# CareerPilot V4 verifier

OFFICIAL_LINKS = {

    (
        "gartner",
        "associate forward deployed data scientist"
    ): (
        "https://jobs.gartner.com/jobs/job/"
        "116937-associate-forward-deployed-data-scientist/"
    ),

    (
        "soothsayer analytics",
        "junior ai engineer"
    ): (
        "https://soothsayeranalytics.com/"
        "careers/junior-ai-engineer"
    )
}


class MultiSourceJobVerifier(JobVerifier):

    def __init__(self):

        super().__init__()

        self.board_cache = {}


    # ======================================
    # RESOLVE KNOWN OFFICIAL LINKS
    # ======================================

    def resolve_known_link(self, job):

        job = dict(job)

        key = (
            self.normalize_text(job.get("company")),
            self.normalize_text(job.get("job_title"))
        )

        if key in OFFICIAL_LINKS:

            job["original_apply_link"] = job.get(
                "apply_link", ""
            )

            job["apply_link"] = OFFICIAL_LINKS[key]

        return job


    # ======================================
    # PROCESS ALL JOBS
    # ======================================

    def process_jobs(self, jobs):

        return super().process_jobs([
            self.resolve_known_link(job)
            for job in jobs
        ])


    # ======================================
    # MULTI-SOURCE VERIFICATION
    # ======================================

    def verify_job(self, job):

        source = str(
            job.get("source", "")
        ).lower()

        if source not in (
            "greenhouse",
            "lever",
            "ashby"
        ):

            return super().verify_job(job)

        result = self.initialize_result(job)

        if (
            job.get("senior_role")
            or not job.get("role_relevant")
        ):

            result["verification_status"] = (
                "Skipped - unsuitable role"
            )

            result["verification_reason"] = (
                "Role not suitable."
            )

            return result

        if job.get("location_status") == (
            "Outside preferred locations"
        ):

            result["verification_status"] = (
                "Skipped - unsuitable location"
            )

            result["verification_reason"] = (
                "Location not suitable."
            )

            return result

        from agents.job_search_agent import COMPANY_BOARDS

        import html

        from urllib.parse import quote

        board = str(
            job.get("source_board", "")
        )

        company = COMPANY_BOARDS.get(
            source, {}
        ).get(board)

        if (
            not company
            or self.normalize_text(company)
            != self.normalize_text(job.get("company"))
        ):

            result["verification_reason"] = (
                "Company board identity unavailable."
            )

            return result

        board_token = quote(board, safe="")

        urls = {

            "greenhouse": (
                "https://boards-api.greenhouse.io/"
                f"v1/boards/{board_token}/jobs?content=true"
            ),

            "lever": (
                "https://api.lever.co/v0/postings/"
                f"{board_token}?mode=json"
            ),

            "ashby": (
                "https://api.ashbyhq.com/"
                f"posting-api/job-board/{board_token}"
            )
        }

        key = (source, board)

        try:

            # Retrieve each board only once per run.

            if key not in self.board_cache:

                response = self.session.get(
                    urls[source],
                    timeout=REQUEST_TIMEOUT,
                    allow_redirects=False,
                    headers={
                        "Accept": "application/json"
                    }
                )

                status = response.status_code

                data = (
                    response.json()
                    if status == 200
                    else None
                )

                self.board_cache[key] = (
                    status,
                    data
                )

            status, data = self.board_cache[key]

            result["http_status"] = status

            if status != 200:

                result["verification_status"] = (
                    "Access restricted"
                    if status in (401, 403, 429)
                    else "Manual review"
                )

                result["verification_reason"] = (
                    f"Official feed returned HTTP {status}."
                )

                return result

            listings = (
                data
                if source == "lever"
                else data.get("jobs", [])
            )

            if not isinstance(listings, list):

                result["verification_reason"] = (
                    "Unexpected feed format."
                )

                return result


            # ==================================
            # VERIFY ORIGINAL JOB ID
            # ==================================

            expected_id = str(
                job.get("source_job_id") or ""
            )

            item = next(
                (
                    x for x in listings

                    if isinstance(x, dict)

                    and expected_id

                    and str(
                        x.get("id")
                        or x.get("jobUrl")
                        or ""
                    ) == expected_id
                ),
                None
            )

            if not item or item.get("isListed") is False:

                result["verification_status"] = (
                    "Listing unavailable"
                )

                result["verification_reason"] = (
                    "Job is absent from current public board."
                )

                return result

            title = (
                item.get("text")
                if source == "lever"
                else item.get("title")
            )

            if self.normalize_text(title) != (
                self.normalize_text(job.get("job_title"))
            ):

                result["verification_reason"] = (
                    "Job title changed; review required."
                )

                return result


            # ==================================
            # EXTRACT GREENHOUSE JOB DETAILS
            # ==================================

            if source == "greenhouse":

                description = html.unescape(
                    str(item.get("content") or "")
                )

                location = (
                    item.get("location") or {}
                ).get("name", "")

                link = item.get(
                    "absolute_url", ""
                )

                posted = item.get(
                    "first_published", ""
                )

                expiry = item.get(
                    "application_deadline", ""
                )


            # ==================================
            # EXTRACT LEVER JOB DETAILS
            # ==================================

            elif source == "lever":

                description = (
                    item.get("descriptionPlain")
                    or item.get("description")
                    or ""
                )

                description += "\n" + "\n".join(

                    str(x.get("content") or "")

                    for x in item.get("lists", [])

                    if isinstance(x, dict)
                )

                location = (
                    item.get("categories") or {}
                ).get("location", "")

                link = (
                    item.get("applyUrl")
                    or item.get("hostedUrl", "")
                )

                posted = ""
                expiry = ""

                result["source_date"] = str(
                    item.get("createdAt") or ""
                )

                result["date_type"] = "created_at"


            # ==================================
            # EXTRACT ASHBY JOB DETAILS
            # ==================================

            else:

                description = (
                    item.get("descriptionPlain")
                    or item.get("descriptionHtml")
                    or ""
                )

                location = item.get("location", "")

                link = (
                    item.get("applyUrl")
                    or item.get("jobUrl", "")
                )

                posted = ""
                expiry = ""

                result["source_date"] = str(
                    item.get("publishedAt") or ""
                )

                result["date_type"] = "last_published"


            # ==================================
            # VALIDATE APPLICATION LINK
            # ==================================

            description = self.extract_description({
                "description": description
            })

            parsed = urlparse(str(link))

            if (

                parsed.scheme != "https"

                or not parsed.hostname

                or parsed.username

                or parsed.password

                or parsed.port not in (None, 443)

            ):

                result["verification_reason"] = (
                    "Invalid application link from feed."
                )

                return result


            # ==================================
            # UPDATE VERIFIED JOB INFORMATION
            # ==================================

            result.update({

                "apply_link": link,

                "location": location,

                "job_description": description,

                "verified_job_description": description,

                "job_posting_date": posted or "",

                "job_valid_through": expiry or "",

                "job_age_status": self.check_job_age(
                    posted
                ),

                "description_mentioned_skills":
                    self.detect_mentioned_skills(
                        description
                    ),

                "required_skills":
                    self.extract_skills(item),

                "required_skills_source":
                    "Official feed structured fields"

            })

            result.update(
                self.extract_experience(
                    {},
                    description
                )
            )


            # ==================================
            # CHECK JOB DEADLINE
            # ==================================

            if self.is_expired(expiry):

                result["verification_status"] = (
                    "Expired evidence"
                )

                result["verification_reason"] = (
                    "Application deadline passed."
                )

                return result

            result["verification_status"] = (
                "Active evidence"
            )

            result["verification_reason"] = (
                "Matching job ID and title found "
                "in current official public board."
            )


            # ==================================
            # RE-MATCH USING OFFICIAL JOB DATA
            # ==================================

            result = self.rematch_job(result)

            result["freshness_eligible"] = (

                result["job_age_status"]

                == "Within last 24 hours"
            )

            if (

                not result["freshness_eligible"]

                or not result["experience_evidence"]

            ):

                result["fresher_eligible"] = False

                if result["fresher_status"] != "Rejected":

                    result["fresher_status"] = (
                        "Manual Review"
                    )

                    result["recommendation"] = (
                        "Needs More Information"
                    )

            return result

        except (

            requests.RequestException,

            ValueError,

            TypeError,

            AttributeError

        ) as exc:

            result["verification_reason"] = (
                "Official feed check failed: "
                + type(exc).__name__
            )

            return result


JobVerifier = MultiSourceJobVerifier


def main():

    print(
        "\n===== CAREERPILOT JOB VERIFICATION ====="
    )

    verifier = JobVerifier()

    try:

        jobs = verifier.load_jobs()

        print(
            f"Matched jobs loaded: {len(jobs)}"
        )

        results = verifier.process_jobs(
            jobs
        )

        verifier.save_results(
            results
        )

        verifier.display_summary(
            results
        )

        print(
            "\nJob verification completed successfully."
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
