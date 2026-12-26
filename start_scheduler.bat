@echo off
title CareerPilot AI Scheduler

echo ========================================
echo Starting CareerPilot AI Scheduler
echo ========================================
echo Execution interval: 30 minutes
echo Notification mode: Dry Run
echo Automatic job application: Disabled
echo Live profile update: Disabled
echo Press Ctrl+C to stop
echo.

cd /d "%~dp0"

python daily_scheduler.py --interval 30

pause