
import json
import re

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_PATH = BASE_DIR / "data" / "verified_jobs.json"

OUTPUT_PATH = BASE_DIR / "data" / "recruiter_analysis.json"

SKILL_ALIASES = {
    "ml": "machine learning",
    "machine learning algorithms": "machine learning",
    "dl": "deep learning",
    "genai": "generative ai",
    "gen ai": "generative ai",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "llm": "large language models",
    "llms": "large language models",
    "rag": "retrieval augmented generation",
    "rag pipelines": "retrieval augmented generation",
    "rest apis": "rest api",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn"
}


# ==========================================
# RECRUITER ANALYZER AGENT
# ==========================================

class RecruiterAnalyzer:

    def __init__(self):

        self.jobs = self.load_jobs()

        print(f"Jobs loaded: {len(self.jobs)}")

    # ======================================
    # LOAD JOB DATA
    # ======================================

    def load_jobs(self):

        if not INPUT_PATH.exists():

            raise FileNotFoundError(
                "verified_jobs.json not found. "
                "Run job verifier first."
            )

        with open(
            INPUT_PATH,
            "r",
            encoding="utf-8"
        ) as file:

            jobs = json.load(file)

        if not isinstance(jobs, list):

            raise ValueError("Invalid job data format.")

        return jobs

    # ======================================
    # NORMALIZE TEXT
    # ======================================

    def normalize_text(self, text):

        text = str(text or "").casefold()

        text = text.replace("_", " ")

        return re.sub(
            r"\s+", " ", text
        ).strip()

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
    # NORMALIZE LOCATION
    # ======================================

    def normalize_location(self, location):

        location = self.normalize_text(location)

        if not location:
            return "Unknown"

        if "remote" in location:
            return "Remote"

        if (
            "bangalore" in location
            or "bengaluru" in location
        ):
            return "Bengaluru"

        return location.title()

    # ======================================
    # CLASSIFY JOB ROLE
    # ======================================

    def classify_role(self, title):

        title = self.normalize_text(title)

        role_patterns = [
            (
                "AI Automation",
                ["ai automation", "automation engineer"]
            ),
            (
                "Agentic AI",
                ["agentic ai", "ai agent", "multi-agent"]
            ),
            (
                "Generative AI",
                ["generative ai", "genai", "llm", "rag"]
            ),
            (
                "Computer Vision",
                ["computer vision", "image processing"]
            ),
            (
                "Machine Learning",
                ["machine learning", "ml engineer"]
            ),
            (
                "Deep Learning",
                ["deep learning"]
            ),
            (
                "Data Science",
                ["data scientist", "data science"]
            ),
            (
                "Data Analytics",
                ["data analyst", "data analytics"]
            ),
            (
                "Applied Science",
                ["applied scientist"]
            ),
            (
                "Decision Science",
                ["decision scientist"]
            ),
            (
                "Python Development",
                ["python developer"]
            ),
            (
                "AI Engineering",
                [
                    "artificial intelligence",
                    "ai engineer",
                    "ai developer",
                    "ai & data"
                ]
            ),
            (
                "NLP",
                ["nlp", "natural language processing"]
            )
        ]

        for category, keywords in role_patterns:

            for keyword in keywords:

                pattern = (
                    r"(?<!\w)"
                    + re.escape(keyword)
                    + r"(?!\w)"
                )

                if re.search(pattern, title):

                    return category

        return "Other"

    # ======================================
    # ANALYZE SKILL DEMAND
    # ======================================

    def analyze_skill_demand(self, jobs):

        skill_counts = Counter()

        requirement_counts = Counter()

        jobs_with_skills = 0

        for job in jobs:

            requirements = job.get(
                "required_skills", []
            )

            if not isinstance(requirements, list):
                continue

            requirements = [
                item.strip()
                for item in requirements
                if isinstance(item, str)
                and item.strip()
            ]

            if not requirements:
                continue

            jobs_with_skills += 1

            unique_skills = set()

            unique_requirements = set()

            for requirement in requirements:

                unique_requirements.add(
                    self.normalize_text(requirement)
                )

                # Individual skill mentions.
                # Alternatives are not treated as
                # individually mandatory skills.

                parts = re.split(
                    r"\s*(?:/|&|\bor\b|\band\b)\s*",
                    requirement,
                    flags=re.IGNORECASE
                )

                for part in parts:

                    skill = self.normalize_skill(part)

                    if skill:

                        unique_skills.add(skill)

            skill_counts.update(unique_skills)

            requirement_counts.update(
                unique_requirements
            )

        skill_demand = []

        for skill, count in skill_counts.most_common():

            percentage = round(
                count / jobs_with_skills * 100,
                2
            ) if jobs_with_skills else 0

            skill_demand.append({
                "skill": skill,
                "job_mentions": count,
                "percentage_of_jobs_with_skills": (
                    percentage
                )
            })

        return {
            "jobs_with_skills": jobs_with_skills,

            "jobs_without_skills": (
                len(jobs) - jobs_with_skills
            ),

            "skill_data_coverage": round(
                jobs_with_skills / len(jobs) * 100,
                2
            ) if jobs else 0,

            "unique_skill_mentions": len(skill_counts),

            "skill_demand": skill_demand,

            "original_requirements": dict(
                requirement_counts.most_common()
            )
        }

    # ======================================
    # ANALYZE EXPERIENCE
    # ======================================

    def analyze_experience(self, jobs):

        counts = Counter()

        for job in jobs:

            status = job.get(
                "experience_status", "Unknown"
            )

            counts[status] += 1

        return dict(counts)

    # ======================================
    # ANALYZE RECRUITER NAMES
    # ======================================

    def analyze_recruiters(self, jobs):

        recruiters = Counter()

        for job in jobs:

            name = str(
                job.get("recruiter_name") or ""
            ).strip()

            if name:

                recruiters[name] += 1

        return dict(recruiters.most_common())

    # ======================================
    # COMPANY-WISE ANALYSIS
    # ======================================

    def analyze_companies(self, jobs):

        companies = {}

        for job in jobs:

            company = str(
                job.get("company") or "Unknown"
            ).strip()

            if company not in companies:

                companies[company] = {
                    "job_count": 0,
                    "roles": [],
                    "locations": [],
                    "skill_requirements": [],
                    "verification_statuses": []
                }

            record = companies[company]

            record["job_count"] += 1

            record["roles"].append(
                job.get("job_title", "")
            )

            record["locations"].append(
                self.normalize_location(
                    job.get("location", "")
                )
            )

            record["skill_requirements"].extend(
                job.get("required_skills") or []
            )

            record["verification_statuses"].append(
                job.get(
                    "verification_status",
                    "Not verified"
                )
            )

        for record in companies.values():

            for key in [
                "roles",
                "locations",
                "skill_requirements",
                "verification_statuses"
            ]:

                record[key] = list(
                    dict.fromkeys(record[key])
                )

        return companies

    # ======================================
    # FILTER RELEVANT NON-SENIOR JOBS
    # ======================================

    def get_target_jobs(self):

        target_jobs = []

        excluded_statuses = {
            "Expired evidence",
            "Listing unavailable"
        }

        for job in self.jobs:

            if job.get(
                "verification_status"
            ) in excluded_statuses:
                continue

            if job.get("senior_role", False):
                continue

            if job.get(
                "experience_status"
            ) == "Above target experience":
                continue

            if job.get(
                "location_status"
            ) == "Outside preferred locations":
                continue

            category = self.classify_role(
                job.get("job_title", "")
            )

            if category == "Other":
                continue

            target_jobs.append(job)

        return target_jobs

    # ======================================
    # COMPLETE RECRUITER ANALYSIS
    # ======================================

    def analyze(self):

        target_jobs = self.get_target_jobs()

        all_skill_analysis = (
            self.analyze_skill_demand(self.jobs)
        )

        target_skill_analysis = (
            self.analyze_skill_demand(target_jobs)
        )

        location_counts = Counter(

            self.normalize_location(
                job.get("location", "")
            )

            for job in self.jobs
        )

        role_counts = Counter(

            self.classify_role(
                job.get("job_title", "")
            )

            for job in self.jobs
        )

        source_counts = Counter(

            job.get("source") or "Unknown"

            for job in self.jobs
        )

        verification_counts = Counter(

            job.get(
                "verification_status",
                "Not verified"
            )

            for job in self.jobs
        )

        active_jobs = [

            job for job in self.jobs

            if job.get(
                "verification_status"
            ) == "Active evidence"
        ]

        jobs_with_descriptions = sum(

            bool(
                job.get("job_description")
                or job.get("verified_job_description")
            )

            for job in self.jobs
        )

        jobs_with_verified_descriptions = sum(

            bool(job.get("verified_job_description"))

            for job in self.jobs
        )

        recruiters = self.analyze_recruiters(
            self.jobs
        )

        # Conservative confidence rules.
        # These are project heuristics, not
        # statistical confidence estimates.

        if (
            target_skill_analysis["jobs_with_skills"] < 10
            or not active_jobs
        ):

            confidence = "Low"

        else:

            confidence = "Preliminary"

        report = {

            "analysis_type": (
                "Preliminary recruiter demand analysis"
            ),

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "total_jobs": len(self.jobs),

            "target_candidate_jobs": len(target_jobs),

            "active_evidence_jobs": len(active_jobs),

            "jobs_with_descriptions": (
                jobs_with_descriptions
            ),

            "jobs_with_verified_descriptions": (
                jobs_with_verified_descriptions
            ),

            "analysis_confidence": confidence,

            "location_demand": dict(
                location_counts.most_common()
            ),

            "role_demand": dict(
                role_counts.most_common()
            ),

            "source_distribution": dict(source_counts),

            "verification_summary": dict(
                verification_counts
            ),

            "experience_distribution": (
                self.analyze_experience(self.jobs)
            ),

            "recruiter_names": recruiters,

            "company_analysis": (
                self.analyze_companies(self.jobs)
            ),

            "all_jobs_skill_analysis": (
                all_skill_analysis
            ),

            "target_jobs_skill_analysis": (
                target_skill_analysis
            ),

            "active_jobs_skill_analysis": (
                self.analyze_skill_demand(active_jobs)
            ),

            "target_jobs": [

                {
                    "job_id": job.get("job_id", ""),
                    "job_title": job.get("job_title", ""),
                    "company": job.get("company", ""),
                    "location": job.get("location", ""),
                    "required_skills": job.get(
                        "required_skills", []
                    ),
                    "experience_status": job.get(
                        "experience_status", "Unknown"
                    ),
                    "verification_status": job.get(
                        "verification_status", "Not verified"
                    )
                }

                for job in target_jobs
            ],

            "limitations": [

                "Analysis is based only on collected jobs.",

                "Unverified listings are not confirmed openings.",

                "Skill mentions are not always mandatory requirements.",

                "Unknown experience does not confirm eligibility.",

                "Missing skills data is not evidence of zero demand.",

                "Do not automatically modify candidate skills."
            ]
        }

        return report

    # ======================================
    # SAVE REPORT
    # ======================================

    def save_report(self, report):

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
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(OUTPUT_PATH)

        print("\nRecruiter analysis saved successfully.")

    # ======================================
    # DISPLAY REPORT
    # ======================================

    def display_report(self, report):

        print("\n===== RECRUITER ANALYSIS SUMMARY =====")

        print(
            f"Total jobs: {report['total_jobs']}"
        )

        print(
            "Target candidate jobs: "
            f"{report['target_candidate_jobs']}"
        )

        print(
            "Active evidence jobs: "
            f"{report['active_evidence_jobs']}"
        )

        print(
            "Analysis confidence: "
            f"{report['analysis_confidence']}"
        )

        print("\n===== LOCATION DEMAND =====")

        for location, count in (
            report["location_demand"].items()
        ):

            print(f"{location}: {count}")

        print("\n===== ROLE DEMAND =====")

        for role, count in (
            report["role_demand"].items()
        ):

            print(f"{role}: {count}")

        print("\n===== COMPANY-WISE JOBS =====")

        for company, details in (
            report["company_analysis"].items()
        ):

            print(
                f"{company}: "
                f"{details['job_count']} jobs"
            )

        print("\n===== ALL JOB SKILL MENTIONS =====")

        skill_analysis = report[
            "all_jobs_skill_analysis"
        ]

        print(
            "Jobs with skill data: "
            f"{skill_analysis['jobs_with_skills']}"
        )

        print(
            "Skill data coverage: "
            f"{skill_analysis['skill_data_coverage']}%"
        )

        for item in skill_analysis["skill_demand"]:

            print(
                f"{item['skill'].title()}: "
                f"{item['job_mentions']} jobs"
            )

        print("\n===== TARGET JOB SKILL MENTIONS =====")

        target_analysis = report[
            "target_jobs_skill_analysis"
        ]

        if not target_analysis["skill_demand"]:

            print("Insufficient skill information.")

        for item in target_analysis["skill_demand"]:

            print(
                f"{item['skill'].title()}: "
                f"{item['job_mentions']} jobs"
            )

        print("\n===== EXPERIENCE ANALYSIS =====")

        for status, count in (
            report["experience_distribution"].items()
        ):

            print(f"{status}: {count}")

        print("\n===== RECRUITER INFORMATION =====")

        if not report["recruiter_names"]:

            print("Recruiter names unavailable.")

        else:

            for name, count in (
                report["recruiter_names"].items()
            ):

                print(f"{name}: {count}")

        print("\n===== ANALYSIS LIMITATIONS =====")

        for limitation in report["limitations"]:

            print(f"- {limitation}")

        print("\nOutput: data/recruiter_analysis.json")


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    print(
        "\n===== CAREERPILOT RECRUITER ANALYZER ====="
    )

    analyzer = RecruiterAnalyzer()

    report = analyzer.analyze()

    analyzer.save_report(report)

    analyzer.display_report(report)

    print(
        "\nRecruiter analysis completed successfully."
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nRecruiter analysis failed: "
            f"{type(error).__name__}: {error}"
        )

        raise SystemExit(1)
