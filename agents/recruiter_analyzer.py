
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
# VERIFIED RECRUITER ANALYZER V3
# ==========================================

from datetime import timedelta


class RecruiterAnalyzerV3(RecruiterAnalyzer):

    MIN_VERIFIED_SKILL_JOBS = 10
    MIN_VERIFIED_COMPANIES = 3
    MIN_SKILL_COMPANIES = 2
    MIN_SKILL_COVERAGE = 50
    MAX_VERIFICATION_AGE_HOURS = 48

    EXTRA_ALIASES = {
        "genrative ai": "generative ai",
        "gen ai": "generative ai",
        "agentic ai": "agentic ai",
        "rag pipeline": "retrieval augmented generation",
        "rag pipelines": "retrieval augmented generation",
        "retrieval-augmented generation":
            "retrieval augmented generation",
        "llm": "large language models",
        "llms": "large language models",
        "large language model": "large language models",
        "nlp": "natural language processing",
        "rest apis": "rest api",
        "multi agent systems": "multi-agent systems",
        "sklearn": "scikit-learn",
        "scikit learn": "scikit-learn",
        "cnns": "cnn"
    }

    # ======================================
    # NORMALIZE SKILLS
    # ======================================

    def normalize_skill(self, skill):

        normalized = super().normalize_skill(skill)

        return self.EXTRA_ALIASES.get(
            normalized,
            normalized
        )

    # ======================================
    # DATE VALIDATION
    # ======================================

    def parse_date(self, value):

        if not value:
            return None

        try:

            date = datetime.fromisoformat(
                str(value).replace("Z", "+00:00")
            )

            if date.tzinfo is None:
                date = date.replace(
                    tzinfo=timezone.utc
                )

            return date.astimezone(timezone.utc)

        except (TypeError, ValueError):
            return None

    # ======================================
    # CHECK VERIFIED JOB EVIDENCE
    # ======================================

    def is_verified_target_job(self, job):

        if job.get("verification_status") != (
            "Active evidence"
        ):
            return False

        if job.get("role_relevant") is not True:
            return False

        if job.get("senior_role") is not False:
            return False

        if job.get("location_status") != "Preferred":
            return False

        if job.get("experience_status") != (
            "Within target range"
        ):
            return False

        if job.get("experience_source") != "Job posting":
            return False

        if not job.get("experience_evidence"):
            return False

        if job.get("rejection_reasons"):
            return False

        if job.get("rematching_completed") is not True:
            return False

        if not job.get("verified_job_description"):
            return False

        checked_at = self.parse_date(
            job.get("verification_checked_at")
        )

        if checked_at is None:
            return False

        now = datetime.now(timezone.utc)

        verification_age = now - checked_at

        if not (
            timedelta(0)
            <= verification_age
            <= timedelta(
                hours=self.MAX_VERIFICATION_AGE_HOURS
            )
        ):
            return False

        valid_through = job.get("job_valid_through")

        if valid_through:

            expiry = self.parse_date(valid_through)

            if expiry is None or expiry < now:
                return False

        return True

    # ======================================
    # REMOVE DUPLICATES
    # ======================================

    def get_target_jobs(self):

        selected = []
        seen_ids = set()
        seen_listings = set()

        for job in self.jobs:

            if not self.is_verified_target_job(job):
                continue

            job_id = job.get("job_id")

            company = self.normalize_text(
                job.get("company")
            )

            title = self.normalize_text(
                job.get("job_title")
            )

            location = self.normalize_location(
                job.get("location")
            )

            if not job_id or not company or not title:
                continue

            if company == "unknown":
                continue

            fingerprint = (
                company,
                title,
                location
            )

            if (
                job_id in seen_ids
                or fingerprint in seen_listings
            ):
                continue

            seen_ids.add(job_id)
            seen_listings.add(fingerprint)

            clean_job = dict(job)

            # Accept explicit skill requirements only
            # when provided by the verified job page.

            if job.get("required_skills_source") != (
                "Structured job posting"
            ):

                clean_job["required_skills"] = []

            elif not isinstance(
                job.get("required_skills"), list
            ):

                clean_job["required_skills"] = []

            selected.append(clean_job)

        return selected

    # ======================================
    # LOAD CANDIDATE SKILLS
    # ======================================

    def load_candidate_skills(self):

        resume_path = (
            BASE_DIR / "data" / "resume_profile.json"
        )

        current_path = (
            BASE_DIR / "data" /
            "current_naukri_profile.json"
        )

        try:

            resume_data = json.loads(
                resume_path.read_text(
                    encoding="utf-8-sig"
                )
            )

            current_data = json.loads(
                current_path.read_text(
                    encoding="utf-8-sig"
                )
            )

            resume = resume_data.get(
                "profile",
                resume_data
            )

            resume_skills = resume.get(
                "technical_skills", []
            )

            current_skills = current_data.get(
                "key_skills", []
            )

            if not (
                isinstance(resume_skills, list)
                and isinstance(current_skills, list)
                and resume_skills
            ):
                raise ValueError(
                    "Invalid candidate profile"
                )

            resume_map = {
                self.normalize_skill(skill): skill
                for skill in resume_skills
                if isinstance(skill, str)
                and skill.strip()
            }

            current_set = {
                self.normalize_skill(skill)
                for skill in current_skills
                if isinstance(skill, str)
                and skill.strip()
            }

            return resume_map, current_set, True

        except (
            OSError,
            ValueError,
            TypeError,
            AttributeError
        ):

            print(
                "Candidate skill comparison unavailable"
            )

            return {}, set(), False

    # ======================================
    # BUILD VERIFIED SKILL EVIDENCE
    # ======================================

    def build_skill_evidence(self, jobs):

        evidence = {}

        for job in jobs:

            company = str(
                job["company"]
            ).strip()

            requirements = job.get(
                "required_skills", []
            )

            unique_skills = set()

            for requirement in requirements:

                if not isinstance(requirement, str):
                    continue

                # Preserve combined technologies such
                # as CI/CD unless explicitly separated.

                parts = re.split(
                    r"\s+or\s+|\s+and\s+|\s+/\s+|\s+&\s+",
                    requirement,
                    flags=re.IGNORECASE
                )

                for part in parts:

                    skill = self.normalize_skill(part)

                    if skill:
                        unique_skills.add(skill)

            for skill in unique_skills:

                if skill not in evidence:

                    evidence[skill] = {
                        "skill": skill,
                        "job_mentions": 0,
                        "companies": {},
                        "job_evidence": []
                    }

                record = evidence[skill]

                record["job_mentions"] += 1

                record["companies"][
                    self.normalize_text(company)
                ] = company

                record["job_evidence"].append({
                    "job_id": job["job_id"],
                    "company": company,
                    "job_title": job.get("job_title"),
                    "apply_link": job.get("apply_link"),
                    "raw_requirements": requirements
                })

        results = []

        for record in evidence.values():

            record["companies"] = list(
                record["companies"].values()
            )

            record["company_count"] = len(
                record["companies"]
            )

            results.append(record)

        return sorted(
            results,
            key=lambda item: (
                -item["company_count"],
                -item["job_mentions"],
                item["skill"]
            )
        )

    # ======================================
    # DESCRIPTION MENTIONS
    # ======================================

    def analyze_description_mentions(self, jobs):

        counts = Counter()

        for job in jobs:

            skills = job.get(
                "description_mentioned_skills", []
            )

            if not isinstance(skills, list):
                continue

            unique_skills = {
                self.normalize_skill(skill)
                for skill in skills
                if isinstance(skill, str)
                and skill.strip()
            }

            counts.update(unique_skills)

        return dict(counts.most_common())

    # ======================================
    # PROFILE SKILL RECOMMENDATIONS
    # ======================================

    def compare_candidate_skills(
        self,
        evidence,
        sufficient_data
    ):

        resume_map, current_set, available = (
            self.load_candidate_skills()
        )

        result = {
            "profile_inputs_available": available,
            "already_present": [],
            "recommended_additions": [],
            "preliminary_review": [],
            "potential_learning_gaps": [],
            "automatic_update_allowed": False,
            "approval_required": True
        }

        if not available:
            return result

        for item in evidence:

            skill = item["skill"]

            record = {
                "skill": resume_map.get(skill, skill),
                "job_mentions": item["job_mentions"],
                "company_count": item["company_count"],
                "companies": item["companies"],
                "candidate_proficiency_verified": False
            }

            if skill in current_set:

                result["already_present"].append(record)

            elif skill in resume_map:

                if (
                    sufficient_data
                    and item["company_count"]
                    >= self.MIN_SKILL_COMPANIES
                ):

                    result["recommended_additions"].append(
                        record
                    )

                else:

                    result["preliminary_review"].append(
                        record
                    )

            else:

                result["potential_learning_gaps"].append(
                    record
                )

        return result

    # ======================================
    # COMPLETE VERIFIED ANALYSIS
    # ======================================

    def analyze(self):

        preliminary_jobs = (
            RecruiterAnalyzer.get_target_jobs(self)
        )

        report = super().analyze()

        verified_jobs = self.get_target_jobs()

        evidence = self.build_skill_evidence(
            verified_jobs
        )

        jobs_with_skills = sum(
            bool(job.get("required_skills"))
            for job in verified_jobs
        )

        companies_with_skills = {
            self.normalize_text(job["company"])
            for job in verified_jobs
            if job.get("required_skills")
        }

        coverage = (
            round(
                jobs_with_skills /
                len(verified_jobs) * 100,
                2
            )
            if verified_jobs else 0
        )

        sufficient_data = (
            jobs_with_skills >=
            self.MIN_VERIFIED_SKILL_JOBS

            and len(companies_with_skills) >=
            self.MIN_VERIFIED_COMPANIES

            and coverage >= self.MIN_SKILL_COVERAGE
        )

        confidence = (
            "Preliminary"
            if sufficient_data
            else "Low"
        )

        report["analysis_type"] = (
            "Verified job-based skill demand analysis"
        )

        report["analysis_confidence"] = confidence

        report[
            "preliminary_target_candidate_jobs"
        ] = len(preliminary_jobs)

        report["verified_target_jobs"] = len(
            verified_jobs
        )

        report["sufficient_verified_skill_data"] = (
            sufficient_data
        )

        report["verified_skill_demand"] = {
            "verified_jobs": len(verified_jobs),

            "jobs_with_verified_requirements":
                jobs_with_skills,

            "companies_with_verified_requirements":
                len(companies_with_skills),

            "skill_data_coverage": coverage,

            "confidence": confidence,

            "skills": evidence
        }

        report["verified_description_mentions"] = (
            self.analyze_description_mentions(
                verified_jobs
            )
        )

        report["candidate_skill_recommendations"] = (
            self.compare_candidate_skills(
                evidence,
                sufficient_data
            )
        )

        report["limitations"].extend([
            "All-jobs statistics include preliminary data.",
            "Verified recommendations use only eligible verified listings.",
            "Job listings are a proxy for recruiter demand.",
            "Actual private recruiter searches are unavailable.",
            "Description mentions are not mandatory skills.",
            "Alternatives may not be individually mandatory requirements.",
            "Resume-listed skills require candidate confirmation.",
            "Verified job evidence does not guarantee hiring eligibility.",
            "No automatic Naukri changes are authorized."
        ])

        return report

    # ======================================
    # DISPLAY V3 REPORT
    # ======================================

    def display_report(self, report):

        super().display_report(report)

        demand = report["verified_skill_demand"]

        recommendations = report[
            "candidate_skill_recommendations"
        ]

        print(
            "\n===== VERIFIED RECRUITER DEMAND ====="
        )

        print(
            "Verified target jobs:",
            demand["verified_jobs"]
        )

        print(
            "Jobs with verified skill requirements:",
            demand["jobs_with_verified_requirements"]
        )

        print(
            "Companies with verified requirements:",
            demand["companies_with_verified_requirements"]
        )

        print(
            "Skill coverage:",
            str(demand["skill_data_coverage"]) + "%"
        )

        print(
            "Confidence:",
            demand["confidence"]
        )

        print(
            "Sufficient verified data:",
            report["sufficient_verified_skill_data"]
        )

        print("\n===== VERIFIED SKILL DEMAND =====")

        for item in demand["skills"]:

            print(
                f"{item['skill']} | "
                f"Jobs: {item['job_mentions']} | "
                f"Companies: {item['company_count']}"
            )

        if not demand["skills"]:

            print(
                "Insufficient verified skill requirements."
            )

        print("\n===== DESCRIPTION MENTIONS =====")

        for skill, count in report[
            "verified_description_mentions"
        ].items():

            print(f"{skill}: {count} jobs")

        print("\n===== PROFILE SKILL RECOMMENDATIONS =====")

        sections = {
            "already_present":
                "Existing skills to preserve",

            "recommended_additions":
                "Skills recommended for user approval",

            "preliminary_review":
                "Skills requiring more demand evidence",

            "potential_learning_gaps":
                "Potential learning gaps"
        }

        for key, label in sections.items():

            print(f"\n{label}:")

            items = recommendations[key]

            if not items:
                print("None")

            for item in items:

                print(
                    f"- {item['skill']} | "
                    f"Jobs: {item['job_mentions']} | "
                    f"Companies: {item['company_count']}"
                )

        print("\n===== SAFETY STATUS =====")

        print("Fake skill addition: Disabled")

        print("Automatic profile update: Disabled")

        print("User approval required: True")

        print(
            "\nOutput: data/recruiter_analysis.json"
        )


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    print(
        "\n===== CAREERPILOT RECRUITER ANALYZER ====="
    )

    analyzer = RecruiterAnalyzerV3()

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
