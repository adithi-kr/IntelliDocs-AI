import os
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

load_dotenv(os.path.join(BASE_DIR, ".env"))

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{os.path.join(BASE_DIR, 'intellidocs.db')}"
)

UPLOAD_DIR = os.getenv("UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))
DOWNLOAD_DIR = os.getenv("DOWNLOAD_DIR", os.path.join(BASE_DIR, "downloads"))

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Signs login tokens. Anyone who knows it can log in as any user, so there is
# no default: the app won't start without a private one.
SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY) < 32 or SECRET_KEY == "intellidocs_secret_key_change_me":
    raise RuntimeError(
        "Set a private SECRET_KEY (at least 32 characters) in backend/.env. Create one with: "
        "python -c \"import secrets; print('SECRET_KEY=' + secrets.token_hex(32))\""
    )
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720"))

FRONTEND_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://adithi-kr.github.io",  # GitHub Pages build of the frontend
] + [o.strip() for o in os.getenv("EXTRA_ORIGINS", "").split(",") if o.strip()]

MAX_UPLOAD_MB = 25

# How much AI each user can use per day, so one person can't spend it all
DAILY_LIMITS = {
    "study_packs": int(os.getenv("DAILY_STUDY_PACKS", "20")),
    "questions": int(os.getenv("DAILY_QUESTIONS", "100")),
}

# Decides when a new day starts for limits and revision
TIMEZONE = os.getenv("TIMEZONE", "Asia/Kolkata")

# Study packs written at the same time
JOB_WORKERS = int(os.getenv("JOB_WORKERS", "2"))
