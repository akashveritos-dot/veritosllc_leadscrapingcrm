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
