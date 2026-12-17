"""Creates (or rotates) the restricted MariaDB user the API runs as, and writes its URL into ../.env.
Run with the owner account (MIGRATION_DATABASE_URL). Re-run after every migration that adds tables.
The generated password goes only into .env; it is never printed.
  python scripts/create_db_app_user.py            # create or update grants
  python scripts/create_db_app_user.py --rotate   # new password"""
import re, secrets, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app import config

USER = 'veritos_app'
HOSTS = ('localhost', '127.0.0.1')
# Stage 1 import tables are read-only for the app: new CRM data goes in separate tables, never over imported values.
STAGE1 = ('imported_leads', 'import_runs', 'sources', 'companies', 'contacts', 'discoveries', 'field_provenance', 'leads', 'emails')
LIMITED = {'audit_log': 'SELECT, INSERT', 'lead_notes': 'SELECT, INSERT', 'alembic_version': 'SELECT', **{t: 'SELECT' for t in STAGE1}}
FULL = 'SELECT, INSERT, UPDATE, DELETE'

owner = make_url(config.env('MIGRATION_DATABASE_URL'))
dbname = owner.database
env_path = config.ROOT / '.env'
env = env_path.read_text(encoding='utf-8')
have = re.search(rf'^DATABASE_URL=mysql\+pymysql://{USER}:([^@]*)@', env, re.M)
rotate = '--rotate' in sys.argv or not have
pw = secrets.token_urlsafe(24) if rotate else None

with create_engine(owner).begin() as c:
    tables = [r[0] for r in c.execute(text('SELECT table_name FROM information_schema.tables WHERE table_schema=:d'), {'d': dbname})]
    for h in HOSTS:
        if pw:
            c.execute(text(f"CREATE USER IF NOT EXISTS '{USER}'@'{h}' IDENTIFIED BY :p"), {'p': pw})
            c.execute(text(f"ALTER USER '{USER}'@'{h}' IDENTIFIED BY :p"), {'p': pw})
        c.execute(text(f"REVOKE ALL PRIVILEGES, GRANT OPTION FROM '{USER}'@'{h}'"))
        for t in tables:
            c.execute(text(f"GRANT {LIMITED.get(t, FULL)} ON `{dbname}`.`{t}` TO '{USER}'@'{h}'"))
    c.execute(text('FLUSH PRIVILEGES'))

if pw:
    url = owner.set(username=USER, password=pw).render_as_string(hide_password=False)  # SQLAlchemy escapes the password
    line = f'DATABASE_URL={url}'
    env = re.sub(r'^DATABASE_URL=.*$', lambda m: line, env, flags=re.M) if re.search(r'^DATABASE_URL=', env, re.M) else env + '\n' + line + '\n'
    env_path.write_text(env, encoding='utf-8')
print(f"{USER}: grants set on {len(tables)} tables in {dbname}" + ('; password set and saved to .env' if pw else '; password unchanged'))
