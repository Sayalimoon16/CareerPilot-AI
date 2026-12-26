
import argparse
import logging
import subprocess
import sys
import threading

from pathlib import Path
from datetime import datetime


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

LOG_DIR = BASE_DIR / "logs"

LOG_DIR.mkdir(parents=True, exist_ok=True)

WORKFLOW_TIMEOUT = 5700

RUN_LOCK = threading.Lock()


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_DIR / "scheduler.log",
            encoding="utf-8"
        ),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger("CareerPilotScheduler")


# ==========================================
# EXECUTE CAREERPILOT WORKFLOW
# ==========================================

def run_agent(send=False) -> bool:

    if not RUN_LOCK.acquire(blocking=False):

        logger.warning(
            "Workflow already running. Skipping execution."
        )

        return False

    try:

        logger.info("=" * 50)

        logger.info("Starting CareerPilot AI workflow")

        logger.info(
            "Started at: %s",
            datetime.now().isoformat()
        )

        logger.info("Send notifications: %s", send)

        command = [
            sys.executable,
            "-u",
            "-m",
            "agents.orchestrator"
        ]

        if send:

            command.append("--send")

        process = subprocess.run(
            command,
            cwd=str(BASE_DIR),
            timeout=WORKFLOW_TIMEOUT,
            check=False
        )

        if process.returncode == 0:

            logger.info(
                "CareerPilot workflow completed successfully"
            )

            return True

        logger.error(
            "Workflow failed with exit code %s",
            process.returncode
        )

        return False

    except subprocess.TimeoutExpired:

        logger.error(
            "Workflow exceeded maximum execution time"
        )

        return False

    except Exception:

        logger.exception(
            "Unexpected workflow execution error"
        )

        return False

    finally:

        RUN_LOCK.release()


# ==========================================
# LEGACY RESUME UPDATE FUNCTION
# ==========================================

def run_resume_only_agent() -> bool:

    logger.warning(
        "Automatic resume upload is disabled"
    )

    return False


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

    success = run_agent(send=args.send)

    raise SystemExit(0 if success else 1)


if __name__ == "__main__":

    main()
