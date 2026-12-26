
import json
import hashlib
import argparse

from pathlib import Path
from datetime import datetime, timezone

from config import DRY_RUN, AUTO_UPDATE_PROFILE


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

PROFILE_PATH = (
    BASE_DIR / "data" / "optimized_profile.json"
)

APPROVAL_PATH = (
    BASE_DIR / "data" / "profile_approval.json"
)

OUTPUT_PATH = (
    BASE_DIR / "data" / "profile_update_report.json"
)

RESUME_PROFILE_PATH = (
    BASE_DIR / "data" / "resume_profile.json"
)

MAX_HEADLINE_LENGTH = 250

MAX_SUMMARY_LENGTH = 1000

MAX_KEY_SKILLS = 30

LIVE_UPDATE_IMPLEMENTED = False


# ==========================================
# NAUKRI PROFILE UPDATER
# ==========================================

class NaukriProfileUpdater:

    def __init__(self):

        self.report = self.load_json(PROFILE_PATH)

        self.profile = self.report.get(
            "optimized_profile", {}
        )

        self.profile_hash = self.generate_hash(
            self.profile
        )

        self.resume_data = self.load_json(
            RESUME_PROFILE_PATH
        )

        self.resume_profile = self.resume_data.get(
            "profile", self.resume_data
        )

        self.approval = {}

        if APPROVAL_PATH.exists():

            self.approval = self.load_json(
                APPROVAL_PATH
            )

        print(
            f"Candidate: "
            f"{self.report.get('candidate_name', 'Unknown')}"
        )

        print(f"Dry run: {DRY_RUN}")

        print(
            f"Automatic profile update: "
            f"{AUTO_UPDATE_PROFILE}"
        )

    # ======================================
    # LOAD JSON
    # ======================================

    def load_json(self, path):

        if not path.exists():

            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

        with open(
            path, "r", encoding="utf-8"
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):

            raise ValueError(
                f"Invalid JSON structure: {path.name}"
            )

        return data

    # ======================================
    # SAVE JSON
    # ======================================

    def save_json(self, path, data):

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        temp_path = path.with_suffix(".tmp")

        with open(
            temp_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(path)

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
    # NORMALIZE TEXT
    # ======================================

    def normalize_text(self, value):

        return " ".join(
            str(value or "").casefold().split()
        )

    # ======================================
    # VALIDATE OPTIMIZED PROFILE
    # ======================================

    def validate_profile(self):

        errors = []

        if not isinstance(self.profile, dict):

            return {
                "passed": False,
                "errors": ["Invalid optimized profile."]
            }

        stored_hash = self.report.get(
            "profile_hash", ""
        )

        if stored_hash != self.profile_hash:

            errors.append(
                "Profile hash mismatch."
            )

        if self.report.get(
            "validation", {}
        ).get("passed") is not True:

            errors.append(
                "Optimizer validation failed."
            )

        headline = self.profile.get(
            "headline", ""
        )

        summary = self.profile.get(
            "professional_summary", ""
        )

        skills = self.profile.get(
            "key_skills", []
        )

        if (
            not isinstance(headline, str)
            or not headline.strip()
        ):

            errors.append("Headline is empty or invalid.")

        elif len(headline) > MAX_HEADLINE_LENGTH:

            errors.append(
                "Headline exceeds configured limit."
            )

        if (
            not isinstance(summary, str)
            or not summary.strip()
        ):

            errors.append("Summary is empty or invalid.")

        elif len(summary) > MAX_SUMMARY_LENGTH:

            errors.append(
                "Summary exceeds configured limit."
            )

        if (
            not isinstance(skills, list)
            or not skills
            or not all(
                isinstance(skill, str) and skill.strip()
                for skill in skills
            )
        ):

            errors.append(
                "Invalid key skills list."
            )

        else:

            if len(skills) > MAX_KEY_SKILLS:

                errors.append(
                    "Too many recommended key skills."
                )

            original_skills = {

                self.normalize_text(skill)

                for skill in self.resume_profile.get(
                    "technical_skills", []
                )

                if isinstance(skill, str)

            }

            normalized_skills = [

                self.normalize_text(skill)

                for skill in skills

            ]

            for skill in skills:

                if (
                    self.normalize_text(skill)
                    not in original_skills
                ):

                    errors.append(
                        f"Unsupported skill: {skill}"
                    )

            if len(normalized_skills) != len(
                set(normalized_skills)
            ):

                errors.append(
                    "Duplicate skills detected."
                )

        return {

            "passed": not errors,

            "errors": errors,

            "hash_verified": (
                stored_hash == self.profile_hash
            )

        }

    # ======================================
    # DISPLAY PROFILE PREVIEW
    # ======================================

    def display_preview(self):

        print("\n===== PROFILE UPDATE PREVIEW =====")

        print("\nHeadline:")

        print(
            self.profile.get("headline", "")
        )

        print("\nProfessional Summary:")

        print(
            self.profile.get(
                "professional_summary", ""
            )
        )

        print("\nRecommended Key Skills:")

        for index, skill in enumerate(

            self.profile.get("key_skills", []),

            start=1

        ):

            print(f"{index}. {skill}")

        print("\nPreferred Job Roles:")

        for role in self.profile.get(
            "preferred_job_roles", []
        ):

            print(f"- {role}")

        print("\nProjects:")

        for project in self.profile.get(
            "projects", []
        ):

            print(f"- {project}")

        print("\nProfile hash:")

        print(self.profile_hash)

    # ======================================
    # APPROVE PROFILE
    # ======================================

    def approve_profile(self):

        validation = self.validate_profile()

        if not validation["passed"]:

            raise ValueError(
                "Invalid profile cannot be approved."
            )

        self.display_preview()

        print(
            "\nReview all proposed profile content."
        )

        print(
            "Approval records your acceptance of "
            "this exact local profile version."
        )

        print(
            "It does not perform a live Naukri update."
        )

        confirmation = input(
            "\nType APPROVE to confirm: "
        ).strip()

        if confirmation != "APPROVE":

            print("\nApproval cancelled.")

            return False

        approval = {

            "approved": True,

            "approved_profile_hash": self.profile_hash,

            "approved_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "candidate_name": self.report.get(
                "candidate_name", ""
            ),

            "approval_scope": (
                "Local profile proposal only"
            )

        }

        self.save_json(
            APPROVAL_PATH,
            approval
        )

        self.approval = approval

        print(
            "\nProfile proposal approved successfully."
        )

        print(
            "No live Naukri changes were made."
        )

        return True

    # ======================================
    # REVOKE APPROVAL
    # ======================================

    def revoke_approval(self):

        approval = {

            "approved": False,

            "approved_profile_hash": None,

            "revoked_at": datetime.now(
                timezone.utc
            ).isoformat()

        }

        self.save_json(
            APPROVAL_PATH,
            approval
        )

        self.approval = approval

        print(
            "\nProfile approval revoked."
        )

    # ======================================
    # CHECK APPROVAL
    # ======================================

    def check_approval(self):

        if self.approval.get(
            "approved"
        ) is not True:

            return {

                "approved": False,

                "status": "Pending user approval"

            }

        approved_hash = self.approval.get(
            "approved_profile_hash"
        )

        if approved_hash != self.profile_hash:

            return {

                "approved": False,

                "status": (
                    "Profile changed - new approval required"
                )

            }

        if self.approval.get(
            "candidate_name"
        ) != self.report.get(
            "candidate_name"
        ):

            return {

                "approved": False,

                "status": "Candidate mismatch"

            }

        return {

            "approved": True,

            "status": "Approved local profile proposal",

            "approved_at": self.approval.get(
                "approved_at"
            )

        }

    # ======================================
    # CHECK SAFETY CONDITIONS
    # ======================================

    def check_safety(
        self,
        validation,
        approval
    ):

        blockers = []

        quality = self.report.get(
            "recruiter_data_quality", {}
        )

        if not validation["passed"]:

            blockers.append(
                "Profile validation failed."
            )

        if not approval["approved"]:

            blockers.append(
                "User approval required."
            )

        if DRY_RUN:

            blockers.append(
                "Dry run is enabled."
            )

        if not AUTO_UPDATE_PROFILE:

            blockers.append(
                "Automatic profile update is disabled."
            )

        if quality.get(
            "sufficient_data"
        ) is not True:

            blockers.append(
                "Insufficient recruiter evidence."
            )

        if self.report.get(
            "automatic_profile_update_allowed"
        ) is not True:

            blockers.append(
                "Optimizer does not authorize automatic updates."
            )

        if not LIVE_UPDATE_IMPLEMENTED:

            blockers.append(
                "Live browser update is not implemented."
            )

        return {

            "live_update_allowed": not blockers,

            "blockers": blockers,

            "dry_run": DRY_RUN,

            "auto_update_profile": (
                AUTO_UPDATE_PROFILE
            ),

            "recruiter_data_sufficient": (
                quality.get("sufficient_data") is True
            )

        }

    # ======================================
    # GENERATE UPDATE PLAN
    # ======================================

    def generate_update_plan(self):

        fields = [

            "headline",

            "professional_summary",

            "key_skills",

            "preferred_job_roles",

            "projects"

        ]

        update_plan = []

        for field in fields:

            if field not in self.profile:
                continue

            update_plan.append({

                "field": field,

                "proposed_value": self.profile[field],

                "current_naukri_value": None,

                "comparison_status": (
                    "Live comparison pending"
                ),

                "update_status": "Not executed"

            })

        return update_plan

    # ======================================
    # PROCESS PROFILE UPDATE
    # ======================================

    def process_update(self):

        validation = self.validate_profile()

        approval = self.check_approval()

        safety = self.check_safety(
            validation,
            approval
        )

        update_plan = (
            self.generate_update_plan()
            if validation["passed"]
            else []
        )

        if not validation["passed"]:

            status = "Validation failed"

        elif DRY_RUN:

            status = "Dry run completed"

        else:

            status = "Live update blocked"

        report = {

            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "candidate_name": self.report.get(
                "candidate_name", ""
            ),

            "profile_hash": self.profile_hash,

            "status": status,

            "validation": validation,

            "approval": approval,

            "safety": safety,

            "update_plan": update_plan,

            "proposed_fields": len(update_plan),

            "updated_fields": [],

            "failed_fields": [],

            "profile_updated": False,

            "resume_uploaded": False,

            "live_naukri_accessed": False,

            "verification_status": "Not executed"

        }

        self.save_json(
            OUTPUT_PATH,
            report
        )

        return report

    # ======================================
    # DISPLAY REPORT
    # ======================================

    def display_report(self, report):

        print("\n===== PROFILE UPDATE SUMMARY =====")

        print(
            f"Candidate: {report['candidate_name']}"
        )

        print(
            f"Status: {report['status']}"
        )

        print(
            f"Validation passed: "
            f"{report['validation']['passed']}"
        )

        print(
            f"Profile hash verified: "
            f"{report['validation']['hash_verified']}"
        )

        for error in report[
            "validation"
        ]["errors"]:

            print(f"- {error}")

        print("\n===== APPROVAL STATUS =====")

        print(
            f"Approved: "
            f"{report['approval']['approved']}"
        )

        print(
            f"Status: "
            f"{report['approval']['status']}"
        )

        print("\n===== UPDATE PLAN =====")

        for item in report["update_plan"]:

            print(
                f"{item['field']}: "
                f"{item['update_status']}"
            )

        print("\n===== SAFETY CHECK =====")

        print(
            f"Live update allowed: "
            f"{report['safety']['live_update_allowed']}"
        )

        for blocker in report[
            "safety"
        ]["blockers"]:

            print(f"- {blocker}")

        print("\n===== FINAL RESULT =====")

        print(
            f"Proposed fields: "
            f"{report['proposed_fields']}"
        )

        print(
            f"Updated fields: "
            f"{len(report['updated_fields'])}"
        )

        print(
            f"Naukri profile updated: "
            f"{report['profile_updated']}"
        )

        print(
            f"Resume uploaded: "
            f"{report['resume_uploaded']}"
        )

        print(
            f"Live Naukri accessed: "
            f"{report['live_naukri_accessed']}"
        )

        print(
            "\nOutput: data/profile_update_report.json"
        )


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="CareerPilot Profile Update Agent"
    )

    actions = parser.add_mutually_exclusive_group()

    actions.add_argument(
        "--preview",
        action="store_true"
    )

    actions.add_argument(
        "--approve",
        action="store_true"
    )

    actions.add_argument(
        "--revoke",
        action="store_true"
    )

    args = parser.parse_args()

    print(
        "\n===== CAREERPILOT NAUKRI PROFILE UPDATER ====="
    )

    updater = NaukriProfileUpdater()

    if args.preview:

        updater.display_preview()

        return

    if args.approve:

        if not updater.approve_profile():

            return

    if args.revoke:

        updater.revoke_approval()

    report = updater.process_update()

    updater.display_report(report)

    if not report["validation"]["passed"]:

        raise SystemExit(1)

    print(
        "\nProfile update planning completed successfully."
    )


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nProfile updater failed: "
            f"{type(error).__name__}: {error}"
        )

        raise SystemExit(1)
