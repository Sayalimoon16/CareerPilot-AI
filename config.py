
"""
Configuration file for Naukri AI Agent
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Project root directory
BASE_DIR = Path(__file__).resolve().parent

# Job search keywords
JOB_KEYWORDS = [
    "AI Engineer",
    "AI Automation Developer",
    "AI ML Engineer",
    "Generative AI Engineer",
    "Agentic AI Engineer",
    "Machine Learning Engineer",
    "Python Developer",
    "Computer Vision Engineer",
    "AI ML Intern",
    "Data Scientist"
]

# Preferred job locations
JOB_LOCATIONS = [
    "Hyderabad",
    "Nagpur",
    "Pune",
    "Bangalore",
    "Remote"
]

# Preferred experience
MIN_EXPERIENCE = 0
MAX_EXPERIENCE = 2

# Browser settings
HEADLESS_MODE = (
    os.getenv("GITHUB_ACTIONS", "").lower() == "true"
)

BROWSER_TYPE = "chromium"

# Naukri URLs
NAUKRI_BASE_URL = "https://www.naukri.com"

NAUKRI_LOGIN_URL = (
    "https://www.naukri.com/nlogin/login"
)

NAUKRI_PROFILE_URL = (
    "https://www.naukri.com/mnjuser/profile"
)

# Timeouts
PAGE_LOAD_TIMEOUT = 30
ELEMENT_WAIT_TIMEOUT = 10

# Data file paths
JOBS_CSV_PATH = str(BASE_DIR / "data" / "jobs.csv")

LOG_FILE_PATH = str(BASE_DIR / "logs" / "agent.log")

RESUME_FILE_PATH = str(
    BASE_DIR / "resume" / "Sayali_Moon_Resume.pdf"
)

# AI configuration
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

LLM_MODEL = os.getenv(
    "LLM_MODEL",
    "openai/gpt-oss-20b"
)

# Safety configuration
DRY_RUN = True
AUTO_APPLY = False
AUTO_UPDATE_PROFILE = False

# Logging settings
LOG_LEVEL = "INFO"

LOG_FORMAT = (
    "%(asctime)s - %(name)s - "
    "%(levelname)s - %(message)s"
)
