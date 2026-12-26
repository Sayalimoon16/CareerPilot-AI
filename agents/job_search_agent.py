import os
import re
import json
import html
import time
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter
from urllib.parse import urlsplit
from dotenv import load_dotenv
from bs4 import BeautifulSoup


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_PATH = DATA_DIR / "independent_jobs.json"
REPORT_PATH = DATA_DIR / "job_search_report.json"
QUOTA_PATH = DATA_DIR / "jsearch_usage.json"

JSEARCH_API_KEY = os.getenv("JSEARCH_API_KEY", "")
JOOBLE_API_KEY = os.getenv("JOOBLE_API_KEY", "")

JSEARCH_DAILY_LIMIT = 5
JSEARCH_MONTHLY_LIMIT = 190

REQUEST_TIMEOUT = 60

MAX_EXPERIENCE = 2
MAX_JOB_AGE_DAYS = 7

ENABLE_ASHBY = (
    os.getenv("ENABLE_ASHBY", "false").lower() == "true"
)


# ==========================================
# TARGET ROLES
# ==========================================

TARGET_ROLES = [
    "AI Engineer",
    "AI ML Engineer",
    "AI Developer",
    "AI Automation",
    "Artificial Intelligence",
    "Generative AI",
    "Gen AI",
    "GenAI",
    "Agentic AI",
    "AI Agent",
    "AI Intern",
    "Machine Learning",
    "ML Engineer",
    "ML Intern",
    "Data Scientist",
    "Data Science",
    "Data Analyst",
    "Analytics Engineer",
    "Python Developer",
    "Python Engineer",
    "Python Intern",
    "Computer Vision",
    "NLP Engineer",
    "LLM Engineer",
    "RAG Engineer",
    "Deep Learning",
    "Applied Scientist"
]

PREFERRED_LOCATIONS = [
    "India",
    "Hyderabad",
    "Secunderabad",
    "Bangalore",
    "Bengaluru",
    "Pune",
    "Nagpur",
    "Mumbai",
    "Chennai",
    "Delhi",
    "Noida",
    "Gurgaon",
    "Gurugram",
    "Ahmedabad",
    "Surat",
    "Kolkata",
    "Kochi",
    "Indore",
    "Jaipur",
    "Bhubaneswar",
    "Coimbatore",
    "Thiruvananthapuram"
]

SENIOR_KEYWORDS = [
    "senior",
    "sr",
    "lead",
    "principal",
    "manager",
    "director",
    "architect",
    "head",
    "staff engineer",
    "vice president"
]

TECHNICAL_SKILLS = [
    "Python", "SQL", "Pandas", "NumPy",
    "Scikit-learn", "Machine Learning",
    "Deep Learning", "TensorFlow", "PyTorch",
    "OpenCV", "YOLO", "Computer Vision",
    "NLP", "Transformers", "LLM", "RAG",
    "Generative AI", "Agentic AI",
    "LangChain", "LangGraph", "FAISS",
    "ChromaDB", "FastAPI", "Flask",
    "Streamlit", "REST API", "Docker",
    "Git", "AWS", "Azure", "GCP",
    "Power BI", "Tableau", "SQLite",
    "MongoDB", "Kubernetes", "MLOps"
]


# ==========================================
# SEARCH QUERIES
# ==========================================

JSEARCH_QUERIES = [
    "Junior AI Engineer jobs in Hyderabad",
    "Generative AI Engineer jobs in Bengaluru",
    "Machine Learning Engineer fresher jobs in Pune",
    "Python Developer fresher jobs in India",
    "AI internship and entry level AI jobs in India"
]

JOOBLE_QUERIES = [
    ("Junior AI Engineer", "Hyderabad"),
    ("AI ML Engineer Fresher", "Bengaluru"),
    ("Generative AI Engineer", "Pune"),
    ("Python Developer Fresher", "Nagpur"),
    ("Machine Learning Engineer", "India"),
    ("Data Scientist Fresher", "India")
]


# ==========================================
# VERIFIED COMPANY BOARDS
# ==========================================

COMPANY_BOARDS = {

    "greenhouse": {
        "karya": "Karya",
        "formaaiinc3": "Forma.ai India",
        "redwoodsoftware": "Redwood Software",
        "capco": "Capco",
        "accordionindia": "Accordion India",
        "truveta": "Truveta",
        "point72": "Point72",
        "inmobi": "InMobi"
    },

    "lever": {
        "trackmind": "Trackmind",
        "Wayground": "Wayground",
        "shyftlabs": "ShyftLabs",
        "weekdayworks": "Weekday",
        "cred": "CRED"
    },

    "ashby": {
        "cohere": "Cohere",
        "Meraki-Labs": "Meraki Labs",
        "secfix": "Secfix"
    }
}


# ==========================================
# JOB SEARCH AGENT
# ==========================================

class JobSearchAgent:

    def __init__(self):

        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": "CareerPilotAI/3.0",
            "Accept": "application/json"
        })

        self.stats = Counter()
        self.errors = []
        self.results = []
        self.restricted_hosts = set()

    # ======================================
    # UTILITIES
    # ======================================

    @staticmethod
    def normalize(value):

        text = str(value or "").casefold()

        return re.sub(r"[\W_]+", " ", text).strip()

    @staticmethod
    def clean_html(value):

        return BeautifulSoup(
            html.unescape(str(value or "")),
            "html.parser"
        ).get_text(" ", strip=True)

    @staticmethod
    def save_json(path, data):

        temp_path = path.with_suffix(".tmp")

        temp_path.write_text(
            json.dumps(
                data,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        temp_path.replace(path)

    @staticmethod
    def parse_date(value):

        if not value:
            return None

        try:

            if isinstance(value, (int, float)):

                if value > 10 ** 12:
                    value = value / 1000

                return datetime.fromtimestamp(
                    value,
                    tz=timezone.utc
                )

            value = str(value).replace("Z", "+00:00")

            date = datetime.fromisoformat(value)

            if date.tzinfo is None:
                return None

            return date.astimezone(timezone.utc)

        except (ValueError, TypeError, OverflowError):
            return None

    def contains_keyword(self, text, keyword):

        text = self.normalize(text)
        keyword = self.normalize(keyword)

        return bool(
            re.search(
                r"\b" + re.escape(keyword) + r"\b",
                text
            )
        )

    # ======================================
    # REQUEST HANDLING
    # ======================================

    def fetch_json(
        self,
        url,
        label,
        params=None,
        headers=None,
        payload=None
    ):

        host = urlsplit(url).hostname

        if host in self.restricted_hosts:
            return None

        self.stats["api_requests"] += 1

        try:

            if payload is not None:

                response = self.session.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT
                )

            else:

                response = self.session.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT
                )

            if response.status_code != 200:

                self.errors.append(
                    f"{label}: HTTP {response.status_code}"
                )

                if response.status_code in (403, 429):
                    self.restricted_hosts.add(host)

                return None

            self.stats["successful_requests"] += 1

            return response.json()

        except (requests.RequestException, ValueError) as error:

            # Do not log URLs containing API keys.

            self.errors.append(
                f"{label}: {type(error).__name__}"
            )

            return None

    # ======================================
    # JSEARCH QUOTA
    # ======================================

    def reserve_jsearch_request(self):

        now = datetime.now(timezone.utc)

        today = now.strftime("%Y-%m-%d")
        month = now.strftime("%Y-%m")

        usage = {}

        if QUOTA_PATH.exists():

            try:

                usage = json.loads(
                    QUOTA_PATH.read_text(
                        encoding="utf-8"
                    )
                )

            except (ValueError, OSError):

                self.errors.append(
                    "JSearch usage file invalid"
                )

                return False

        if usage.get("month") != month:

            usage = {
                "month": month,
                "month_requests": 0
            }

        if usage.get("date") != today:

            usage["date"] = today
            usage["today_requests"] = 0

        if usage["month_requests"] >= JSEARCH_MONTHLY_LIMIT:
            return False

        if usage["today_requests"] >= JSEARCH_DAILY_LIMIT:
            return False

        usage["today_requests"] += 1
        usage["month_requests"] += 1

        self.save_json(QUOTA_PATH, usage)

        return True

    # ======================================
    # EXPERIENCE ANALYSIS
    # ======================================

    def analyze_experience(self, title, description):

        text = f"{title} {description}".lower()

        text = text.replace("–", "-").replace("—", "-")

        ranges = re.findall(
            r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*"
            r"(\d+(?:\.\d+)?)(\+)?\s*"
            r"(?:years?|yrs?)\b",
            text
        )

        minimums = re.findall(
            r"(?:at least|minimum|requires?)\s*"
            r"(\d+(?:\.\d+)?)\s*\+?\s*"
            r"(?:years?|yrs?)",
            text
        )

        plus_years = re.findall(
            r"(\d+(?:\.\d+)?)\s*\+\s*"
            r"(?:years?|yrs?)",
            text
        )

        single_years = re.findall(
            r"(\d+(?:\.\d+)?)\s*"
            r"(?:years?|yrs?)\s*"
            r"(?:of\s+)?"
            r"(?:(?:relevant|professional|work|hands-on)\s+)?"
            r"experience",
            text
        )

        all_minimums = (
            minimums + plus_years + single_years
        )

        if any(
            float(value) > MAX_EXPERIENCE
            for value in all_minimums
        ):

            return "", "Above target experience"

        for low, high, plus in ranges:

            if float(low) > MAX_EXPERIENCE:

                return (
                    f"{low}-{high} years",
                    "Above target experience"
                )

        if any(
            float(high) > MAX_EXPERIENCE or plus
            for low, high, plus in ranges
        ):

            return "", "Manual Review"

        if ranges:

            low, high, _ = ranges[0]

            return (
                f"{low}-{high} years",
                "Within target range"
            )

        if re.search(
            r"\bfreshers?\s+(?:are\s+)?welcome\b|"
            r"\bfreshers?\s+(?:can|may)\s+apply\b|"
            r"\bno (?:prior )?experience required\b",
            text
        ):

            return "Fresher", "Within target range"

        if single_years:

            return (
                f"{single_years[0]} years",
                "Within target range"
            )

        if minimums or plus_years:

            return "", "Manual Review"

        return "", "Unknown"

    # ======================================
    # NORMALIZED JOB FORMAT
    # ======================================

    def create_job(
        self,
        source,
        job_id,
        title,
        company,
        location,
        description,
        apply_link,
        posted_date=None,
        date_type="unknown",
        employment_type="",
        salary="",
        source_board="",
        direct_apply=False,
        official_feed=False
    ):

        description = self.clean_html(description)

        experience, status = self.analyze_experience(
            title,
            description
        )

        date = self.parse_date(posted_date)

        return {

            "source": source,
            "source_board": source_board,
            "source_job_id": str(job_id or ""),
            "job_title": str(title or "").strip(),
            "company": str(company or "").strip(),
            "location": str(location or "").strip(),

            "experience": experience,
            "experience_status": status,

            "salary": salary or "Unknown",

            "required_skills": [],

            "description_mentioned_skills": [
                skill for skill in TECHNICAL_SKILLS
                if self.contains_keyword(description, skill)
            ],

            "job_description": description,
            "recruiter_name": "",
            "apply_link": str(apply_link or ""),
            "direct_apply": direct_apply,
            "employment_type": employment_type,

            "job_posting_date": (
                date.isoformat()
                if date and date_type in (
                    "reported_posting",
                    "first_published"
                )
                else ""
            ),

            "source_date": (
                str(posted_date or "")
            ),

            "date_type": date_type,

            "source_listing_status": (
                "Published in public job feed"
                if official_feed
                else "Aggregator listing"
            ),

            "verification_status": "Not verified",
            "fresher_eligible": False,

            "collected_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

    # ======================================
    # JSEARCH
    # ======================================

    def search_jsearch(self):

        if not JSEARCH_API_KEY:

            print("JSearch API key missing")
            return

        print("\n===== JSEARCH INDIA =====")

        for query in JSEARCH_QUERIES:

            if "api.openwebninja.com" in self.restricted_hosts:
                break

            if not self.reserve_jsearch_request():

                print("JSearch local request limit reached")
                break

            print(f"Searching: {query}")

            data = self.fetch_json(
                "https://api.openwebninja.com/jsearch/search-v2",
                label="JSearch",
                headers={
                    "x-api-key": JSEARCH_API_KEY
                },
                params={
                    "query": query,
                    "country": "in",
                    "date_posted": "week",
                    "num_pages": 1
                }
            )

            if not data or data.get("status") != "OK":
                continue

            result = data.get("data") or {}

            if isinstance(result, dict):
                jobs = result.get("jobs", [])
            else:
                jobs = result if isinstance(result, list) else []

            print(f"Jobs received: {len(jobs)}")

            for item in jobs:

                country = str(
                    item.get("job_country") or ""
                ).upper()

                if country and country not in ("IN", "INDIA"):
                    continue

                link = item.get("job_apply_link", "")
                direct_apply = bool(
                    item.get("job_apply_is_direct")
                )

                for option in item.get("apply_options") or []:

                    if (
                        option.get("is_direct") is True
                        and option.get("apply_link")
                    ):

                        link = option["apply_link"]
                        direct_apply = True
                        break

                job = self.create_job(
                    source="JSearch",
                    job_id=item.get("job_id"),
                    title=item.get("job_title"),
                    company=item.get("employer_name"),
                    location=item.get("job_location"),
                    description=item.get("job_description"),
                    apply_link=link,
                    posted_date=item.get(
                        "job_posted_at_datetime_utc"
                    ),
                    date_type="reported_posting",
                    employment_type=item.get(
                        "job_employment_type", ""
                    ),
                    direct_apply=direct_apply
                )

                self.results.append(job)

            time.sleep(1)

    # ======================================
    # JOOBLE INDIA
    # ======================================

    def search_jooble(self):

        if not JOOBLE_API_KEY:

            print("Jooble API key missing")
            return

        print("\n===== JOOBLE INDIA =====")

        for keyword, location in JOOBLE_QUERIES:

            if "in.jooble.org" in self.restricted_hosts:
                break

            print(f"Searching: {keyword} | {location}")

            data = self.fetch_json(
                f"https://in.jooble.org/api/{JOOBLE_API_KEY}",
                label="Jooble",
                payload={
                    "keywords": keyword,
                    "location": location,
                    "page": 1
                }
            )

            if not data:
                continue

            jobs = data.get("jobs", [])

            print(f"Jobs received: {len(jobs)}")

            for item in jobs:

                job = self.create_job(
                    source="Jooble",
                    job_id=item.get("id"),
                    title=item.get("title"),
                    company=item.get("company"),
                    location=item.get("location"),
                    description=item.get("snippet"),
                    apply_link=item.get("link"),
                    posted_date=item.get("updated"),
                    date_type="last_updated",
                    employment_type=item.get("type", ""),
                    salary=item.get("salary", ""),
                    direct_apply=False
                )

                self.results.append(job)

            time.sleep(1)

    # ======================================
    # GREENHOUSE
    # ======================================

    def search_greenhouse(self, board, company):

        data = self.fetch_json(
            "https://boards-api.greenhouse.io/"
            f"v1/boards/{board}/jobs",
            label=company,
            params={"content": "true"}
        )

        if not isinstance(data, dict):
            return

        for item in data.get("jobs", []):

            location = item.get("location") or {}

            self.results.append(
                self.create_job(
                    source="greenhouse",
                    source_board=board,
                    job_id=item.get("id"),
                    title=item.get("title"),
                    company=company,
                    location=location.get("name"),
                    description=item.get("content"),
                    apply_link=item.get("absolute_url"),
                    posted_date=item.get("first_published"),
                    date_type="first_published",
                    direct_apply=True,
                    official_feed=True
                )
            )

    # ======================================
    # LEVER
    # ======================================

    def search_lever(self, board, company):

        data = self.fetch_json(
            f"https://api.lever.co/v0/postings/{board}",
            label=company,
            params={"mode": "json"}
        )

        if not isinstance(data, list):
            return

        for item in data:

            categories = item.get("categories") or {}

            description = item.get(
                "descriptionPlain", ""
            ) or ""

            for section in item.get("lists") or []:

                description += " " + str(
                    section.get("content") or ""
                )

            link = item.get("applyUrl") or item.get(
                "hostedUrl"
            )

            self.results.append(
                self.create_job(
                    source="lever",
                    source_board=board,
                    job_id=item.get("id"),
                    title=item.get("text"),
                    company=company,
                    location=categories.get("location"),
                    description=description,
                    apply_link=link,
                    posted_date=item.get("createdAt"),
                    date_type="created_at",
                    employment_type=categories.get(
                        "commitment", ""
                    ),
                    direct_apply=True,
                    official_feed=True
                )
            )

    # ======================================
    # ASHBY - OPTIONAL
    # ======================================

    def search_ashby(self, board, company):

        data = self.fetch_json(
            "https://api.ashbyhq.com/"
            f"posting-api/job-board/{board}",
            label=company
        )

        if not isinstance(data, dict):
            return

        for item in data.get("jobs", []):

            if item.get("isListed") is False:
                continue

            self.results.append(
                self.create_job(
                    source="ashby",
                    source_board=board,
                    job_id=item.get("id") or item.get("jobUrl"),
                    title=item.get("title"),
                    company=company,
                    location=item.get("location"),
                    description=item.get("descriptionPlain"),
                    apply_link=(
                        item.get("applyUrl")
                        or item.get("jobUrl")
                    ),
                    posted_date=item.get("publishedAt"),
                    date_type="last_published",
                    employment_type=item.get(
                        "employmentType", ""
                    ),
                    direct_apply=True,
                    official_feed=True
                )
            )

    # ======================================
    # COMPANY BOARD SEARCH
    # ======================================

    def search_company_boards(self):

        functions = {
            "greenhouse": self.search_greenhouse,
            "lever": self.search_lever,
            "ashby": self.search_ashby
        }

        for provider, boards in COMPANY_BOARDS.items():

            if provider == "ashby" and not ENABLE_ASHBY:
                continue

            print(f"\n===== {provider.upper()} =====")

            for board, company in boards.items():

                print(f"Searching: {company}")

                self.stats["boards_checked"] += 1

                functions[provider](board, company)

                time.sleep(1)

    # ======================================
    # JOB FILTERING
    # ======================================

    def filter_job(self, job):

        title = job["job_title"]

        if not any(
            self.contains_keyword(title, role)
            for role in TARGET_ROLES
        ):

            self.stats["irrelevant_roles"] += 1
            return False

        if any(
            self.contains_keyword(title, word)
            for word in SENIOR_KEYWORDS
        ):

            self.stats["senior_roles"] += 1
            return False

        if not any(
            self.contains_keyword(job["location"], location)
            for location in PREFERRED_LOCATIONS
        ):

            self.stats["location_rejected"] += 1
            return False

        if job["experience_status"] == "Above target experience":

            self.stats["experience_rejected"] += 1
            return False

        try:

            parsed = urlsplit(job["apply_link"])

            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):

                self.stats["invalid_links"] += 1
                return False

        except ValueError:

            return False

        job["location_status"] = "Preferred"

        posted = self.parse_date(
            job["job_posting_date"]
        )

        now = datetime.now(timezone.utc)

        if posted:

            age = now - posted

            if age < timedelta(0):

                self.stats["invalid_dates"] += 1
                return False

            if age > timedelta(days=MAX_JOB_AGE_DAYS):

                self.stats["old_jobs"] += 1
                return False

            if age <= timedelta(hours=24):

                job["job_age_status"] = (
                    "Within last 24 hours"
                )

                self.stats["last_24_hours"] += 1

            else:

                job["job_age_status"] = (
                    "Within last 7 days"
                )

                self.stats["last_7_days"] += 1

        else:

            job["job_age_status"] = (
                "Posting date unknown"
            )

            self.stats["unknown_dates"] += 1

        if (
            job["experience_status"] == "Within target range"
            and posted is not None
        ):

            job["search_status"] = "Fresher Candidate"

        else:

            job["search_status"] = "Manual Review"

        return True

    # ======================================
    # WITHIN-RUN DUPLICATE DETECTION
    # ======================================

    def deduplicate(self, jobs):

        selected = []
        seen = set()

        # Prefer employer-hosted application links.

        jobs.sort(
            key=lambda job: (
                job["source_listing_status"]
                == "Published in public job feed",
                job["direct_apply"],
                job["search_status"] == "Fresher Candidate",
                len(job["job_description"])
            ),
            reverse=True
        )

        for job in jobs:

            key = (
                self.normalize(job["job_title"]),
                self.normalize(job["company"]),
                self.normalize(job["location"])
            )

            if key in seen:

                self.stats["duplicates"] += 1
                continue

            seen.add(key)
            selected.append(job)

        return selected

    # ======================================
    # MAIN SEARCH PIPELINE
    # ======================================

    def search_all_jobs(self):

        self.search_jsearch()
        self.search_jooble()
        self.search_company_boards()

        self.stats["total_jobs_fetched"] = len(
            self.results
        )

        selected = [
            job for job in self.results
            if self.filter_job(job)
        ]

        selected = self.deduplicate(selected)

        selected.sort(
            key=lambda job: (
                job["search_status"]
                == "Fresher Candidate",
                job["job_age_status"]
                == "Within last 24 hours",
                job["direct_apply"],
                job["job_posting_date"]
            ),
            reverse=True
        )

        return selected

    # ======================================
    # RUN AGENT
    # ======================================

    def run(self):

        print("\n===== CAREERPILOT JOB SEARCH V3 =====")
        print("Target experience: 0-2 years")
        print("Target location: India")
        print("Posting priority: Last 24 hours")
        print("Fallback: Last 7 days")
        print("Unknown dates: Manual review")

        jobs = self.search_all_jobs()

        self.stats["selected_jobs"] = len(jobs)

        self.stats["fresher_candidates"] = sum(
            job["search_status"] == "Fresher Candidate"
            for job in jobs
        )

        self.stats["manual_review"] = sum(
            job["search_status"] == "Manual Review"
            for job in jobs
        )

        report = {
            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "status": (
                "Completed with source warnings"
                if self.errors
                else "Completed"
            ),

            "statistics": dict(self.stats),
            "selected_jobs": len(jobs),
            "errors": self.errors,
            "database_integration": False,
            "automatic_application": False
        }

        self.save_json(REPORT_PATH, report)

        if not self.stats["successful_requests"]:

            raise RuntimeError(
                "All job search sources failed"
            )

        self.save_json(OUTPUT_PATH, jobs)

        print("\n===== SEARCH SUMMARY =====")

        for key, value in self.stats.items():

            print(f"{key}: {value}")

        if self.errors:

            print("\n===== SOURCE WARNINGS =====")

            for error in self.errors:

                print(error)

        print("\n===== SELECTED JOBS =====")

        for index, job in enumerate(jobs, 1):

            print(f"\nJob {index}")
            print("Title:", job["job_title"])
            print("Company:", job["company"])
            print("Location:", job["location"])
            print("Source:", job["source"])
            print("Experience:", job["experience_status"])
            print("Freshness:", job["job_age_status"])
            print("Status:", job["search_status"])
            print("Apply:", job["apply_link"])

        print("\nOutput: data/independent_jobs.json")
        print("Report: data/job_search_report.json")

        print("\nJob search completed successfully.")

        return jobs


# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":

    agent = JobSearchAgent()

    try:

        agent.run()

    except Exception as error:

        print(
            "Job search failed:",
            type(error).__name__
        )

        raise SystemExit(1)

    finally:

        agent.session.close()