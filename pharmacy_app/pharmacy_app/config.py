import os
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "pharmacy_db")
DB_USER = os.getenv("DB_USER", "pharmacy_app_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "AppSecurePassword2026!")

DATABASE_URL = f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

SFTP_ENABLED = os.getenv("SFTP_ENABLED", "False").lower() == "true"
SFTP_HOST = os.getenv("SFTP_HOST", "127.0.0.1")
SFTP_PORT = int(os.getenv("SFTP_PORT", "22"))
SFTP_USER = os.getenv("SFTP_USER", "ubuntu")
SFTP_PASSWORD = os.getenv("SFTP_PASSWORD", "")
SFTP_REMOTE_DIR = os.getenv("SFTP_REMOTE_DIR", "/tmp/pharmacy_backups")
