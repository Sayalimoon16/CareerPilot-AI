
import argparse
import logging
import schedule
import time

from datetime import datetime
from scheduler import run_agent


# ==========================================
# LOGGING
# ==========================================

logger = logging.getLogger("CareerPilotDailyScheduler")


# ==========================================
# SCHEDULED TASK
# ==========================================

def run_scheduled_task(send=False):

    print("\n" + "=" * 55)

    print("CAREERPILOT SCHEDULED EXECUTION")

    print("=" * 55)

    print(
        "Execution time:",
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )

    try:

        success = run_agent(send=send)

        if success:

            logger.info(
                "Scheduled workflow completed successfully"
            )

        else:

            logger.error(
                "Scheduled workflow failed. "
                "Waiting for next scheduled execution."
            )

    except Exception:

        logger.exception(
            "Scheduled execution error"
        )


# ==========================================
# START AUTOMATIC SCHEDULER
# ==========================================

def start_daily_scheduler(
    interval_minutes=30,
    send=False
):

    schedule.clear()

    print("\n===== CAREERPILOT AUTOMATIC SCHEDULER =====")

    print(f"Interval: {interval_minutes} minutes")

    print(f"Send notifications: {send}")

    print("Automatic job application: Disabled")

    print("Live Naukri profile update: Disabled")

    print("Press Ctrl+C to stop scheduler")

    # First execution immediately

    run_scheduled_task(send=send)

    # Register recurring execution

    schedule.every(
        interval_minutes
    ).minutes.do(
        run_scheduled_task,
        send=send
    )

    print(
        "\nNext execution:",
        schedule.next_run()
    )

    while True:

        try:

            schedule.run_pending()

            time.sleep(5)

        except KeyboardInterrupt:

            print("\nScheduler stopped by user")

            break

        except Exception:

            logger.exception("Scheduler error")

            time.sleep(60)


# ==========================================
# MAIN EXECUTION
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Execution interval in minutes"
    )

    parser.add_argument(
        "--send",
        action="store_true",
        help="Enable Gmail notifications"
    )

    args = parser.parse_args()

    if args.interval <= 0:

        parser.error(
            "Interval must be greater than zero"
        )

    start_daily_scheduler(
        interval_minutes=args.interval,
        send=args.send
    )


if __name__ == "__main__":

    main()
