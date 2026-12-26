import os
import re
import json
import argparse
import requests

from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit
from collections import Counter
from dotenv import load_dotenv

from agents.job_search_agent import JobSearchAgent


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"

INPUT_PATH = DATA_DIR / "matched_jobs.json"
SOURCE_PATH = DATA_DIR / "independent_jobs.json"

OUTPUT_PATH = DATA_DIR / "resolved_jobs.json"
REPORT_PATH = DATA_DIR / "link_resolution_report.json"

JSEARCH_API_KEY = os.getenv("JSEARCH_API_KEY", "")

MAX_API_SEARCHES = 2

AGGREGATOR_DOMAINS = [
    "jooble.org",
    "linkedin.com",
    "naukri.com",
    "indeed.com",
    "shine.com",
    "jobrapido.com",
    "glassdoor.com",
    "foundit.in",
    "instahyre.com"
]


# Previously verified official employer links.

KNOWN_OFFICIAL_LINKS = {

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


# ==========================================
# EMPLOYER LINK RESOLVER AGENT
# ==========================================

class JobLinkResolver:

    def __init__(self, enable_search=False):

        self.enable_search = enable_search

        self.stats = Counter()

        self.search_agent = JobSearchAgent()

        self.session = self.search_agent.session

        self.api_searches = 0

        self.search_blocked = False

        self.source_jobs = self.load_json(
            SOURCE_PATH
        )


    # ======================================
    # LOAD AND SAVE JSON
    # ======================================

    @staticmethod
    def load_json(path):

        if not path.exists():
            return []

        data = json.loads(
            path.read_text(
                encoding="utf-8-sig"
            )
        )

        if not isinstance(data, list):

            raise ValueError(
                f"Invalid JSON format: {path.name}"
            )

        return data


    @staticmethod
    def save_json(path, data):

        temp = path.with_suffix(".tmp")

        temp.write_text(
            json.dumps(
                data,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        temp.replace(path)


    # ======================================
    # NORMALIZATION
    # ======================================

    @staticmethod
    def normalize(value):

        value = str(value or "").casefold()

        return re.sub(
            r"[\W_]+",
            " ",
            value
        ).strip()


    def normalize_location(self, location):

        location = self.normalize(location)

        aliases = {

            "secunderabad": "hyderabad",
            "bangalore": "bengaluru",
            "gurgaon": "gurugram"
        }

        for old, new in aliases.items():

            location = re.sub(
                r"\b" + old + r"\b",
                new,
                location
            )

        return location


    # ======================================
    # VALIDATE LINK FORMAT
    # ======================================

    def valid_link(self, url):

        try:

            parsed = urlsplit(str(url or ""))

            return bool(

                parsed.scheme == "https"

                and parsed.hostname

                and not parsed.username

                and not parsed.password

                and parsed.port in (None, 443)

                and parsed.path.strip("/")
            )

        except ValueError:

            return False


    # ======================================
    # CHECK AGGREGATOR LINKS
    # ======================================

    def is_aggregator(self, url):

        if not self.valid_link(url):
            return False

        host = urlsplit(url).hostname.lower()

        return any(

            host == domain

            or host.endswith("." + domain)

            for domain in AGGREGATOR_DOMAINS
        )


    # ======================================
    # JOB IDENTITY MATCHING
    # ======================================

    def same_job(self, expected, candidate):

        title_match = (

            self.normalize(expected.get("job_title"))

            == self.normalize(candidate.get("job_title"))
        )

        company_match = (

            self.normalize(expected.get("company"))

            == self.normalize(candidate.get("company"))
        )

        location1 = self.normalize_location(
            expected.get("location")
        )

        location2 = self.normalize_location(
            candidate.get("location")
        )

        location_match = bool(

            location1

            and location2

            and (
                location1 == location2

                or location1 in location2

                or location2 in location1
            )
        )

        return (
            title_match
            and company_match
            and location_match
        )


    # ======================================
    # SEARCH EXISTING COLLECTED JOBS
    # ======================================

    def find_existing_link(self, job):

        for candidate in self.source_jobs:

            link = candidate.get("apply_link", "")

            if not self.same_job(job, candidate):
                continue

            if not candidate.get("direct_apply"):
                continue

            if not self.valid_link(link):
                continue

            if self.is_aggregator(link):
                continue

            return link

        return ""


    # ======================================
    # JSEARCH OFFICIAL LINK SEARCH
    # ======================================

    def search_jsearch(self, job):

        if not self.enable_search:
            return ""

        if self.search_blocked:
            return ""

        if not JSEARCH_API_KEY:
            return ""

        if self.api_searches >= MAX_API_SEARCHES:
            return ""

        # Share quota with the existing Job Search Agent.

        if not self.search_agent.reserve_jsearch_request():

            print("Shared JSearch quota reached")

            self.search_blocked = True

            return ""

        self.api_searches += 1

        query = (
            f"{job.get('job_title', '')} "
            f"{job.get('company', '')} "
            f"{job.get('location', '')}"
        )

        try:

            response = self.session.get(

                "https://api.openwebninja.com/"
                "jsearch/search-v2",

                headers={
                    "x-api-key": JSEARCH_API_KEY
                },

                params={
                    "query": query,
                    "country": "in",
                    "num_pages": 1
                },

                timeout=60
            )

            if response.status_code in (
                401, 403, 429
            ):

                self.search_blocked = True

                return ""

            if response.status_code != 200:
                return ""

            result = response.json()

            data = result.get("data") or {}

            jobs = data.get("jobs", [])

            for item in jobs:

                candidate = {

                    "job_title": item.get(
                        "job_title"
                    ),

                    "company": item.get(
                        "employer_name"
                    ),

                    "location": item.get(
                        "job_location"
                    )
                }

                if not self.same_job(job, candidate):
                    continue

                for option in (
                    item.get("apply_options") or []
                ):

                    link = option.get(
                        "apply_link", ""
                    )

                    if (

                        option.get("is_direct") is True

                        and self.valid_link(link)

                        and not self.is_aggregator(link)

                    ):

                        return link

                link = item.get("job_apply_link", "")

                if (

                    item.get("job_apply_is_direct") is True

                    and self.valid_link(link)

                    and not self.is_aggregator(link)

                ):

                    return link

        except (
            requests.RequestException,
            ValueError,
            TypeError,
            AttributeError
        ) as error:

            print(
                "Link search failed:",
                type(error).__name__
            )

        return ""


    # ======================================
    # RESOLVE INDIVIDUAL JOB
    # ======================================

    def resolve_job(self, job):

        result = dict(job)

        original_link = job.get(
            "apply_link", ""
        )

        result["original_apply_link"] = (
            original_link
        )

        result["official_apply_link"] = ""

        result["link_resolution_status"] = (
            "Unresolved"
        )

        result["link_resolution_source"] = ""

        if (

            job.get("senior_role") is True

            or job.get("fresher_status") == "Rejected"

        ):

            result["link_resolution_status"] = (
                "Skipped - unsuitable job"
            )

            self.stats["skipped_jobs"] += 1

            return result


        # Keep an existing direct link.

        if (

            job.get("direct_apply") is True

            and self.valid_link(original_link)

            and not self.is_aggregator(original_link)

        ):

            link = original_link

            source = "Existing direct link"

        else:

            key = (

                self.normalize(job.get("company")),

                self.normalize(job.get("job_title"))
            )

            link = KNOWN_OFFICIAL_LINKS.get(
                key, ""
            )

            source = "Known official listing"

            if not link:

                link = self.find_existing_link(job)

                source = "Existing collected jobs"

            if not link and job.get(
                "fresher_eligible"
            ) is True:

                link = self.search_jsearch(job)

                source = "JSearch direct apply option"


        # Resolution does not establish job availability.

        if (

            self.valid_link(link)

            and not self.is_aggregator(link)

        ):

            result["official_apply_link"] = link

            result["apply_link"] = link

            result["link_resolution_status"] = (
                "Direct link candidate found"
            )

            result["link_resolution_source"] = source

            self.stats["resolved_links"] += 1

        else:

            self.stats["unresolved_links"] += 1

        return result


    # ======================================
    # RUN RESOLVER
    # ======================================

    def run(self):

        print(
            "\n===== CAREERPILOT LINK RESOLVER ====="
        )

        jobs = self.load_json(INPUT_PATH)

        print(f"Jobs loaded: {len(jobs)}")

        print(
            f"External API search: {self.enable_search}"
        )

        results = []

        for index, job in enumerate(jobs, 1):

            result = self.resolve_job(job)

            results.append(result)

            print(
                f"\n{index}. "
                f"{job.get('job_title')} | "
                f"{job.get('company')}"
            )

            print(
                "Status:",
                result["link_resolution_status"]
            )

            if result["official_apply_link"]:

                print(
                    "Official link candidate:",
                    result["official_apply_link"]
                )

        self.stats["total_jobs"] = len(jobs)

        self.stats["api_searches"] = (
            self.api_searches
        )

        self.save_json(
            OUTPUT_PATH,
            results
        )

        self.save_json(

            REPORT_PATH,

            {

                "generated_at": datetime.now(
                    timezone.utc
                ).isoformat(),

                "statistics": dict(self.stats),

                "automatic_application": False
            }
        )

        print(
            "\n===== LINK RESOLUTION SUMMARY ====="
        )

        for key, value in self.stats.items():

            print(f"{key}: {value}")

        print(
            "\nOutput: data/resolved_jobs.json"
        )

        print(
            "Report: data/link_resolution_report.json"
        )

        print(
            "\nLink resolution completed."
        )

        return results


# ==========================================
# MAIN EXECUTION
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--search",
        action="store_true"
    )

    args = parser.parse_args()

    resolver = JobLinkResolver(
        enable_search=args.search
    )

    try:

        resolver.run()

    finally:

        resolver.session.close()