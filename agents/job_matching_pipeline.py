
import json
import re

from pathlib import Path

from agents.job_deduplicator import JobDeduplicator


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_PATH = BASE_DIR / "data" / "resume_profile.json"

RESULT_PATH = BASE_DIR / "data" / "matched_jobs.json"

PREFERRED_LOCATIONS = [
    "hyderabad",
    "nagpur",
    "pune",
    "bangalore",
    "bengaluru"
]

TARGET_ROLES = [
    "artificial intelligence",
    "ai engineer",
    "ai developer",
    "ai automation",
    "machine learning",
    "deep learning",
    "generative ai",
    "genai",
    "agentic ai",
    "data scientist",
    "data science",
    "data analyst",
    "python developer",
    "computer vision",
    "nlp",
    "applied scientist",
    "ai & data",
    "llm",
    "rag"
]

SENIOR_KEYWORDS = [
    "senior",
    "sr",
    "lead",
    "principal",
    "manager",
    "director",
    "architect",
    "head"
]

MAX_EXPERIENCE = 2


# ==========================================
# SKILL ALIASES
# ==========================================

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
    "rest apis": "rest api"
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

        return data.get("profile", data)

    # ======================================
    # NORMALIZE TEXT
    # ======================================

    def normalize_text(self, text):

        text = str(text or "").casefold()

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

        return {
            self.normalize_skill(skill)
            for skill in skills
            if isinstance(skill, str)
            and skill.strip()
        }

    # ======================================
    # CHECK ROLE RELEVANCE
    # ======================================

    def check_role(self, title):

        title = self.normalize_text(title)

        for role in TARGET_ROLES:

            pattern = (
                r"(?<!\w)"
                + re.escape(role)
                + r"(?!\w)"
            )

            if re.search(pattern, title):

                return True

        return False

    # ======================================
    # CHECK SENIOR ROLE
    # ======================================

    def check_seniority(self, title):

        title = self.normalize_text(title)

        return any(
            re.search(
                r"\b" + re.escape(word) + r"\b",
                title
            )
            for word in SENIOR_KEYWORDS
        )

    # ======================================
    # CHECK LOCATION
    # ======================================

    def check_location(self, location):

        location = self.normalize_text(
            location
        )

        if not location:

            return "Unknown"

        if "remote" in location:

            if "india" in location:

                return "Preferred"

            return "Remote eligibility unknown"

        for city in PREFERRED_LOCATIONS:

            if re.search(
                r"\b" + re.escape(city) + r"\b",
                location
            ):

                return "Preferred"

        return "Outside preferred locations"

    # ======================================
    # CHECK EXPERIENCE
    # ======================================

    def check_experience(self, experience):

        experience = self.normalize_text(
            experience
        )

        if not experience:

            return "Unknown"

        if re.search(
            r"\bfreshers?\b",
            experience
        ):

            return "Within target range"

        # Do not treat company ratings such
        # as 3.2 or 3.5 as experience.

        if not re.search(
            r"\b(years?|yrs?|months?)\b",
            experience
        ):

            return "Unknown - needs verification"

        numbers = re.findall(
            r"\d+(?:\.\d+)?",
            experience
        )

        if not numbers:

            return "Unknown"

        minimum = float(numbers[0])

        if "month" in experience:

            minimum = minimum / 12

        if minimum <= MAX_EXPERIENCE:

            return "Within target range"

        return "Above target experience"

    # ======================================
    # MATCH TECHNICAL SKILLS
    # ======================================

    def match_skills(self, required_skills):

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
            # Looker / Tableau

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

        score = round(
            len(matched) / total * 100,
            2
        ) if total else None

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

        location_status = self.check_location(
            job.get("location", "")
        )

        experience_status = self.check_experience(
            job.get("experience", "")
        )

        skill_result = self.match_skills(
            job.get("required_skills", [])
        )

        skill_score = skill_result[
            "skill_match_score"
        ]

        # Preliminary relevance score.
        # This is not a verified eligibility score.

        relevance_score = 0

        if role_relevant:

            relevance_score += 40

        if location_status == "Preferred":

            relevance_score += 20

        if (
            experience_status
            == "Within target range"
        ):

            relevance_score += 20

        if skill_score is not None:

            relevance_score += (
                skill_score * 0.20
            )

        relevance_score = round(
            relevance_score,
            2
        )

        # ==================================
        # PRIORITY CLASSIFICATION
        # ==================================

        if (
            senior_role
            or not role_relevant
            or experience_status
            == "Above target experience"
            or location_status
            == "Outside preferred locations"
        ):

            priority = "Low Priority"

        elif (
            role_relevant
            and location_status == "Preferred"
            and experience_status
            == "Within target range"
            and skill_score is not None
            and skill_score >= 80
            and job.get("apply_link")
        ):

            priority = "High Priority Candidate"

        elif (
            role_relevant
            and location_status == "Preferred"
        ):

            priority = "Review Required"

        else:

            priority = "Needs More Information"

        result.update(skill_result)

        result.update({

            "role_relevant": role_relevant,

            "senior_role": senior_role,

            "location_status": location_status,

            "experience_status": experience_status,

            "relevance_score": relevance_score,

            "recommendation": priority,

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

        results.sort(
            key=lambda job: (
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

            print(
                f"\nJob Number: {index}"
            )

            print(
                f"Title: {job['job_title']}"
            )

            print(
                f"Company: {job['company']}"
            )

            print(
                f"Location: {job['location']}"
            )

            print(
                f"Location Status: "
                f"{job['location_status']}"
            )

            print(
                f"Experience Status: "
                f"{job['experience_status']}"
            )

            score = job["skill_match_score"]

            if score is None:

                print(
                    "Skill Match: Unknown"
                )

            else:

                print(
                    f"Skill Match: {score}%"
                )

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

            print("-" * 60)

        print("\n===== MATCHING SUMMARY =====")

        print(
            f"Total jobs processed: "
            f"{len(results)}"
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
