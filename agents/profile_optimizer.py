
import json
import re
import hashlib

from pathlib import Path
from datetime import datetime, timezone


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_PATH = BASE_DIR / "data" / "resume_profile.json"

ANALYSIS_PATH = BASE_DIR / "data" / "profile_analysis.json"

RECRUITER_PATH = BASE_DIR / "data" / "recruiter_analysis.json"

OUTPUT_PATH = BASE_DIR / "data" / "optimized_profile.json"

DRY_RUN = True

MAX_HEADLINE_LENGTH = 250

MAX_SUMMARY_LENGTH = 1000

MAX_KEY_SKILLS = 30


# ==========================================
# PREFERRED JOB ROLES
# ==========================================

TARGET_ROLES = [

    "AI Engineer",

    "Generative AI Engineer",

    "Agentic AI Engineer",

    "AI Automation Developer",

    "Machine Learning Engineer",

    "Computer Vision Engineer",

    "NLP Engineer",

    "Python Developer",

    "Data Scientist"

]


# ==========================================
# PRIORITY SKILLS
# ==========================================

PRIORITY_SKILLS = [

    "Python",

    "SQL",

    "Machine Learning",

    "Deep Learning",

    "Generative AI",

    "Agentic AI",

    "LLMs",

    "RAG",

    "LangChain",

    "AI Agents",

    "Multi-Agent Systems",

    "Workflow Automation",

    "AI Orchestration",

    "Prompt Engineering",

    "FastAPI",

    "REST APIs",

    "FAISS",

    "Sentence Transformers",

    "NLP",

    "Transformers",

    "Computer Vision",

    "OpenCV",

    "YOLOv8",

    "TensorFlow",

    "PyTorch",

    "Docker",

    "Git",

    "GitHub",

    "Streamlit",

    "Flask",

    "SQLite",

    "RAGAS"

]


# ==========================================
# SKILL ALIASES
# ==========================================

SKILL_ALIASES = {

    "ml": "machine learning",

    "dl": "deep learning",

    "genai": "generative ai",

    "gen ai": "generative ai",

    "llm": "large language models",

    "llms": "large language models",

    "rag": "retrieval augmented generation",

    "rag pipelines": "retrieval augmented generation",

    "nlp": "natural language processing",

    "cv": "computer vision",

    "rest apis": "rest api",

    "sklearn": "scikit-learn",

    "scikit learn": "scikit-learn"

}


# ==========================================
# PROFILE OPTIMIZER AGENT
# ==========================================

class ProfileOptimizer:

    def __init__(self):

        profile_data = self.load_json(PROFILE_PATH)

        self.profile = profile_data.get(
            "profile", profile_data
        )

        self.analysis = self.load_json(
            ANALYSIS_PATH
        )

        self.recruiter = self.load_json(
            RECRUITER_PATH
        )

        self.technical_skills = self.clean_list(
            self.profile.get("technical_skills", [])
        )

        self.skill_lookup = {

            self.normalize_skill(skill): skill

            for skill in self.technical_skills

        }

        self.confidence = self.recruiter.get(
            "analysis_confidence", "Low"
        )

        self.previous_output = {}

        if OUTPUT_PATH.exists():

            self.previous_output = self.load_json(
                OUTPUT_PATH
            )

        print(
            f"Candidate: "
            f"{self.profile.get('candidate_name', 'Unknown')}"
        )

        print(
            f"Existing technical skills: "
            f"{len(self.technical_skills)}"
        )

        print(
            f"Recruiter analysis confidence: "
            f"{self.confidence}"
        )

        print(f"Dry run: {DRY_RUN}")

    # ======================================
    # LOAD JSON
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
                f"Invalid JSON format: {path.name}"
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

        skill = re.sub(
            r"[\u2010-\u2015]",
            "-",
            skill
        )

        skill = re.sub(
            r"\s+", " ", skill
        ).strip()

        return SKILL_ALIASES.get(
            skill, skill
        )

    # ======================================
    # CHECK EXISTING SKILL
    # ======================================

    def has_skill(self, skill):

        return (
            self.normalize_skill(skill)
            in self.skill_lookup
        )

    # ======================================
    # RECRUITER DATA QUALITY
    # ======================================

    def check_recruiter_quality(self):

        target = self.recruiter.get(
            "target_jobs_skill_analysis", {}
        )

        active = self.recruiter.get(
            "active_jobs_skill_analysis", {}
        )

        jobs_with_skills = target.get(
            "jobs_with_skills", 0
        )

        coverage = target.get(
            "skill_data_coverage", 0
        )

        active_jobs = self.recruiter.get(
            "active_evidence_jobs", 0
        )

        active_with_skills = active.get(
            "jobs_with_skills", 0
        )

        sufficient_data = (

            jobs_with_skills >= 10

            and coverage >= 50

            and active_jobs >= 5

            and active_with_skills >= 5

            and self.confidence != "Low"

        )

        return {

            "target_jobs_with_skills": jobs_with_skills,

            "skill_data_coverage": coverage,

            "active_evidence_jobs": active_jobs,

            "active_jobs_with_skills": active_with_skills,

            "confidence": self.confidence,

            "sufficient_data": sufficient_data

        }

    # ======================================
    # OPTIMIZE KEY SKILLS
    # ======================================

    def optimize_skills(self, quality):

        selected = []

        seen = set()

        def add_skill(skill):

            normalized = self.normalize_skill(skill)

            if normalized not in self.skill_lookup:
                return

            if normalized in seen:
                return

            seen.add(normalized)

            selected.append(
                self.skill_lookup[normalized]
            )

        # Use recruiter demand only when
        # sufficient evidence is available.

        if quality["sufficient_data"]:

            active_analysis = self.recruiter.get(
                "active_jobs_skill_analysis", {}
            )

            demand = active_analysis.get(
                "skill_demand", []
            )

            demand = sorted(

                demand,

                key=lambda item: item.get(
                    "job_mentions", 0
                ),

                reverse=True

            )

            for item in demand:

                add_skill(
                    item.get("skill", "")
                )

        # Prioritize existing target-role skills.

        for skill in PRIORITY_SKILLS:

            add_skill(skill)

        # Preserve remaining existing skills.

        for skill in self.technical_skills:

            add_skill(skill)

        return {

            "recommended_key_skills": (
                selected[:MAX_KEY_SKILLS]
            ),

            "all_existing_skills": selected,

            "additional_existing_skills": (
                selected[MAX_KEY_SKILLS:]
            ),

            "new_unverified_skills_added": []

        }

    # ======================================
    # OPTIMIZE PREFERRED ROLES
    # ======================================

    def optimize_roles(self):

        role_analysis = self.analysis.get(
            "role_compatibility", []
        )

        role_lookup = {

            item.get("role"): item

            for item in role_analysis

        }

        selected_roles = []

        for role in TARGET_ROLES:

            details = role_lookup.get(role)

            if not details:
                continue

            selected_roles.append({

                "role": role,

                "reference_skill_coverage": (
                    details.get(
                        "skill_coverage_score", 0
                    )
                ),

                "skills_to_confirm": (
                    details.get(
                        "keyword_only_skills", []
                    )
                ),

                "unlisted_skills": (
                    details.get(
                        "unlisted_skills", []
                    )
                )

            })

        return selected_roles

    # ======================================
    # GENERATE OPTIMIZED HEADLINE
    # ======================================

    def optimize_headline(self):

        headline_parts = [

            "AI Engineer | AI Automation"

        ]

        headline_skills = [

            "Python",

            "LLMs",

            "RAG",

            "LangChain",

            "AI Agents",

            "FastAPI",

            "Computer Vision",

            "SQL"

        ]

        for skill in headline_skills:

            if self.has_skill(skill):

                headline_parts.append(skill)

        selected = []

        for part in headline_parts:

            candidate = " | ".join(
                selected + [part]
            )

            if len(candidate) <= MAX_HEADLINE_LENGTH:

                selected.append(part)

        return " | ".join(selected)

    # ======================================
    # GENERATE PROFILE SUMMARY
    # ======================================

    def optimize_summary(self):

        original_summary = str(

            self.profile.get(
                "professional_summary", ""
            )

        ).strip()

        summary_parts = []

        if original_summary:

            summary_parts.append(
                original_summary
            )

        focus_skills = [

            "Python",

            "LLMs",

            "RAG",

            "LangChain",

            "FAISS",

            "AI Agents",

            "Multi-Agent Systems",

            "Workflow Automation",

            "FastAPI",

            "SQL"

        ]

        existing_focus = [

            skill

            for skill in focus_skills

            if self.has_skill(skill)

        ]

        if existing_focus:

            summary_parts.append(

                "Additional technical focus includes "

                + ", ".join(existing_focus)

                + "."

            )

        projects = self.clean_list(
            self.profile.get("projects", [])
        )

        if projects:

            summary_parts.append(

                "Selected projects: "

                + "; ".join(projects[:2])

                + "."

            )

        summary_parts.append(

            "Seeking opportunities in AI Engineering, "

            "Generative AI, Agentic AI, Machine Learning "

            "and AI Automation."

        )

        selected = []

        for part in summary_parts:

            candidate = " ".join(
                selected + [part]
            )

            if len(candidate) <= MAX_SUMMARY_LENGTH:

                selected.append(part)

        if not selected:

            raise ValueError(
                "Unable to generate summary "
                "within configured length."
            )

        return " ".join(selected)

    # ======================================
    # SKILLS REQUIRING CONFIRMATION
    # ======================================

    def get_skills_to_confirm(self):

        skills = set()

        strengths = self.analysis.get(
            "profile_strengths", {}
        )

        for details in strengths.values():

            skills.update(

                details.get(
                    "keyword_only_skills", []
                )

            )

        return sorted(skills)

    # ======================================
    # POTENTIAL SKILL GAPS
    # ======================================

    def get_skill_gaps(self):

        gaps = self.analysis.get(
            "skill_gap_analysis", {}
        )

        return {

            "potential_skill_gaps": gaps.get(
                "potential_skill_gaps", {}
            ),

            "confidence": gaps.get(
                "confidence", "Low"
            ),

            "automatically_added": False,

            "note": (
                "Potential gaps require confirmation. "
                "Do not add skills without actual knowledge."
            )

        }

    # ======================================
    # VALIDATE OPTIMIZED PROFILE
    # ======================================

    def validate_profile(self, optimized):

        errors = []

        headline = optimized.get(
            "headline", ""
        )

        summary = optimized.get(
            "professional_summary", ""
        )

        skills = optimized.get(
            "key_skills", []
        )

        if not headline:

            errors.append(
                "Headline is empty."
            )

        if len(headline) > MAX_HEADLINE_LENGTH:

            errors.append(
                "Headline exceeds configured limit."
            )

        if not summary:

            errors.append(
                "Professional summary is empty."
            )

        if len(summary) > MAX_SUMMARY_LENGTH:

            errors.append(
                "Summary exceeds configured limit."
            )

        if len(skills) > MAX_KEY_SKILLS:

            errors.append(
                "Too many recommended key skills."
            )

        for skill in skills:

            if not self.has_skill(skill):

                errors.append(
                    f"Unsupported skill: {skill}"
                )

        normalized = [

            self.normalize_skill(skill)

            for skill in skills

        ]

        if len(normalized) != len(set(normalized)):

            errors.append(
                "Duplicate skills detected."
            )

        return {

            "passed": not errors,

            "errors": errors,

            "headline_length": len(headline),

            "summary_length": len(summary),

            "recommended_skill_count": len(skills),

            "note": (
                "Local validation only. "
                "Platform limits and factual claims "
                "require user review."
            )

        }

    # ======================================
    # GENERATE PROFILE HASH
    # ======================================

    def generate_hash(self, profile):

        content = json.dumps(

            profile,

            sort_keys=True,

            ensure_ascii=False

        )

        return hashlib.sha256(

            content.encode("utf-8")

        ).hexdigest()

    # ======================================
    # CHANGE DETECTION
    # ======================================

    def detect_changes(self, optimized):

        previous = self.previous_output.get(
            "optimized_profile", {}
        )

        current_hash = self.generate_hash(
            optimized
        )

        previous_hash = self.previous_output.get(
            "profile_hash", ""
        )

        changed_fields = []

        for key, value in optimized.items():

            if previous.get(key) != value:

                changed_fields.append(key)

        if not previous:

            status = "First optimization"

        elif previous_hash == current_hash:

            status = "No changes detected"

        else:

            status = "New optimization available"

        return {

            "status": status,

            "profile_changed": (
                previous_hash != current_hash
            ),

            "changed_fields": changed_fields,

            "previous_profile_hash": previous_hash,

            "current_profile_hash": current_hash,

            "comparison_source": (
                "Previous local optimization report"
            )

        }

    # ======================================
    # COMPLETE PROFILE OPTIMIZATION
    # ======================================

    def optimize(self):

        quality = self.check_recruiter_quality()

        skills = self.optimize_skills(quality)

        roles = self.optimize_roles()

        headline = self.optimize_headline()

        summary = self.optimize_summary()

        optimized = {

            "headline": headline,

            "professional_summary": summary,

            "key_skills": skills[
                "recommended_key_skills"
            ],

            "preferred_job_roles": [

                item["role"]

                for item in roles

            ],

            "projects": self.clean_list(

                self.profile.get("projects", [])

            )

        }

        validation = self.validate_profile(
            optimized
        )

        changes = self.detect_changes(
            optimized
        )

        if not validation["passed"]:

            optimization_status = (
                "Validation failed"
            )

        elif not quality["sufficient_data"]:

            optimization_status = (
                "Resume-based suggestions only"
            )

        elif not changes["profile_changed"]:

            optimization_status = (
                "No new optimization required"
            )

        else:

            optimization_status = (
                "Ready for manual review"
            )

        report = {

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "candidate_name": self.profile.get(
                "candidate_name", ""
            ),

            "dry_run": DRY_RUN,

            "optimization_status": optimization_status,

            "recruiter_data_quality": quality,

            "optimized_profile": optimized,

            "skill_optimization": skills,

            "role_analysis": roles,

            "skills_requiring_confirmation": (
                self.get_skills_to_confirm()
            ),

            "skill_gap_analysis": (
                self.get_skill_gaps()
            ),

            "validation": validation,

            "change_detection": changes,

            "profile_hash": changes[
                "current_profile_hash"
            ],

            "approval": {

                "required": True,

                "approved": False,

                "approved_profile_hash": None,

                "status": "Pending user approval"

            },

            "automatic_profile_update_allowed": False,

            "profile_updated": False,

            "limitations": [

                "No live Naukri profile was accessed.",

                "Recruiter demand is not fully verified.",

                "Existing resume claims require user review.",

                "Local length limits are configurable.",

                "No unsupported skills were added.",

                "Change detection compares local suggestions.",

                "Actual profile updates require approval."

            ]

        }

        return report

    # ======================================
    # SAVE OPTIMIZED PROFILE
    # ======================================

    def save_report(self, report):

        OUTPUT_PATH.parent.mkdir(

            parents=True,

            exist_ok=True

        )

        temp_path = OUTPUT_PATH.with_suffix(
            ".tmp"
        )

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
            "\nOptimized profile saved successfully."
        )

    # ======================================
    # DISPLAY RESULTS
    # ======================================

    def display_report(self, report):

        profile = report["optimized_profile"]

        quality = report["recruiter_data_quality"]

        validation = report["validation"]

        changes = report["change_detection"]

        print("\n===== OPTIMIZATION SUMMARY =====")

        print(
            f"Candidate: {report['candidate_name']}"
        )

        print(
            f"Status: {report['optimization_status']}"
        )

        print(
            f"Recruiter confidence: "
            f"{quality['confidence']}"
        )

        print(
            f"Sufficient recruiter data: "
            f"{quality['sufficient_data']}"
        )

        print("\n===== OPTIMIZED HEADLINE =====")

        print(profile["headline"])

        print(
            f"\nHeadline length: "
            f"{validation['headline_length']}"
        )

        print("\n===== OPTIMIZED SUMMARY =====")

        print(profile["professional_summary"])

        print(
            f"\nSummary length: "
            f"{validation['summary_length']}"
        )

        print("\n===== RECOMMENDED KEY SKILLS =====")

        for index, skill in enumerate(

            profile["key_skills"],

            start=1

        ):

            print(f"{index}. {skill}")

        print("\n===== PREFERRED JOB ROLES =====")

        for role in profile[
            "preferred_job_roles"
        ]:

            print(f"- {role}")

        print("\n===== SKILLS TO CONFIRM =====")

        for skill in report[
            "skills_requiring_confirmation"
        ]:

            print(f"- {skill}")

        print("\n===== POTENTIAL SKILL GAPS =====")

        gaps = report[
            "skill_gap_analysis"
        ]["potential_skill_gaps"]

        if not gaps:

            print("No potential gaps identified.")

        else:

            for skill, count in gaps.items():

                print(f"{skill}: {count} jobs")

        print("\n===== CHANGE DETECTION =====")

        print(
            f"Status: {changes['status']}"
        )

        print(
            f"Profile changed: "
            f"{changes['profile_changed']}"
        )

        for field in changes["changed_fields"]:

            print(f"- {field}")

        print("\n===== VALIDATION =====")

        print(
            f"Validation passed: "
            f"{validation['passed']}"
        )

        for error in validation["errors"]:

            print(f"- {error}")

        print("\n===== APPROVAL STATUS =====")

        print(
            f"Approval required: "
            f"{report['approval']['required']}"
        )

        print(
            f"Approved: "
            f"{report['approval']['approved']}"
        )

        print(
            f"Automatic profile update: "
            f"{report['automatic_profile_update_allowed']}"
        )

        print(
            f"Naukri profile updated: "
            f"{report['profile_updated']}"
        )

        print(
            "\nOutput: data/optimized_profile.json"
        )


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    print(
        "\n===== CAREERPILOT PROFILE OPTIMIZER ====="
    )

    optimizer = ProfileOptimizer()

    report = optimizer.optimize()

    optimizer.save_report(report)

    optimizer.display_report(report)

    if not report["validation"]["passed"]:

        raise SystemExit(1)

    print(
        "\nProfile optimization completed successfully."
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(

            f"\nProfile optimization failed: "

            f"{type(error).__name__}: {error}"

        )

        raise SystemExit(1)
