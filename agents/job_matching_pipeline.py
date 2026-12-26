
import json
import re

from pathlib import Path
from urllib.parse import urlparse

from agents.job_deduplicator import JobDeduplicator


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_PATH = BASE_DIR / "data" / "resume_profile.json"
RESULT_PATH = BASE_DIR / "data" / "matched_jobs.json"

MAX_EXPERIENCE = 2
MIN_SKILL_MATCH = 80

# CareerPilot V4 matcher
PREFERRED_LOCATIONS = [
    "secunderabad",
    "hyderabad metropolitan area",
    "hyderabad",
    "nagpur",
    "pune",
    "bangalore",
    "bengaluru",
    "mumbai",
    "navi mumbai",
    "chennai",
    "delhi",
    "noida",
    "gurgaon",
    "gurugram",
    "ahmedabad",
    "surat",
    "gondia",
    "dehradun",
    "kolkata",
    "kochi",
    "indore",
    "india"
]

TARGET_ROLES = [
    "analytics engineer",
    "fraud analyst",
    "fraud analytics engineer",
    "artificial intelligence",
    "ai engineer",
    "ai developer",
    "ai automation",
    "ai automation developer",
    "ai automation engineer",
    "ai/ml",
    "ai ml",
    "ml engineer",
    "ml developer",
    "machine learning",
    "deep learning",
    "generative ai",
    "genai",
    "gen ai",
    "agentic ai",
    "ai agent",
    "ai agents",
    "data scientist",
    "data science",
    "data analyst",
    "python developer",
    "python engineer",
    "computer vision",
    "nlp",
    "natural language processing",
    "applied scientist",
    "ai scientist",
    "ai & data",
    "llm",
    "llms",
    "rag",
    "full stack ai",
    "ai intern",
    "ml intern",
    "python intern"
]

SENIOR_KEYWORDS = [
    "distinguished",
    "staff",
    "engineer iii",
    "engineer iv",
    "scientist iii",
    "scientist iv",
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

ENTRY_LEVEL_KEYWORDS = [
    "fresher",
    "freshers",
    "entry level",
    "entry-level",
    "junior",
    "trainee",
    "graduate",
    "intern",
    "internship",
    "associate"
]

SKILL_ALIASES = {
    "ml": "machine learning",
    "dl": "deep learning",
    "genai": "generative ai",
    "gen ai": "generative ai",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "rag": "retrieval augmented generation",
    "llm": "large language models",
    "llms": "large language models",
    "machine learning algorithms": "machine learning",
    "scikit learn": "scikit-learn",
    "sklearn": "scikit-learn",
    "rest apis": "rest api",
    "restful api": "rest api",
    "restful apis": "rest api",
    "fast api": "fastapi",
    "lang chain": "langchain",
    "lang graph": "langgraph",
    "generative artificial intelligence": "generative ai",
    "rag pipelines": "retrieval augmented generation",
    "rag pipeline": "retrieval augmented generation",
    "ai agent": "ai agents",
    "multi agent systems": "multi-agent systems",
    "numpy": "numpy",
    "postgres": "postgresql"
}


# ==========================================
# JOB MATCHING PIPELINE
# ==========================================

class JobMatchingPipeline:

    def __init__(self):

        self.profile = self.load_profile()
        self.resume_skills = self.get_resume_skills()
        self.deduplicator = JobDeduplicator()

        print(
            f"Resume skills loaded: "
            f"{len(self.resume_skills)}"
        )

    # ======================================
    # LOAD RESUME PROFILE
    # ======================================

    def load_profile(self):

        if not PROFILE_PATH.exists():

            raise FileNotFoundError(
                "Resume profile not found. "
                "Run resume analyzer first."
            )

        with open(
            PROFILE_PATH,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):

            raise ValueError(
                "Invalid resume profile format."
            )

        profile = data.get("profile", data)

        if not isinstance(profile, dict):

            raise ValueError(
                "Invalid profile data."
            )

        return profile

    # ======================================
    # NORMALIZE TEXT
    # ======================================

    def normalize_text(self, text):

        text = str(text or "").casefold()

        text = (
            text.replace("_", " ").replace("–", "-")
            .replace("—", "-")
            .replace("−", "-")
        )

        text = re.sub(
            r"\s+",
            " ",
            text
        ).strip()

        return text

    # ======================================
    # NORMALIZE SKILLS
    # ======================================

    def normalize_skill(self, skill):

        skill = self.normalize_text(skill)

        return SKILL_ALIASES.get(
            skill,
            skill
        )

    # ======================================
    # LOAD RESUME SKILLS
    # ======================================

    def get_resume_skills(self):

        skills = self.profile.get(
            "technical_skills", []
        )

        if not isinstance(skills, list):

            return set()

        return {
            self.normalize_skill(skill)
            for skill in skills
            if isinstance(skill, str)
            and skill.strip()
        }

    # ======================================
    # CHECK KEYWORD
    # ======================================

    def contains_keyword(self, text, keyword):

        pattern = (
            r"(?<!\w)"
            + re.escape(keyword)
            + r"(?!\w)"
        )

        return bool(
            re.search(pattern, text)
        )

    # ======================================
    # CHECK ROLE RELEVANCE
    # ======================================

    def check_role(self, title):

        title = self.normalize_text(title)

        return any(
            self.contains_keyword(title, role)
            for role in TARGET_ROLES
        )

    # ======================================
    # CHECK SENIOR ROLE
    # ======================================

    def check_seniority(self, title):

        title = self.normalize_text(title)

        return any(
            self.contains_keyword(title, keyword)
            for keyword in SENIOR_KEYWORDS
        )

    # ======================================
    # CHECK ENTRY LEVEL TITLE
    # ======================================

    def check_entry_level(self, title):

        title = self.normalize_text(title)

        return any(
            self.contains_keyword(title, keyword)
            for keyword in ENTRY_LEVEL_KEYWORDS
        )

    # ======================================
    # CHECK LOCATION
    # ======================================

    def check_location(self, location):

        location = self.normalize_text(location)

        if not location:

            return "Unknown"

        if re.search(
            r"\b(?:uk only|us only|usa only|"
            r"united states only|canada only|"
            r"europe only)\b",
            location
        ):

            return "Outside preferred locations"

        if "remote" in location:

            if self.contains_keyword(
                location, "india"
            ):

                return "Preferred"

            return "Remote eligibility unknown"

        for city in PREFERRED_LOCATIONS:

            if self.contains_keyword(
                location, city
            ):

                return "Preferred"

        return "Outside preferred locations"

    # ======================================
    # CONVERT EXPERIENCE INTO YEARS
    # ======================================

    def convert_to_years(self, value, unit):

        value = float(value)

        if unit.startswith("month"):

            return value / 12

        return value

    # ======================================
    # STRICT EXPERIENCE FILTER
    # ======================================

    def check_experience(self, experience):

        experience = self.normalize_text(
            experience
        )

        if not experience:

            return "Unknown"

        # Explicit exclusion of freshers

        if re.search(
            r"\b(?:no freshers|"
            r"freshers not allowed|"
            r"freshers not eligible|"
            r"freshers need not apply)\b",
            experience
        ):

            return "Above target experience"

        # Example:
        # 0-2 years
        # 1 to 3 years
        # 6-12 months

        range_pattern = (
            r"(\d+(?:\.\d+)?)"
            r"\s*(years?|yrs?|months?)?"
            r"\s*(?:-|to)\s*"
            r"(\d+(?:\.\d+)?)"
            r"\s*(\+)?\s*"
            r"(years?|yrs?|months?)\b"
        )

        ranges = list(
            re.finditer(
                range_pattern,
                experience
            )
        )

        remaining = experience

        found_evidence = False
        requires_review = False

        for match in ranges:

            minimum = match.group(1)
            first_unit = match.group(2)
            maximum = match.group(3)
            plus = match.group(4)
            last_unit = match.group(5)

            minimum = self.convert_to_years(
                minimum,
                first_unit or last_unit
            )

            maximum = self.convert_to_years(
                maximum,
                last_unit
            )

            if minimum > maximum:

                requires_review = True

            elif minimum > MAX_EXPERIENCE:

                return "Above target experience"

            elif maximum > MAX_EXPERIENCE or plus:

                requires_review = True

            found_evidence = True

            remaining = remaining.replace(
                match.group(0),
                " ",
                1
            )

        # Example:
        # 1 year
        # 2+ years
        # 6 months
        # 3 years

        single_pattern = (
            r"(\d+(?:\.\d+)?)"
            r"\s*(\+)?\s*"
            r"(years?|yrs?|months?)\b"
        )

        single_values = re.findall(
            single_pattern,
            remaining
        )

        for value, plus, unit in single_values:

            value = self.convert_to_years(
                value,
                unit
            )

            if value > MAX_EXPERIENCE:

                return "Above target experience"

            if plus:

                requires_review = True

            found_evidence = True

        # Open-ended experience requirements

        if re.search(
            r"\b(?:at least|minimum|"
            r"more than|or more|and above)\b",
            experience
        ) and found_evidence:

            requires_review = True

        if requires_review:

            return "Unknown - needs verification"

        if found_evidence:

            return "Within target range"

        # Explicit fresher eligibility

        if re.search(
            r"\b(?:freshers?|"
            r"no experience required|"
            r"zero experience|"
            r"no prior experience required)\b",
            experience
        ):

            return "Within target range"

        return "Unknown - needs verification"

    # ======================================
    # VALIDATE APPLICATION LINK FORMAT
    # ======================================

    def check_apply_link(self, link):

        if not isinstance(link, str):

            return False

        try:

            parsed = urlparse(link.strip())

            return bool(
                parsed.scheme == "https"
                and parsed.hostname
                and not parsed.username
                and not parsed.password
                and parsed.path.strip("/")
            )

        except ValueError:

            return False

    # ======================================
    # MATCH TECHNICAL SKILLS
    # ======================================

    def match_skills(self, required_skills):

        if not isinstance(
            required_skills, list
        ):

            required_skills = []

        required_skills = [
            skill.strip()
            for skill in required_skills
            if isinstance(skill, str)
            and skill.strip()
        ]

        if not required_skills:

            return {
                "skill_match_score": None,
                "matched_skills": [],
                "missing_skills": [],
                "skill_status": "Skills not provided"
            }

        matched = []
        missing = []

        for requirement in dict.fromkeys(
            required_skills
        ):

            # Handle alternative skills:
            # Python / R
            # Python or Java

            alternatives = re.split(
                r"\s*(?:/|\bor\b)\s*",
                requirement,
                flags=re.IGNORECASE
            )

            requirement_matched = False

            for alternative in alternatives:

                # Handle combined requirements:
                # SQL & BigQuery

                combined = re.split(
                    r"\s*(?:&|\band\b)\s*",
                    alternative,
                    flags=re.IGNORECASE
                )

                normalized = [
                    self.normalize_skill(skill)
                    for skill in combined
                    if skill.strip()
                ]

                if normalized and all(
                    skill in self.resume_skills
                    for skill in normalized
                ):

                    requirement_matched = True
                    break

            if requirement_matched:

                matched.append(requirement)

            else:

                missing.append(requirement)

        total = len(matched) + len(missing)

        score = (
            round(len(matched) / total * 100, 2)
            if total
            else None
        )

        return {
            "skill_match_score": score,
            "matched_skills": matched,
            "missing_skills": missing,
            "skill_status": "Compared with resume"
        }

    # ======================================
    # MATCH INDIVIDUAL JOB
    # ======================================

    def match_job(self, job):

        result = dict(job)

        title = job.get("job_title", "")

        role_relevant = self.check_role(title)
        senior_role = self.check_seniority(title)
        entry_level_role = self.check_entry_level(title)

        location_status = self.check_location(
            job.get("location", "")
        )

        experience_status = self.check_experience(
            job.get("experience", "")
        )

        valid_apply_link = self.check_apply_link(
            job.get("apply_link", "")
        )

        skill_result = self.match_skills(
            job.get("required_skills", [])
        )

        skill_score = skill_result[
            "skill_match_score"
        ]

        # ==================================
        # RELEVANCE SCORE
        # ==================================

        relevance_score = 0

        if role_relevant:

            relevance_score += 40

        if location_status == "Preferred":

            relevance_score += 20

        if experience_status == "Within target range":

            relevance_score += 20

        if skill_score is not None:

            relevance_score += skill_score * 0.20

        relevance_score = round(
            relevance_score,
            2
        )

        # ==================================
        # FRESHER ELIGIBILITY FILTER
        # ==================================

        fresher_eligible = (
            role_relevant
            and not senior_role
            and location_status == "Preferred"
            and experience_status == "Within target range"
            and valid_apply_link
        )

        rejection_reasons = []
        review_reasons = []

        if senior_role:

            rejection_reasons.append(
                "Senior-level position"
            )

        if not role_relevant:

            rejection_reasons.append(
                "Role does not match target AI roles"
            )

        if experience_status == "Above target experience":

            rejection_reasons.append(
                "Experience requirement exceeds target range "
                "or excludes freshers"
            )

        if location_status == "Outside preferred locations":

            rejection_reasons.append(
                "Outside preferred locations"
            )

        if experience_status not in (
            "Within target range",
            "Above target experience"
        ):

            review_reasons.append(
                "Fresher eligibility not confirmed"
            )

        if location_status not in (
            "Preferred",
            "Outside preferred locations"
        ):

            review_reasons.append(
                "Location eligibility not confirmed"
            )

        if not valid_apply_link:

            review_reasons.append(
                "Valid application link unavailable"
            )

        if skill_score is None:

            review_reasons.append(
                "Required skills not provided"
            )

        elif skill_score < MIN_SKILL_MATCH:

            review_reasons.append(
                "Skill match below preferred threshold"
            )

        # ==================================
        # PRIORITY CLASSIFICATION
        # ==================================

        if rejection_reasons:

            priority = "Low Priority"

            fresher_status = "Rejected"

        elif not fresher_eligible:

            priority = "Needs More Information"

            fresher_status = "Manual Review"

        elif (
            skill_score is not None
            and skill_score >= MIN_SKILL_MATCH
        ):

            priority = "High Priority Candidate"

            fresher_status = "Eligible"

        else:

            priority = "Review Required"

            fresher_status = "Eligible"

        # ==================================
        # FINAL MATCHING RESULT
        # ==================================

        result.update(skill_result)

        result.update({

            "role_relevant": role_relevant,

            "senior_role": senior_role,

            "entry_level_role": entry_level_role,

            "location_status": location_status,

            "experience_status": experience_status,

            "fresher_eligible": fresher_eligible,

            "fresher_status": fresher_status,

            "valid_apply_link": valid_apply_link,

            "relevance_score": relevance_score,

            "recommendation": priority,

            "rejection_reasons": rejection_reasons,

            "review_reasons": review_reasons,

            "verification_status": job.get(
                "verification_status",
                "Not verified"
            )

        })

        return result

    # ======================================
    # PROCESS PENDING JOBS
    # ======================================

    def process_jobs(self):

        jobs = self.deduplicator.get_pending_jobs()

        print(
            f"Pending jobs loaded: {len(jobs)}"
        )

        results = []

        for job in jobs:

            matched_job = self.match_job(job)

            results.append(matched_job)

        priority_order = {
            "High Priority Candidate": 4,
            "Review Required": 3,
            "Needs More Information": 2,
            "Low Priority": 1
        }

        results.sort(
            key=lambda job: (
                job["fresher_eligible"],
                priority_order.get(
                    job["recommendation"], 0
                ),
                job["relevance_score"]
            ),
            reverse=True
        )

        return results

    # ======================================
    # SAVE MATCHING RESULTS
    # ======================================

    def save_results(self, results):

        RESULT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temp_path = RESULT_PATH.with_suffix(
            ".tmp"
        )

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

        temp_path.replace(RESULT_PATH)

        print(
            "\nMatching results saved successfully."
        )

    # ======================================
    # DISPLAY MATCHING RESULTS
    # ======================================

    def display_results(self, results):

        print("\n===== JOB MATCHING RESULTS =====")

        for index, job in enumerate(
            results,
            start=1
        ):

            print(f"\nJob Number: {index}")

            print(
                f"Title: "
                f"{job.get('job_title', '')}"
            )

            print(
                f"Company: "
                f"{job.get('company', '')}"
            )

            print(
                f"Location: "
                f"{job.get('location', '')}"
            )

            print(
                f"Location Status: "
                f"{job['location_status']}"
            )

            print(
                f"Experience: "
                f"{job.get('experience') or 'Unknown'}"
            )

            print(
                f"Experience Status: "
                f"{job['experience_status']}"
            )

            print(
                f"Fresher Status: "
                f"{job['fresher_status']}"
            )

            print(
                f"Fresher Eligible: "
                f"{job['fresher_eligible']}"
            )

            print(
                f"Senior Role: "
                f"{job['senior_role']}"
            )

            print(
                f"Entry Level Role: "
                f"{job['entry_level_role']}"
            )

            score = job["skill_match_score"]

            if score is None:

                print("Skill Match: Unknown")

            else:

                print(f"Skill Match: {score}%")

            print(
                f"Relevance Score: "
                f"{job['relevance_score']}/100"
            )

            print(
                f"Priority: "
                f"{job['recommendation']}"
            )

            print(
                f"Matched Skills: "
                f"{job['matched_skills']}"
            )

            print(
                f"Missing Skills: "
                f"{job['missing_skills']}"
            )

            print(
                f"Verification: "
                f"{job['verification_status']}"
            )

            print(
                f"Apply Link: "
                f"{job.get('apply_link') or 'Unavailable'}"
            )

            if job["rejection_reasons"]:

                print(
                    f"Rejection Reasons: "
                    f"{job['rejection_reasons']}"
                )

            if job["review_reasons"]:

                print(
                    f"Review Reasons: "
                    f"{job['review_reasons']}"
                )

            print("-" * 60)

        # ==================================
        # MATCHING SUMMARY
        # ==================================

        print("\n===== MATCHING SUMMARY =====")

        print(
            f"Total jobs processed: {len(results)}"
        )

        priorities = [
            "High Priority Candidate",
            "Review Required",
            "Needs More Information",
            "Low Priority"
        ]

        for priority in priorities:

            count = sum(
                job["recommendation"] == priority
                for job in results
            )

            print(f"{priority}: {count}")

        eligible = sum(
            job["fresher_eligible"]
            for job in results
        )

        manual_review = sum(
            job["fresher_status"] == "Manual Review"
            for job in results
        )

        rejected = sum(
            job["fresher_status"] == "Rejected"
            for job in results
        )

        print("\n===== FRESHER FILTER SUMMARY =====")

        print(f"Target-range jobs: {eligible}")
        print(f"Manual review jobs: {manual_review}")
        print(f"Rejected jobs: {rejected}")

        print(
            "\nNote: Matching results are preliminary. "
            "Job availability and actual candidate "
            "eligibility require verification."
        )


# ==========================================
# MAIN EXECUTION
# ==========================================

if __name__ == "__main__":

    try:

        print(
            "\n===== CAREERPILOT JOB MATCHING ====="
        )

        pipeline = JobMatchingPipeline()

        results = pipeline.process_jobs()

        pipeline.save_results(results)

        pipeline.display_results(results)

        print(
            "\nJob matching completed successfully."
        )

    except Exception as e:

        print(
            f"\nJob matching failed: "
            f"{type(e).__name__}: {e}"
        )

        raise SystemExit(1)
