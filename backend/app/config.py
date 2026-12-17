"""Settings come from the environment / ../.env only. No secrets in code."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / '.env')


def env(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f'{name} is not set (see .env.example)')
    return v


DATABASE_URL = os.environ.get('DATABASE_URL', '')
BACKUP_DIR = ROOT / os.environ.get('BACKUP_DIR', 'backups')

# Stage 2: secure defaults; dev must opt out explicitly.
COOKIE_SECURE = os.environ.get('COOKIE_SECURE', 'true').lower() != 'false'
ALLOWED_ORIGINS = {o.strip() for o in os.environ.get('ALLOWED_ORIGINS', '').split(',') if o.strip()}
DEV_MODE = os.environ.get('DEV_MODE', 'false').lower() == 'true'
