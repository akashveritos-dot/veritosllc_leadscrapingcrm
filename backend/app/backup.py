"""mysqldump backups with a SHA-256 file. Credentials come from the database URL in .env."""
import hashlib, os, subprocess, time
from sqlalchemy.engine import make_url
from . import config


def dump(url: str, label: str) -> str:
    u = make_url(url)
    config.BACKUP_DIR.mkdir(exist_ok=True)
    out = config.BACKUP_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}_{label}_{u.database}.sql"
    cmd = [config.env('MYSQLDUMP'), '-h', u.host, '-P', str(u.port), '-u', u.username,
           '--single-transaction', '--routines', '--triggers', '--default-character-set=utf8mb4', '--result-file', str(out), u.database]
    envp = dict(os.environ, MYSQL_PWD=u.password or '')  # password never on the command line
    subprocess.run(cmd, check=True, env=envp, capture_output=True)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_suffix('.sha256').write_text(f'{digest}  {out.name}\n', newline='\n')
    return str(out)
