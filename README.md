
# CareerPilot AI

An intelligent multi-agent career automation system developed using Python, LangGraph and Generative AI.

## Developer

Sayali Moon

GitHub: https://github.com/Sayalimoon16

## Overview

CareerPilot AI automates job discovery, resume analysis, job matching, recruiter analysis, career profile recommendations and Gmail notifications through a coordinated multi-agent architecture.

## Features

- AI-powered resume analysis
- Gmail-based job discovery
- LLM-powered job extraction
- SQLite-based job deduplication
- Resume and job matching
- Job listing verification
- Recruiter demand analysis
- Career profile analysis
- AI-powered profile optimization
- Naukri profile comparison
- Gmail notifications
- LangGraph workflow orchestration
- Automatic local scheduling
- GitHub Actions cloud execution

## Architecture

Resume Analyzer
    ↓
Job Monitor, Extractor and Deduplicator
    ↓
Job Matching Pipeline
    ↓
Job Verification Agent
    ↓
Recruiter Analyzer
    ↓
Profile Analyzer
    ↓
Profile Optimizer
    ↓
Intelligent Profile Comparison
    ↓
Gmail Notification Pipeline

## Technology Stack

- Python
- LangChain
- LangGraph
- Groq LLM
- Pydantic
- SQLite
- Gmail IMAP and SMTP
- GitHub Actions

## Project Structure

    CareerPilot-AI/
    ├── agents/
    ├── notifications/
    ├── .github/workflows/
    ├── config.py
    ├── scheduler.py
    ├── daily_scheduler.py
    ├── start_scheduler.bat
    ├── requirements.txt
    ├── .env.example
    ├── .gitignore
    └── README.md

## Installation

    git clone https://github.com/Sayalimoon16/CareerPilot-AI.git
    cd CareerPilot-AI
    pip install -r requirements.txt

## Environment Configuration

Create a .env file using .env.example.

Configure the Groq API key, Gmail source account,
Gmail app passwords and notification receiver.

Keep all credentials private.

Place the resume PDF inside the resume directory
and configure its path in config.py.

Provide the current Naukri profile snapshot in
data/current_naukri_profile.json.

## Run the Workflow

Dry run:

    python scheduler.py

Enable Gmail notifications:

    python scheduler.py --send

## Automatic Local Scheduling

Run every 30 minutes:

    python daily_scheduler.py --interval 30 --send

## Cloud Execution

GitHub Actions supports manual cloud execution.

Configure the required repository secrets before
running the CareerPilot AI Automation workflow.

Recurring cloud scheduling and persistent cloud
state are planned enhancements.

## Safety and Privacy

- Automatic job application is disabled.
- Live Naukri profile modification is disabled.
- Profile recommendations require human review.
- Unverified job listings require manual confirmation.
- Resume files, credentials, databases and private
  profile information must not be committed.

## Development Status

The nine-stage multi-agent workflow has been
successfully tested locally.

## Future Enhancements

- Persistent cloud storage
- Scheduled cloud execution
- Improved job verification
- Enhanced recruiter analytics
- Career analytics dashboard

## Acknowledgements

The project was initially based on the Naukri Agent
repository by a-kumars.

Original repository:
https://github.com/a-kumars/naukri-agent

CareerPilot AI introduces a new multi-agent
architecture and career automation workflow.
