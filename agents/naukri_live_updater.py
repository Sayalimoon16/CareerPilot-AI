
import json
import re
import unicodedata

from pathlib import Path
from datetime import datetime, timezone
from difflib import SequenceMatcher

from config import DRY_RUN, AUTO_UPDATE_PROFILE


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

CURRENT_PATH = BASE_DIR / "data" / "current_naukri_profile.json"

OPTIMIZED_PATH = BASE_DIR / "data" / "optimized_profile.json"

OUTPUT_PATH = BASE_DIR / "data" / "naukri_comparison_report.json"

SIMILARITY_THRESHOLD = 0.75

HIGH_PRIORITY_SKILLS = [
    "llm",
    "rag",
    "langchain",
    "ai agents",
    "multi-agent systems",
    "workflow automation",
    "ai orchestration",
    "prompt engineering",
    "fastapi",
    "rest api",
    "faiss",
    "sentence transformers",
    "transformers",
    "yolov8"
]


# ==========================================
# SKILL ALIAS MAPPING
# ==========================================

SKILL_ALIASES = {
    "natural language processing": "nlp",
    "nlp": "nlp",

    "large language models": "llm",
    "large language model": "llm",
    "llms": "llm",

    "rag pipelines": "rag",
    "rag pipeline": "rag",
    "retrieval augmented generation": "rag",
    "retrieval-augmented generation": "rag",

    "genrative ai": "generative ai",
    "genai": "generative ai",
    "gen ai": "generative ai",

    "ml": "machine learning",
    "dl": "deep learning",
    "cv": "computer vision",

    "convolutional neural network": "cnn",
    "convolutional neural networks": "cnn",
    "cnns": "cnn",

    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",

    "rest apis": "rest api",

    "mcp": "model context protocol",
    "model context protocol (mcp)": "model context protocol",

    "multi agent systems": "multi-agent systems",
    "multi-agent system": "multi-agent systems"
}


# ==========================================
# ROLE ALIAS MAPPING
# ==========================================

ROLE_ALIASES = {
    "ai ml engineer": "ai/ml engineer",
    "ai-ml engineer": "ai/ml engineer",
    "artificial intelligence engineer": "ai engineer",
    "ml engineer": "machine learning engineer",
    "genai engineer": "generative ai engineer",
    "gen ai engineer": "generative ai engineer"
}


# ==========================================
# KNOWN PROJECT ALIASES
# ==========================================

PROJECT_ALIASES = {
    "agentfleet - multi-agent ai & rag system":
        "agentfleet",

    "agentfleet - multi-agent ai & rag task orchestration platform":
        "agentfleet",

    "rag-based legal/medical q&a system":
        "legal medical rag",

    "ai-powered rag system for legal & medical document qa":
        "legal medical rag",

    "ai-based smart exam proctoring system":
        "smart exam proctoring",

    "ai-based smart exam proctoring & suspicious activity detection":
        "smart exam proctoring"
}


# ==========================================
# INTELLIGENT PROFILE COMPARISON
# ==========================================

class NaukriLiveUpdater:

    def __init__(self):

        self.current_profile = self.load_json(
            CURRENT_PATH
        )

        self.optimized_report = self.load_json(
            OPTIMIZED_PATH
        )

        self.optimized_profile = self.optimized_report[
            "optimized_profile"
        ]

        if not isinstance(self.optimized_profile, dict):
            raise ValueError(
                "Invalid optimized profile."
            )

        print(
            f"Candidate: "
            f"{self.optimized_report.get('candidate_name', 'Unknown')}"
        )

        print(f"Dry run: {DRY_RUN}")

        print("Comparison engine: V2")

    # ======================================
    # JSON LOADING
    # ======================================

    def load_json(self, path):

        if not path.exists():
            raise FileNotFoundError(
                f"File not found: {path}"
            )

        with path.open(
            "r", encoding="utf-8-sig"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError(
                f"Invalid JSON: {path.name}"
            )

        return data

    # ======================================
    # TEXT NORMALIZATION
    # ======================================

    def normalize(self, value):

        value = unicodedata.normalize(
            "NFKC", str(value or "")
        ).casefold()

        value = re.sub(
            r"[\u2010-\u2015]",
            "-",
            value
        )

        return " ".join(value.split())

    def normalize_skill(self, skill):

        skill = self.normalize(skill)

        return SKILL_ALIASES.get(
            skill, skill
        )

    def normalize_role(self, role):

        role = self.normalize(role)

        return ROLE_ALIASES.get(
            role, role
        )

    def normalize_project(self, project):

        project = self.normalize(project)

        return PROJECT_ALIASES.get(
            project, project
        )

    # ======================================
    # VALIDATE LIST DATA
    # ======================================

    def valid_list(self, value):

        return (
            isinstance(value, list)
            and all(
                isinstance(item, str)
                and item.strip()
                for item in value
            )
        )

    # ======================================
    # INFORMATION PRESERVATION
    # ======================================

    def extract_important_information(self, text):

        information = {}

        patterns = {
            "joining_availability":
                r"immediate joiner|immediate joining",

            "relocation":
                r"open to relocat[^.;|\n]*",

            "education":
                r"b\.?tech\s+\d{4}",

            "internship_experience":
                r"\d+\s+(?:months?|years?)\s+of\s+internship experience",

            "ragas_precision":
                r"(?:context\s+)?precision\s*[:=]?\s*\d+(?:\.\d+)?",

            "ragas_recall":
                r"recall\s*[:=]?\s*\d+(?:\.\d+)?"
        }

        for key, pattern in patterns.items():

            match = re.search(
                pattern,
                text or "",
                flags=re.IGNORECASE
            )

            if match:
                information[key] = match.group(0)

        return information

    # ======================================
    # COMPARE HEADLINE AND SUMMARY
    # ======================================

    def compare_text(self, field):

        current = self.current_profile.get(field)

        proposed = self.optimized_profile.get(field)

        if (
            not isinstance(current, str)
            or not current.strip()
        ):

            return {
                "field": field,
                "status": "Current value unavailable"
            }

        if (
            not isinstance(proposed, str)
            or not proposed.strip()
        ):

            return {
                "field": field,
                "status": "Proposed value unavailable"
            }

        current_information = (
            self.extract_important_information(
                current
            )
        )

        proposed_information = (
            self.extract_important_information(
                proposed
            )
        )

        missing_information = {}

        for key, value in current_information.items():

            if self.normalize(
                proposed_information.get(key, "")
            ) != self.normalize(value):

                missing_information[key] = value

        same_text = (
            self.normalize(current)
            == self.normalize(proposed)
        )

        if same_text:

            status = "No changes required"

        elif missing_information:

            status = "Review required - preserve information"

        else:

            status = "Review suggested changes"

        return {
            "field": field,

            "current_value": current,

            "proposed_value": proposed,

            "recommended_value": current,

            "status": status,

            "important_information_to_preserve":
                missing_information,

            "automatic_replacement_allowed": False
        }

    # ======================================
    # COMPARE SKILLS AND ROLES
    # ======================================

    def compare_list(self, field):

        current = self.current_profile.get(field)

        proposed = self.optimized_profile.get(field)

        if not self.valid_list(current):

            return {
                "field": field,
                "status": "Current value unavailable",
                "suggested_additions": [],
                "existing_items_to_preserve": []
            }

        if not self.valid_list(proposed):

            raise ValueError(
                f"Invalid proposed list: {field}"
            )

        if field == "key_skills":

            normalize_item = self.normalize_skill

        else:

            normalize_item = self.normalize_role

        current_map = {}

        proposed_map = {}

        for item in current:

            current_map.setdefault(
                normalize_item(item),
                item
            )

        for item in proposed:

            proposed_map.setdefault(
                normalize_item(item),
                item
            )

        matched = []

        additions = []

        preserved = []

        alias_matches = []

        for key, item in proposed_map.items():

            if key in current_map:

                matched.append(item)

                if self.normalize(
                    current_map[key]
                ) != self.normalize(item):

                    alias_matches.append({
                        "existing": current_map[key],
                        "proposed": item
                    })

            else:

                additions.append(item)

        for key, item in current_map.items():

            if key not in proposed_map:

                preserved.append(item)

        return {
            "field": field,

            "current_value": current,

            "proposed_value": proposed,

            "matched_items": matched,

            "alias_matches": alias_matches,

            "suggested_additions": additions,

            "existing_items_to_preserve": preserved,

            "automatic_removals": [],

            "status": (
                "Review suggested additions"
                if additions
                else "No additions required"
            )
        }

    # ======================================
    # SKILL PRIORITY RANKING
    # ======================================

    def prioritize_skills(self, comparison):

        additions = comparison.get(
            "suggested_additions", []
        )

        high_priority = []

        additional_skills = []

        for skill in additions:

            normalized = self.normalize_skill(skill)

            if normalized in HIGH_PRIORITY_SKILLS:

                high_priority.append(skill)

            else:

                additional_skills.append(skill)

        return {
            "high_priority": high_priority,

            "additional_skills": additional_skills,

            "total_suggested_skills": len(additions),

            "priority_source":
                "Configured AI engineering role preferences",

            "note":
                "Priorities are not verified recruiter demand."
        }

    # ======================================
    # PROJECT SIMILARITY MATCHING
    # ======================================

    def compare_projects(self):

        current = self.current_profile.get("projects")

        proposed = self.optimized_profile.get("projects")

        if not self.valid_list(current):

            return {
                "field": "projects",
                "status": "Current value unavailable",
                "matched_items": [],
                "suggested_additions": []
            }

        if not self.valid_list(proposed):

            raise ValueError(
                "Invalid proposed projects."
            )

        matched = []

        possible_duplicates = []

        additions = []

        for project in proposed:

            normalized = self.normalize_project(
                project
            )

            exact_match = next(
                (
                    existing
                    for existing in current
                    if self.normalize_project(
                        existing
                    ) == normalized
                ),
                None
            )

            if exact_match is not None:

                matched.append({
                    "existing": exact_match,

                    "proposed": project,

                    "similarity": 100.0,

                    "match_type":
                        "Exact or configured project alias"
                })

                continue

            best_match = None

            best_score = 0.0

            for existing in current:

                score = SequenceMatcher(
                    None,
                    normalized,
                    self.normalize_project(existing)
                ).ratio()

                if score > best_score:

                    best_score = score

                    best_match = existing

            if best_score >= SIMILARITY_THRESHOLD:

                possible_duplicates.append({
                    "existing": best_match,

                    "proposed": project,

                    "similarity": round(
                        best_score * 100, 2
                    ),

                    "status":
                        "Manual confirmation required"
                })

            else:

                additions.append(project)

        return {
            "field": "projects",

            "current_value": current,

            "proposed_value": proposed,

            "existing_project_count": len(current),

            "matched_items": matched,

            "possible_duplicates": possible_duplicates,

            "suggested_additions": additions,

            "existing_items_to_preserve": current,

            "automatic_removals": [],

            "status": (
                "Review project suggestions"
                if additions or possible_duplicates
                else "No new projects required"
            )
        }

    # ======================================
    # EMPLOYMENT DATE PARSING
    # ======================================

    def parse_month(self, value):

        value = str(value or "").strip()

        if value.casefold() == "present":

            return datetime.now(timezone.utc)

        for date_format in (
            "%B %Y",
            "%b %Y",
            "%Y-%m"
        ):

            try:

                return datetime.strptime(
                    value, date_format
                )

            except ValueError:

                continue

        return None

    # ======================================
    # EMPLOYMENT ANALYSIS
    # ======================================

    def analyze_employment(self):

        employment = self.current_profile.get(
            "employment", []
        )

        records = []

        warnings = []

        covered_months = set()

        complete_dates = True

        now = datetime.now(timezone.utc)

        current_month = (
            now.year * 12 + now.month - 1
        )

        if not isinstance(employment, list):

            raise ValueError(
                "Invalid employment data."
            )

        for job in employment:

            if not isinstance(job, dict):

                warnings.append(
                    "Invalid employment record."
                )

                complete_dates = False

                continue

            company = job.get(
                "company", "Unknown"
            )

            start = self.parse_month(
                job.get("start_date")
            )

            end = self.parse_month(
                job.get("end_date")
            )

            months = None

            if start and end:

                start_index = (
                    start.year * 12
                    + start.month - 1
                )

                end_index = (
                    end.year * 12
                    + end.month - 1
                )

                if (
                    start_index <= end_index
                    <= current_month
                ):

                    months = (
                        end_index - start_index + 1
                    )

                    covered_months.update(
                        range(
                            start_index,
                            end_index + 1
                        )
                    )

                else:

                    complete_dates = False

                    warnings.append(
                        f"Invalid date range: {company}"
                    )

            else:

                complete_dates = False

                warnings.append(
                    f"Verify employment dates: {company}"
                )

            records.append({
                "company": company,

                "designation": job.get("designation"),

                "employment_type":
                    job.get("employment_type"),

                "start_date": job.get("start_date"),

                "end_date": job.get("end_date"),

                "estimated_calendar_months": months
            })

            if "intern" in company.casefold():

                warnings.append(
                    f"Verify actual employer name: {company}"
                )

        total_months = (
            len(covered_months)
            if records and complete_dates
            else None
        )

        summary = self.current_profile.get(
            "professional_summary", ""
        ) or ""

        experience_match = re.search(
            r"(\d+)\s+months?\s+of\s+internship experience",
            summary,
            re.IGNORECASE
        )

        stated_months = (
            int(experience_match.group(1))
            if experience_match
            else None
        )

        if (
            stated_months is not None
            and total_months is not None
            and stated_months != total_months
        ):

            warnings.append(
                f"Summary states {stated_months} months, "
                f"but employment covers approximately "
                f"{total_months} calendar months. "
                f"Verify exact dates and internship duration."
            )

        return {
            "employment_count": len(records),

            "employment_records": records,

            "estimated_calendar_months": total_months,

            "summary_experience_months": stated_months,

            "warnings": warnings,

            "automatic_experience_update": False,

            "note":
                "Inclusive calendar-month estimate, "
                "not verified full-time experience."
        }

    # ======================================
    # CAREER PROFILE ANALYSIS
    # ======================================

    def analyze_career_profile(self):

        career = self.current_profile.get(
            "career_profile", {}
        )

        if not isinstance(career, dict):

            raise ValueError(
                "Invalid career profile."
            )

        recommendations = []

        industry = career.get(
            "current_industry", ""
        )

        salary = career.get(
            "preferred_annual_salary"
        )

        if self.normalize(industry) == "miscellaneous":

            recommendations.append(
                "Review IT Services & Consulting "
                "if it matches your employer's industry."
            )

        if (
            isinstance(salary, (int, float))
            and salary <= 100000
        ):

            recommendations.append(
                "Confirm preferred annual salary. "
                "Current value may not reflect your expectations."
            )

        if "other" in self.normalize(
            career.get("job_role")
        ):

            recommendations.append(
                "Review whether a more specific AI/ML "
                "job role is available."
            )

        return {
            "current_career_profile": career,

            "recommendations": recommendations,

            "automatic_changes": False
        }

    # ======================================
    # GENERATE FINAL COMPARISON
    # ======================================

    def compare_profiles(self):

        headline = self.compare_text("headline")

        summary = self.compare_text(
            "professional_summary"
        )

        skills = self.compare_list("key_skills")

        roles = self.compare_list(
            "preferred_job_roles"
        )

        projects = self.compare_projects()

        skill_priority = self.prioritize_skills(
            skills
        )

        employment = self.analyze_employment()

        career = self.analyze_career_profile()

        report = {
            "version": "2.0",

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "candidate_name": self.optimized_report.get(
                "candidate_name"
            ),

            "profile_hash": self.optimized_report.get(
                "profile_hash"
            ),

            "source":
                "Manually supplied profile snapshot",

            "dry_run": DRY_RUN,

            "automatic_update_configured":
                AUTO_UPDATE_PROFILE,

            "recruiter_data_quality":
                self.optimized_report.get(
                    "recruiter_data_quality", {}
                ),

            "comparisons": [
                headline,
                summary,
                skills,
                roles,
                projects
            ],

            "skill_priority": skill_priority,

            "employment_analysis": employment,

            "career_profile_analysis": career,

            "live_naukri_accessed": False,

            "live_update_allowed": False,

            "profile_updated": False,

            "automatic_deletions": False,

            "blockers": [
                "Live browser integration not implemented",

                "Platform permissions not confirmed",

                "Current profile requires manual verification",

                "Recruiter evidence and proposed changes "
                "require review"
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

        temp_path = OUTPUT_PATH.with_suffix(
            ".tmp"
        )

        with temp_path.open(
            "w", encoding="utf-8"
        ) as file:

            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(OUTPUT_PATH)

    # ======================================
    # DISPLAY COMPARISON REPORT
    # ======================================

    def display_report(self, report):

        print(
            "\n===== INTELLIGENT PROFILE COMPARISON ====="
        )

        for item in report["comparisons"]:

            print(f"\nField: {item['field']}")

            print(f"Status: {item['status']}")

            if item["field"] in [
                "headline",
                "professional_summary"
            ]:

                print(
                    f"Current: {item.get('current_value', '')}"
                )

                print(
                    f"Proposed: {item.get('proposed_value', '')}"
                )

                print("\nInformation to preserve:")

                for key, value in item.get(
                    "important_information_to_preserve",
                    {}
                ).items():

                    print(f"- {key}: {value}")

            if "matched_items" in item:

                print(
                    f"\nMatched items: "
                    f"{len(item['matched_items'])}"
                )

                for match in item["matched_items"]:

                    if isinstance(match, dict):

                        print(
                            f"- {match['existing']} "
                            f"<=> {match['proposed']}"
                        )

                    else:

                        print(f"- {match}")

            if item.get("alias_matches"):

                print("\nAlias matches:")

                for match in item["alias_matches"]:

                    print(
                        f"- {match['existing']} "
                        f"<=> {match['proposed']}"
                    )

            if item.get("possible_duplicates"):

                print("\nPossible duplicate projects:")

                for match in item["possible_duplicates"]:

                    print(
                        f"- {match['existing']} "
                        f"<=> {match['proposed']} "
                        f"({match['similarity']}%)"
                    )

            if "suggested_additions" in item:

                additions = item["suggested_additions"]

                print(
                    f"\nSuggested additions: "
                    f"{len(additions)}"
                )

                for value in additions:

                    print(f"- {value}")

            if "existing_items_to_preserve" in item:

                print("\nExisting items to preserve:")

                for value in item[
                    "existing_items_to_preserve"
                ]:

                    print(f"- {value}")

        print("\n===== SKILL PRIORITY ANALYSIS =====")

        priority = report["skill_priority"]

        print("\nHigh priority skills:")

        for skill in priority["high_priority"]:

            print(f"- {skill}")

        print("\nAdditional skills:")

        for skill in priority["additional_skills"]:

            print(f"- {skill}")

        print(f"\nPriority source: {priority['priority_source']}")

        print("\n===== EMPLOYMENT ANALYSIS =====")

        employment = report["employment_analysis"]

        print(
            f"Employment records: "
            f"{employment['employment_count']}"
        )

        print(
            f"Estimated calendar months: "
            f"{employment['estimated_calendar_months']}"
        )

        print(
            f"Summary experience: "
            f"{employment['summary_experience_months']} months"
        )

        for job in employment["employment_records"]:

            print(
                f"\n- {job['company']} | "
                f"{job['designation']}"
            )

            print(
                f"  Duration: "
                f"{job['estimated_calendar_months']} "
                f"calendar months"
            )

        print("\nEmployment warnings:")

        for warning in employment["warnings"]:

            print(f"- {warning}")

        print("\n===== CAREER PROFILE ANALYSIS =====")

        for recommendation in report[
            "career_profile_analysis"
        ]["recommendations"]:

            print(f"- {recommendation}")

        print("\n===== SAFETY STATUS =====")

        print("Live Naukri accessed: False")

        print("Live update allowed: False")

        print("Profile updated: False")

        print("Automatic deletions: False")

        print("\n===== BLOCKERS =====")

        for blocker in report["blockers"]:

            print(f"- {blocker}")

        print(
            "\nOutput: data/naukri_comparison_report.json"
        )


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    print(
        "\n===== CAREERPILOT PROFILE COMPARISON V2 ====="
    )

    updater = NaukriLiveUpdater()

    report = updater.compare_profiles()

    updater.save_report(report)

    updater.display_report(report)

    print(
        "\nIntelligent profile comparison "
        "completed successfully."
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nError: {type(error).__name__}: {error}"
        )

        raise SystemExit(1)
