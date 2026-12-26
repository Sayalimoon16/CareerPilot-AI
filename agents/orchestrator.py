
import argparse
import json
import os
import subprocess
import sys
import time

from pathlib import Path
from datetime import datetime, timezone
from typing import TypedDict, List, Dict, Any

from langgraph.graph import StateGraph, START, END


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"

OUTPUT_PATH = DATA_DIR / "orchestration_report.json"

AGENT_TIMEOUT = 600


# ==========================================
# SHARED LANGGRAPH STATE
# ==========================================

class CareerPilotState(TypedDict):

    started_at: str

    finished_at: str

    send_notifications: bool

    current_agent: str

    completed_agents: List[str]

    failed_agents: List[str]

    execution_results: List[Dict[str, Any]]

    errors: List[str]

    status: str

    total_execution_time: float


# ==========================================
# CAREERPILOT ORCHESTRATOR
# ==========================================

class CareerPilotOrchestrator:

    def __init__(self, send_notifications=False):

        self.send_notifications = send_notifications

        DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        self.graph = self.build_graph()

    # ======================================
    # EXECUTE PYTHON AGENT
    # ======================================

    def execute_agent(
        self,
        state,
        agent_name,
        module_name,
        arguments=None,
        python_code=None,
        timeout=AGENT_TIMEOUT
    ):

        arguments = arguments or []

        print("\n" + "=" * 60)

        print(f"STARTING AGENT: {agent_name}")

        print("=" * 60)

        started = time.perf_counter()

        command = [sys.executable, "-u"]

        if python_code is None:

            command += [
                "-m",
                module_name,
                *arguments
            ]

        else:

            command += [
                "-c",
                python_code,
                *arguments
            ]

        completed_agents = list(
            state["completed_agents"]
        )

        failed_agents = list(
            state["failed_agents"]
        )

        execution_results = list(
            state["execution_results"]
        )

        errors = list(state["errors"])

        result = {
            "agent": agent_name,
            "module": module_name,
            "status": "Running",
            "return_code": None,
            "execution_time_seconds": 0,
            "error": None
        }

        environment = os.environ.copy()

        environment["PYTHONUTF8"] = "1"

        environment["PYTHONUNBUFFERED"] = "1"

        try:

            process = subprocess.run(
                command,
                cwd=str(BASE_DIR),
                env=environment,
                timeout=timeout,
                check=False
            )

            result["return_code"] = (
                process.returncode
            )

            if process.returncode == 0:

                result["status"] = "Success"

                completed_agents.append(
                    agent_name
                )

            else:

                raise RuntimeError(
                    f"Agent exited with code "
                    f"{process.returncode}"
                )

        except subprocess.TimeoutExpired:

            message = (
                f"{agent_name} exceeded "
                f"{timeout} seconds."
            )

            result["status"] = "Failed"

            result["error"] = message

            failed_agents.append(agent_name)

            errors.append(message)

        except Exception as error:

            message = (
                f"{agent_name}: "
                f"{type(error).__name__}: {error}"
            )

            result["status"] = "Failed"

            result["error"] = message

            failed_agents.append(agent_name)

            errors.append(message)

        elapsed = round(
            time.perf_counter() - started,
            2
        )

        result["execution_time_seconds"] = elapsed

        execution_results.append(result)

        print(f"\nAgent: {agent_name}")

        print(f"Status: {result['status']}")

        print(f"Execution time: {elapsed} seconds")

        if result["error"]:

            print(f"Error: {result['error']}")

        return {
            "current_agent": agent_name,

            "completed_agents": completed_agents,

            "failed_agents": failed_agents,

            "execution_results": execution_results,

            "errors": errors,

            "status": (
                "Failed"
                if errors
                else "Running"
            )
        }

    # ======================================
    # RESUME ANALYZER NODE
    # ======================================

    def resume_analyzer_node(self, state):

        return self.execute_agent(
            state,
            "Resume Analyzer",
            "agents.resume_analyzer"
        )

    # ======================================
    # JOB COLLECTION NODE
    # ======================================

    def job_collection_node(self, state):

        return self.execute_agent(
            state,
            "Job Monitor, Extractor and Deduplicator",
            "agents.job_deduplicator"
        )

    # ======================================
    # JOB MATCHING NODE
    # ======================================


    # CareerPilot integrated workflow

    def independent_search_node(self, state):

        return self.execute_agent(

            state,

            "Independent Job Search",

            "agents.job_search_agent",

            timeout=1800
        )


    def independent_import_node(self, state):

        return self.execute_agent(

            state,

            "Independent Job Database Import",

            "agents.job_deduplicator",

            python_code=(

                "import json; "

                "from pathlib import Path; "

                "from agents.job_deduplicator "
                "import JobDeduplicator; "

                "jobs = json.loads("
                "Path('data/independent_jobs.json')"
                ".read_text(encoding='utf-8')); "

                "assert isinstance(jobs, list); "

                "d = JobDeduplicator(); "

                "d.process_jobs(jobs); "

                "print(d.get_statistics())"
            )
        )


    def link_resolver_node(self, state):

        return self.execute_agent(

            state,

            "Employer Link Resolver",

            "agents.job_link_resolver"
        )


    def job_matching_node(self, state):

        return self.execute_agent(
            state,
            "Job Matching Pipeline",
            "agents.job_matching_pipeline"
        )

    # ======================================
    # JOB VERIFICATION NODE
    # ======================================

    def job_verifier_node(self, state):

        return self.execute_agent(
            state,
            "Job Verification Agent",

            "agents.job_verifier",

            python_code=(

                "from pathlib import Path; "

                "import agents.job_verifier as verifier; "

                "verifier.INPUT_PATH = "
                "Path('data/resolved_jobs.json').resolve(); "

                "verifier.main()"
            ),

            timeout=1800
        )

    # ======================================
    # RECRUITER ANALYZER NODE
    # ======================================

    def recruiter_analyzer_node(self, state):

        return self.execute_agent(
            state,
            "Recruiter Analyzer",
            "agents.recruiter_analyzer"
        )

    # ======================================
    # PROFILE ANALYZER NODE
    # ======================================

    def profile_analyzer_node(self, state):

        return self.execute_agent(
            state,
            "Profile Analyzer",
            "agents.profile_analyzer"
        )

    # ======================================
    # PROFILE OPTIMIZER NODE
    # ======================================

    def profile_optimizer_node(self, state):

        return self.execute_agent(
            state,
            "Profile Optimizer",
            "agents.profile_optimizer"
        )

    # ======================================
    # PROFILE COMPARISON NODE
    # ======================================

    def profile_comparison_node(self, state):

        return self.execute_agent(
            state,
            "Intelligent Profile Comparison",
            "agents.naukri_live_updater"
        )

    # ======================================
    # GMAIL NOTIFICATION NODE
    # ======================================

    def notification_node(self, state):

        arguments = []

        if state["send_notifications"]:

            arguments.append("--send")

        return self.execute_agent(
            state,
            "Gmail Notification Pipeline",
            "agents.notification_pipeline",
            arguments
        )

    # ======================================
    # CONDITIONAL ROUTING
    # ======================================

    def check_agent_status(self, state):

        if state["errors"]:

            return "failed"

        return "success"

    # ======================================
    # FINAL REPORT NODE
    # ======================================

    def finalize_node(self, state):

        finished_at = datetime.now(
            timezone.utc
        )

        started_at = datetime.fromisoformat(
            state["started_at"]
        )

        total_time = round(
            (
                finished_at - started_at
            ).total_seconds(),
            2
        )

        return {
            "finished_at": finished_at.isoformat(),

            "total_execution_time": total_time,

            "status": (
                "Failed"
                if state["errors"]
                else "Completed"
            )
        }

    # ======================================
    # BUILD LANGGRAPH WORKFLOW
    # ======================================

    def build_graph(self):

        workflow = StateGraph(
            CareerPilotState
        )

        nodes = [
            (
                "resume_analyzer",
                self.resume_analyzer_node
            ),
            (
                "job_collection",
                self.job_collection_node
            ),
            (
                "independent_search",
                self.independent_search_node
            ),

            (
                "independent_import",
                self.independent_import_node
            ),

            (
                "job_matching",
                self.job_matching_node
            ),

            (
                "link_resolver",
                self.link_resolver_node
            ),
            (
                "job_verifier",
                self.job_verifier_node
            ),
            (
                "recruiter_analyzer",
                self.recruiter_analyzer_node
            ),
            (
                "profile_analyzer",
                self.profile_analyzer_node
            ),
            (
                "profile_optimizer",
                self.profile_optimizer_node
            ),
            (
                "profile_comparison",
                self.profile_comparison_node
            ),
            (
                "notification",
                self.notification_node
            )
        ]

        for node_name, node_function in nodes:

            workflow.add_node(
                node_name,
                node_function
            )

        workflow.add_node(
            "finalize",
            self.finalize_node
        )

        workflow.add_edge(
            START,
            nodes[0][0]
        )

        for index, (node_name, _) in enumerate(nodes):

            if index + 1 < len(nodes):

                next_node = nodes[index + 1][0]

            else:

                next_node = "finalize"

            workflow.add_conditional_edges(
                node_name,

                self.check_agent_status,

                {
                    "success": next_node,

                    "failed": "finalize"
                }
            )

        workflow.add_edge(
            "finalize",
            END
        )

        return workflow.compile()

    # ======================================
    # SAVE EXECUTION REPORT
    # ======================================

    def save_report(self, report):

        temp_path = OUTPUT_PATH.with_suffix(
            ".tmp"
        )

        with temp_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(
            OUTPUT_PATH
        )

    # ======================================
    # DISPLAY FINAL REPORT
    # ======================================

    def display_report(self, report):

        print("\n" + "=" * 60)

        print("CAREERPILOT AI - FINAL EXECUTION REPORT")

        print("=" * 60)

        print(
            f"Workflow status: {report['status']}"
        )

        print(
            f"Notification dry run: "
            f"{not report['send_notifications']}"
        )

        print(
            f"Completed stages: "
            f"{len(report['completed_agents'])}/12"
        )

        print(
            f"Failed stages: "
            f"{len(report['failed_agents'])}"
        )

        print(
            f"Total execution time: "
            f"{report['total_execution_time']} seconds"
        )

        print("\n===== AGENT RESULTS =====")

        for index, result in enumerate(
            report["execution_results"],
            1
        ):

            print(
                f"{index}. {result['agent']} | "
                f"{result['status']} | "
                f"{result['execution_time_seconds']}s"
            )

        if report["errors"]:

            print("\n===== ERRORS =====")

            for error in report["errors"]:

                print(f"- {error}")

        print("\n===== SAFETY STATUS =====")

        print("Live Naukri profile update: Disabled")

        print("Automatic job application: Disabled")

        print(
            "\nReport saved: "
            "data/orchestration_report.json"
        )

    # ======================================
    # RUN COMPLETE WORKFLOW
    # ======================================

    def run(self):

        initial_state = {
            "started_at": datetime.now(
                timezone.utc
            ).isoformat(),

            "finished_at": "",

            "send_notifications":
                self.send_notifications,

            "current_agent": "",

            "completed_agents": [],

            "failed_agents": [],

            "execution_results": [],

            "errors": [],

            "status": "Running",

            "total_execution_time": 0.0
        }

        print("\n===== CAREERPILOT AI ORCHESTRATOR =====")

        print(
            f"Notification dry run: "
            f"{not self.send_notifications}"
        )

        print("Workflow engine: LangGraph")

        print("Automatic job application: Disabled")

        print("Live profile update: Disabled")

        final_state = self.graph.invoke(
            initial_state,
            config={
                "recursion_limit": 30
            }
        )

        self.save_report(
            final_state
        )

        self.display_report(
            final_state
        )

        return final_state


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--send",
        action="store_true",
        help="Enable actual Gmail notifications"
    )

    args = parser.parse_args()

    orchestrator = CareerPilotOrchestrator(
        send_notifications=args.send
    )

    report = orchestrator.run()

    if report["status"] != "Completed":

        raise SystemExit(1)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(
            f"\nOrchestration error: "
            f"{type(error).__name__}: {error}"
        )

        raise SystemExit(1)
