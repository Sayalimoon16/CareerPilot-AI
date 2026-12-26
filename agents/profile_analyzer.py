
import json
import re

from pathlib import Path
from collections import Counter
from datetime import datetime, timezone


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_PATH = BASE_DIR / "data" / "resume_profile.json"

RECRUITER_PATH = BASE_DIR / "data" / "recruiter_analysis.json"

OUTPUT_PATH = BASE_DIR / "data" / "profile_analysis.json"


# ==========================================
# SKILL NORMALIZATION
# ==========================================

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
# SKILL CATEGORIES
# ==========================================

SKILL_CATEGORIES = {

    "Programming and Database": [
        "Python",
        "SQL",
        "JSON",
        "MySQL",
        "SQLite"
    ],

    "Machine Learning": [
        "Machine Learning",
        "Regression",
        "Classification",
        "Clustering",
        "XGBoost",
        "Scikit-learn",
        "Feature Engineering",
        "Model Evaluation",
        "Hyperparameter Tuning"
    ],

    "Deep Learning": [
        "Deep Learning",
        "ANN",
        "CNN",
        "RNN",
        "LSTM",
        "GRU",
        "TensorFlow",
        "Keras",
        "PyTorch",
        "Transfer Learning"
    ],

    "NLP and Transformers": [
        "NLP",
        "NLTK",
        "SpaCy",
        "Transformers",
        "BERT",
        "Hugging Face Transformers"
    ],

    "Generative AI and RAG": [
        "Generative AI",
        "LLMs",
        "GPT",
        "LLaMA-3.1",
        "LangChain",
        "Prompt Engineering",
        "RAG",
        "Document Chunking",
        "Embeddings",
        "Sentence Transformers",
        "Semantic Search",
        "Top-K Retrieval",
        "FAISS",
        "RAGAS",
        "AI Chatbots"
    ],

    "Agentic AI and Automation": [
        "AI Agents",
        "Multi-Agent Systems",
        "Workflow Automation",
        "AI Orchestration",
        "LangGraph",
        "Agentic AI"
    ],

    "Computer Vision": [
        "OpenCV",
        "YOLOv8",
        "DNN/SSD",
        "Object Detection",
        "Image Classification",
        "Image Processing",
        "Video Processing"
    ],

    "Backend and Deployment": [
        "FastAPI",
        "Flask",
        "REST APIs",
        "Streamlit",
        "Gradio",
        "Docker",
        "Modular Pipeline Design"
    ],

    "Cloud and Development Tools": [
        "AWS",
        "Azure",
        "GCP",
        "Git",
        "GitHub",
        "Jupyter Notebook",
        "Google Colab",
        "VS Code"
    ],

    "Data Visualization": [
        "Matplotlib",
        "Seaborn",
        "Plotly",
        "Tableau",
        "Power BI"
    ]
}


# ==========================================
# ROLE SKILL MAPPING
# ==========================================

ROLE_REQUIREMENTS = {

    "AI Engineer": [
        "Python",
        "Machine Learning",
        "Deep Learning",
        "FastAPI",
        "Git"
    ],

    "Generative AI Engineer": [
        "Python",
        "LLMs",
        "LangChain",
        "RAG",
        "Prompt Engineering",
        "FAISS",
        "FastAPI"
    ],

    "Agentic AI Engineer": [
        "Python",
        "AI Agents",
        "Multi-Agent Systems",
        "Workflow Automation",
        "AI Orchestration",
        "LLMs",
        "FastAPI"
    ],

    "AI Automation Developer": [
        "Python",
        "Workflow Automation",
        "AI Agents",
        "REST APIs",
        "FastAPI",
        "SQL"
    ],

    "Machine Learning Engineer": [
        "Python",
        "Machine Learning",
        "Feature Engineering",
        "Model Evaluation",
        "Hyperparameter Tuning",
        "SQL"
    ],

    "Computer Vision Engineer": [
        "Python",
        "OpenCV",
        "YOLOv8",
        "CNN",
        "Object Detection",
        "Image Processing"
    ],

    "NLP Engineer": [
        "Python",
        "NLP",
        "Transformers",
        "BERT",
        "NLTK",
        "SpaCy"
    ],

    "Data Scientist": [
        "Python",
        "SQL",
        "Machine Learning",
        "Regression",
        "Classification",
        "Feature Engineering",
        "Model Evaluation"
    ],

    "Python Developer": [
        "Python",
        "SQL",
        "FastAPI",
        "Flask",
        "REST APIs",
        "Git"
    ]
}


# ==========================================
# PROFILE ANALYZER AGENT
# ==========================================

class ProfileAnalyzer:

    def __init__(self):

        profile_data = self.load_json(PROFILE_PATH)

        self.profile = profile_data.get(
            "profile", profile_data
        )

        self.recruiter_data = self.load_json(
            RECRUITER_PATH
        )

        self.technical_skills = self.clean_list(
            self.profile.get("technical_skills", [])
        )

        self.recruiter_keywords = self.clean_list(
            self.profile.get("recruiter_keywords", [])
        )

        self.resume_skills = {
            self.normalize_skill(skill)
            for skill in self.technical_skills
        }

        self.profile_keywords = {
            self.normalize_skill(skill)
            for skill in self.recruiter_keywords
        }

        print(
            f"Candidate: "
            f"{self.profile.get('candidate_name', 'Unknown')}"
        )

        print(
            f"Technical skills loaded: "
            f"{len(self.resume_skills)}"
        )

        print(
            f"Recruiter keywords loaded: "
            f"{len(self.profile_keywords)}"
        )

        print(
            f"Recruiter jobs loaded: "
            f"{self.recruiter_data.get('total_jobs', 0)}"
        )

    # ======================================
    # LOAD JSON FILE
    # ======================================

    def load_json(self, path):

        if not path.exists():

            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

        with open(
            path,
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):

            raise ValueError(
                f"Invalid JSON structure: {path.name}"
            )

        return data

    # ======================================
    # CLEAN LIST
    # ======================================

    def clean_list(self, values):

        if not isinstance(values, list):
            return []

        return list(dict.fromkeys(
            value.strip()
            for value in values
            if isinstance(value, str)
            and value.strip()
        ))

    # ======================================
    # NORMALIZE SKILLS
    # ======================================

    def normalize_skill(self, skill):

        skill = str(skill or "").casefold()

        skill = skill.replace("‑", "-")
        skill = skill.replace("–", "-")
        skill = skill.replace("_", " ")

        skill = re.sub(
            r"\s+", " ", skill
        ).strip()

        return SKILL_ALIASES.get(
            skill, skill
        )

    # ======================================
    # CHECK SKILL EVIDENCE
    # ======================================

    def check_skill(self, skill):

        normalized = self.normalize_skill(skill)

        if normalized in self.resume_skills:

            return "Listed technical skill"

        if normalized in self.profile_keywords:

            return "Profile keyword - confirm proficiency"

        return "Not listed"

    # ======================================
    # ANALYZE PROFILE STRENGTHS
    # ======================================

    def analyze_strengths(self):

        categories = {}

        for category, skills in (
            SKILL_CATEGORIES.items()
        ):

            matched = []

            keyword_only = []

            for skill in skills:

                status = self.check_skill(skill)

                if status == "Listed technical skill":

                    matched.append(skill)

                elif status == (
                    "Profile keyword - confirm proficiency"
                ):

                    keyword_only.append(skill)

            categories[category] = {

                "listed_skills": matched,

                "listed_skill_count": len(matched),

                "keyword_only_skills": keyword_only

            }

        return categories

    # ======================================
    # ANALYZE PROFILE COMPLETENESS
    # ======================================

    def analyze_completeness(self):

        required_fields = [

            "candidate_name",

            "professional_summary",

            "technical_skills",

            "work_experience",

            "education",

            "projects",

            "suitable_job_roles",

            "recruiter_keywords"

        ]

        available = []

        missing = []

        for field in required_fields:

            if self.profile.get(field):

                available.append(field)

            else:

                missing.append(field)

        score = round(
            len(available)
            / len(required_fields)
            * 100,
            2
        )

        return {

            "completeness_score": score,

            "available_fields": available,

            "missing_fields": missing,

            "note": (
                "Measures cached profile field completeness, "
                "not ATS score or Naukri profile completeness."
            )

        }

    # ======================================
    # ROLE COMPATIBILITY
    # ======================================

    def analyze_roles(self):

        results = []

        for role, requirements in (
            ROLE_REQUIREMENTS.items()
        ):

            matched = []

            keyword_only = []

            missing = []

            for skill in requirements:

                status = self.check_skill(skill)

                if status == "Listed technical skill":

                    matched.append(skill)

                elif status == (
                    "Profile keyword - confirm proficiency"
                ):

                    keyword_only.append(skill)

                else:

                    missing.append(skill)

            score = round(
                len(matched)
                / len(requirements)
                * 100,
                2
            )

            results.append({

                "role": role,

                "skill_coverage_score": score,

                "matched_skills": matched,

                "keyword_only_skills": keyword_only,

                "unlisted_skills": missing,

                "total_reference_skills": (
                    len(requirements)
                ),

                "note": (
                    "Reference skill coverage only. "
                    "Does not establish job eligibility."
                )

            })

        results.sort(
            key=lambda item: (
                item["skill_coverage_score"]
            ),
            reverse=True
        )

        return results

    # ======================================
    # EVALUATE COMBINED REQUIREMENTS
    # ======================================

    def evaluate_requirement(self, requirement):

        # Example:
        # Python / R
        # SQL & BigQuery

        alternatives = re.split(
            r"\s*(?:/|\bor\b)\s*",
            requirement,
            flags=re.IGNORECASE
        )

        evaluations = []

        for alternative in alternatives:

            components = re.split(
                r"\s*(?:&|\band\b)\s*",
                alternative,
                flags=re.IGNORECASE
            )

            matched = []

            keyword_only = []

            missing = []

            for component in components:

                component = component.strip()

                if not component:
                    continue

                status = self.check_skill(component)

                if status == "Listed technical skill":

                    matched.append(component)

                elif status == (
                    "Profile keyword - confirm proficiency"
                ):

                    keyword_only.append(component)

                else:

                    missing.append(component)

            total = (
                len(matched)
                + len(keyword_only)
                + len(missing)
            )

            if not total:
                continue

            evaluations.append({

                "matched": matched,

                "keyword_only": keyword_only,

                "missing": missing,

                "coverage": len(matched) / total

            })

        if not evaluations:

            return {

                "requirement": requirement,

                "status": "Unknown",

                "matched_skills": [],

                "keyword_only_skills": [],

                "unlisted_skills": []

            }

        # Select the best supported alternative.
        # Avoid treating every alternative as mandatory.

        best = max(
            evaluations,
            key=lambda item: (
                item["coverage"],
                -len(item["missing"]),
                -len(item["keyword_only"])
            )
        )

        if not best["missing"] and not best["keyword_only"]:

            status = "Matched"

        elif best["matched"]:

            status = "Partially matched"

        elif best["keyword_only"]:

            status = "Needs proficiency confirmation"

        else:

            status = "Not listed"

        return {

            "requirement": requirement,

            "status": status,

            "matched_skills": best["matched"],

            "keyword_only_skills": best["keyword_only"],

            "unlisted_skills": best["missing"]

        }

    # ======================================
    # RECRUITER SKILL GAP ANALYSIS
    # ======================================

    def analyze_skill_gaps(self):

        target_jobs = self.recruiter_data.get(
            "target_jobs", []
        )

        job_results = []

        missing_counts = Counter()

        matched_counts = Counter()

        requirement_statuses = Counter()

        jobs_with_requirements = 0

        for job in target_jobs:

            requirements = self.clean_list(
                job.get("required_skills", [])
            )

            if not requirements:
                continue

            jobs_with_requirements += 1

            evaluations = [

                self.evaluate_requirement(requirement)

                for requirement in requirements

            ]

            job_missing = set()

            job_matched = set()

            for evaluation in evaluations:

                requirement_statuses[
                    evaluation["status"]
                ] += 1

                job_missing.update(

                    self.normalize_skill(skill)

                    for skill in evaluation[
                        "unlisted_skills"
                    ]

                )

                job_matched.update(

                    self.normalize_skill(skill)

                    for skill in evaluation[
                        "matched_skills"
                    ]

                )

            missing_counts.update(job_missing)

            matched_counts.update(job_matched)

            job_results.append({

                "job_id": job.get("job_id", ""),

                "job_title": job.get("job_title", ""),

                "company": job.get("company", ""),

                "verification_status": job.get(
                    "verification_status",
                    "Not verified"
                ),

                "experience_status": job.get(
                    "experience_status",
                    "Unknown"
                ),

                "requirement_analysis": evaluations

            })

        total_target_jobs = len(target_jobs)

        coverage = round(
            jobs_with_requirements
            / total_target_jobs
            * 100,
            2
        ) if total_target_jobs else 0

        return {

            "target_jobs": total_target_jobs,

            "jobs_with_requirements": (
                jobs_with_requirements
            ),

            "skill_data_coverage": coverage,

            "requirement_status_summary": dict(
                requirement_statuses
            ),

            "matched_recruiter_skills": dict(
                matched_counts.most_common()
            ),

            "potential_skill_gaps": dict(
                missing_counts.most_common()
            ),

            "job_requirement_analysis": job_results,

            "confidence": self.recruiter_data.get(
                "analysis_confidence", "Low"
            ),

            "note": (
                "Unlisted skills are potential gaps, "
                "not confirmed lack of ability."
            )

        }

    # ======================================
    # RECRUITER KEYWORD ANALYSIS
    # ======================================

    def analyze_keywords(self):

        target_analysis = self.recruiter_data.get(
            "target_jobs_skill_analysis", {}
        )

        demand = target_analysis.get(
            "skill_demand", []
        )

        matched_keywords = []

        unlisted_mentions = []

        keyword_only = []

        for item in demand:

            skill = item.get("skill", "")

            if not skill:
                continue

            status = self.check_skill(skill)

            record = {

                "skill": skill,

                "job_mentions": item.get(
                    "job_mentions", 0
                ),

                "profile_status": status

            }

            if status == "Listed technical skill":

                matched_keywords.append(record)

            elif status == (
                "Profile keyword - confirm proficiency"
            ):

                keyword_only.append(record)

            else:

                unlisted_mentions.append(record)

        return {

            "matched_keywords": matched_keywords,

            "keyword_only_mentions": keyword_only,

            "unlisted_skill_mentions": unlisted_mentions,

            "note": (
                "Individual mentions may be alternatives. "
                "Use requirement analysis for skill gaps."
            )

        }

    # ======================================
    # ANALYZE PROJECT PORTFOLIO
    # ======================================

    def analyze_projects(self):

        projects = self.clean_list(
            self.profile.get("projects", [])
        )

        return {

            "total_projects": len(projects),

            "project_titles": projects,

            "recommendations": [

                "Add clear problem statements.",

                "Mention technologies actually used.",

                "Describe individual contributions.",

                "Include measured results where available.",

                "Add GitHub and live demo links if available."

            ]

        }

    # ======================================
    # PROFILE RECOMMENDATIONS
    # ======================================

    def generate_recommendations(
        self,
        completeness,
        gaps
    ):

        recommendations = [

            "Keep Python and SQL visible in the profile.",

            "Highlight existing AI, RAG and automation projects.",

            "Prioritize skills supported by work experience.",

            "Confirm proficiency before adding new skills.",

            "Use actual project results instead of invented metrics.",

            "Keep job titles and employment dates accurate."

        ]

        if completeness["missing_fields"]:

            recommendations.append(

                "Complete missing profile fields: "
                + ", ".join(
                    completeness["missing_fields"]
                )

            )

        if gaps["skill_data_coverage"] < 50:

            recommendations.append(

                "Collect more complete job descriptions "
                "before recruiter-driven profile changes."

            )

        if gaps["potential_skill_gaps"]:

            recommendations.append(

                "Review potential skill gaps: "
                + ", ".join(
                    gaps["potential_skill_gaps"].keys()
                )

            )

        if self.recruiter_data.get(
            "active_evidence_jobs", 0
        ) == 0:

            recommendations.append(

                "Verify active job openings before "
                "making demand-based profile decisions."

            )

        return recommendations

    # ======================================
    # COMPLETE PROFILE ANALYSIS
    # ======================================

    def analyze(self):

        strengths = self.analyze_strengths()

        completeness = self.analyze_completeness()

        roles = self.analyze_roles()

        gaps = self.analyze_skill_gaps()

        keywords = self.analyze_keywords()

        projects = self.analyze_projects()

        recommendations = (
            self.generate_recommendations(
                completeness,
                gaps
            )
        )

        return {

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "candidate_name": self.profile.get(
                "candidate_name", ""
            ),

            "professional_summary": self.profile.get(
                "professional_summary", ""
            ),

            "technical_skills": self.technical_skills,

            "technical_skill_count": len(
                self.resume_skills
            ),

            "work_experience": self.profile.get(
                "work_experience", []
            ),

            "education": self.profile.get(
                "education", []
            ),

            "profile_completeness": completeness,

            "profile_strengths": strengths,

            "role_compatibility": roles,

            "skill_gap_analysis": gaps,

            "keyword_analysis": keywords,

            "project_analysis": projects,

            "profile_recommendations": recommendations,

            "analysis_confidence": (
                self.recruiter_data.get(
                    "analysis_confidence", "Low"
                )
            ),

            "automatic_profile_update_allowed": False,

            "limitations": [

                "Resume claims are not independently verified.",

                "Role mappings are predefined project heuristics.",

                "Role scores are not hiring probabilities.",

                "Missing skills may reflect incomplete resume data.",

                "Recruiter data may contain unverified listings.",

                "Profile changes require user approval."

            ]

        }

    # ======================================
    # SAVE PROFILE ANALYSIS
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

        print(
            "\nProfile analysis saved successfully."
        )

    # ======================================
    # DISPLAY PROFILE REPORT
    # ======================================

    def display_report(self, report):

        print("\n===== PROFILE ANALYSIS SUMMARY =====")

        print(
            f"Candidate: {report['candidate_name']}"
        )

        print(
            f"Technical skills: "
            f"{report['technical_skill_count']}"
        )

        print(
            f"Profile field completeness: "
            f"{report['profile_completeness']['completeness_score']}%"
        )

        print(
            f"Analysis confidence: "
            f"{report['analysis_confidence']}"
        )

        print("\n===== PROFILE STRENGTHS =====")

        for category, details in (
            report["profile_strengths"].items()
        ):

            print(f"\n{category}:")

            print(
                ", ".join(details["listed_skills"])
                or "No listed skills"
            )

            if details["keyword_only_skills"]:

                print(
                    "Confirm proficiency: "
                    + ", ".join(
                        details["keyword_only_skills"]
                    )
                )

        print("\n===== ROLE COMPATIBILITY =====")

        for role in report["role_compatibility"]:

            print(
                f"\n{role['role']}: "
                f"{role['skill_coverage_score']}%"
            )

            print(
                "Matched: "
                + ", ".join(role["matched_skills"])
            )

            print(
                "Unlisted: "
                + (
                    ", ".join(role["unlisted_skills"])
                    or "None"
                )
            )

            if role["keyword_only_skills"]:

                print(
                    "Confirm proficiency: "
                    + ", ".join(
                        role["keyword_only_skills"]
                    )
                )

        print("\n===== RECRUITER SKILL GAP ANALYSIS =====")

        gaps = report["skill_gap_analysis"]

        print(
            f"Target jobs: {gaps['target_jobs']}"
        )

        print(
            f"Jobs with requirements: "
            f"{gaps['jobs_with_requirements']}"
        )

        print(
            f"Skill data coverage: "
            f"{gaps['skill_data_coverage']}%"
        )

        for job in gaps["job_requirement_analysis"]:

            print(
                f"\nCompany: {job['company']}"
            )

            print(
                f"Role: {job['job_title']}"
            )

            print(
                f"Verification: "
                f"{job['verification_status']}"
            )

            for requirement in job[
                "requirement_analysis"
            ]:

                print(

                    f"{requirement['requirement']}: "

                    f"{requirement['status']}"

                )

        print("\n===== MATCHED RECRUITER SKILLS =====")

        for skill, count in (
            gaps["matched_recruiter_skills"].items()
        ):

            print(f"{skill}: {count} jobs")

        print("\n===== POTENTIAL SKILL GAPS =====")

        if not gaps["potential_skill_gaps"]:

            print(
                "No gaps identified from available requirements."
            )

        else:

            for skill, count in (
                gaps["potential_skill_gaps"].items()
            ):

                print(f"{skill}: {count} jobs")

        print("\n===== PROJECT PORTFOLIO =====")

        for project in report[
            "project_analysis"
        ]["project_titles"]:

            print(f"- {project}")

        print("\n===== PROFILE RECOMMENDATIONS =====")

        for recommendation in report[
            "profile_recommendations"
        ]:

            print(f"- {recommendation}")

        print("\nAutomatic profile update: Disabled")

        print("\nOutput: data/profile_analysis.json")


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    print(
        "\n===== CAREERPILOT PROFILE ANALYZER ====="
    )

    analyzer = ProfileAnalyzer()

    report = analyzer.analyze()

    analyzer.save_report(report)

    analyzer.display_report(report)

    print(
        "\nProfile analysis completed successfully."
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nProfile analysis failed: "
            f"{type(error).__name__}: {error}"
        )

        raise SystemExit(1)
