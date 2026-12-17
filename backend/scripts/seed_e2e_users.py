"""Test-only: (re)creates e2e users in the TEST database. Refuses any database not ending in _test.
The password comes from the E2E_PASSWORD environment variable (generated per run by Playwright)."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app import config, security

url = config.env('TEST_DATABASE_URL')
assert make_url(url).database.endswith('_test'), 'e2e seeding is only allowed on a *_test database'
pw = os.environ['E2E_PASSWORD']
with create_engine(url).begin() as c:
    for role in ('admin', 'sales'):
        email = f'e2e.{role}@test.local'
        c.execute(text('INSERT INTO users (email,name,password_hash,role,is_active,must_change_password,failed_logins,created_at,updated_at) '
                       'VALUES (:e,:n,:h,:r,1,0,0,UTC_TIMESTAMP(),UTC_TIMESTAMP()) ON DUPLICATE KEY UPDATE password_hash=:h, role=:r, '
                       'is_active=1, must_change_password=0, failed_logins=0, locked_until=NULL'),
                  {'e': email, 'n': f'E2E {role.title()}', 'h': security.hash_password(pw), 'r': role})
print('e2e users ready')
