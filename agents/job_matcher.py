
import json
import re
from pathlib import Path


class JobMatcher:

    def __init__(self):

        self.profile_path = (
            Path(__file__).resolve().parent.parent
            / "data"
            / "resume_profile.json"
        )

        self.profile = self.load_profile()

        self.skills = self.profile["technical_skills"]

    # ======================================
    # LOAD CACHED RESUME PROFILE
    # ======================================

    def load_profile(self):

        if not self.profile_path.exists():

            raise FileNotFoundError(
                "Resume profile not found. "
                "Run resume_analyzer first."
            )

        with open(
            self.profile_path,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        return data["profile"]

    # ======================================
    # NORMALIZE TEXT
    # ======================================

    def normalize(self, text):

        text = text.casefold()

        text = text.replace("‑", "-")
        text = text.replace("–", "-")

        return " ".join(text.split())

    # ======================================
    # CHECK SKILL
    # ======================================

    def contains_skill(self, text, skill):

        pattern = (
            r"(?<!\w)"
            + re.escape(self.normalize(skill))
            + r"(?!\w)"
        )

        return bool(
            re.search(pattern, self.normalize(text))
        )

    # ======================================
    # MATCH JOB REQUIREMENTS
    # ======================================

    def match_job(self, job):

        required_skills = list(
            dict.fromkeys(
                self.normalize(skill)
                for skill in job.get(
                    "required_skills", []
                )
                if skill.strip()
            )
        )

        matched_skills = []
        missing_skills = []

        resume_skills = {
            self.normalize(skill)
            for skill in self.skills
        }

        for skill in required_skills:

            if skill in resume_skills:

                matched_skills.append(skill)

            else:

                missing_skills.append(skill)

        if required_skills:

            score = round(
                len(matched_skills)
                / len(required_skills)
                * 100,
                2
            )

        else:

            score = None

        # Experience screening

        min_experience = job.get("min_experience")

        if min_experience is None:

            experience_status = "Manual review"

        elif min_experience <= 2:

            experience_status = "Within target range"

        else:

            experience_status = "Outside target range"

        # Location screening

        preferred_locations = [
            "hyderabad",
            "nagpur",
            "pune",
            "bangalore",
            "bengaluru",
            "remote"
        ]

        location = self.normalize(
            job.get("location", "")
        )

        location_match = any(
            self.contains_skill(location, city)
            for city in preferred_locations
        )

        # Recommendation

        if experience_status == "Outside target range":

            recommendation = "Skip - Experience"

        elif score is None:

            recommendation = "Manual Review"

        elif (
            score >= 80
            and location_match
            and experience_status == "Within target range"
        ):

            recommendation = "High Priority"

        elif score >= 60:

            recommendation = "Review and Apply"

        else:

            recommendation = "Low Priority"

        return {
            "job_title": job.get("title", ""),
            "company": job.get("company", ""),
            "location": job.get("location", ""),
            "skill_match_score": score,
            "matched_skills": matched_skills,
            "missing_skills": missing_skills,
            "experience_status": experience_status,
            "location_match": location_match,
            "recommendation": recommendation,
            "apply_link": job.get("apply_link", "")
        }


# ==========================================
# TEST JOB MATCHING AGENT
# ==========================================

if __name__ == "__main__":

    matcher = JobMatcher()

    sample_job = {
        "title": "Generative AI Engineer",
        "company": "Demo AI Company",
        "location": "Hyderabad",
        "min_experience": 0,
        "required_skills": [
            "Python",
            "LangChain",
            "FastAPI",
            "FAISS",
            "SQL",
            "Kubernetes"
        ],
        "apply_link": ""
    }

    result = matcher.match_job(sample_job)

    print("\n===== JOB MATCHING RESULT =====\n")

    print(
        json.dumps(
            result,
            indent=4,
            ensure_ascii=False
        )
    )
