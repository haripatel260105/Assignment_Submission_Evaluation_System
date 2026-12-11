
import os
from dotenv import load_dotenv

# Load local environment variables
load_dotenv()


class Config:

    # Flask settings
    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "development-secret-key"
    )

    DEBUG = os.getenv("DEBUG", "False").lower() == "true"

    # Database settings
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv(
        "DB_NAME",
        "assignment_submission_system"
    )

    # Database SSL settings
    DB_SSL = os.getenv("DB_SSL", "False").lower() == "true"

    # File upload settings
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))

    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

    MAX_CONTENT_LENGTH = 50 * 1024 * 1024

    ALLOWED_EXTENSIONS = {
        "pdf",
        "doc",
        "docx",
        "zip",
        "txt",
        "jpg",
        "jpeg",
        "png"
    }
