import os, subprocess, sys
from pathlib import Path
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app import config  # noqa: E402  loads .env

TEST_URL = config.env('TEST_DATABASE_URL')
assert make_url(TEST_URL).database.endswith('_test'), 'tests must never run against a real database'
os.environ['DATABASE_URL'] = TEST_URL  # app.db and alembic use the test database


@pytest.fixture(scope='session')
def imported():
    u = make_url(TEST_URL)
    with create_engine(u.set(database=None)).connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS {u.database}'))
        c.execute(text(f'CREATE DATABASE {u.database} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'))
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=BACKEND, check=True, env=dict(os.environ, ALEMBIC_URL=TEST_URL))
    from app import importer
    return importer.run_import(TEST_URL, config.env('SOURCE_DATABASE_URL'))
