"""Creates the first administrator. Run it yourself in a terminal: the password is typed at a hidden prompt
and never appears in code, logs, shell history or the audit log.
  python scripts/create_admin.py                 # refuses if an active admin already exists
  python scripts/create_admin.py --force         # add another admin anyway
  python scripts/create_admin.py --unlock EMAIL  # clear a lockout when no admin can log in"""
import getpass, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import db, security
from app.models import AuditLog, User


def cli_audit(s, action, u):
    s.add(AuditLog(user_id=None, action=action, entity_type='user', entity_id=str(u.id), user_agent='cli:create_admin.py',
                   after_json=json.dumps({'email': u.email, 'role': u.role})))


def main(argv):
    with db.Session() as s, s.begin():
        if '--unlock' in argv:
            email = argv[argv.index('--unlock') + 1].strip().lower()
            u = s.query(User).filter(User.email == email).first()
            if not u:
                sys.exit('No user with that email.')
            u.locked_until, u.failed_logins = None, 0
            cli_audit(s, 'user.unlocked_cli', u)
            print('Unlocked.')
            return
        if s.query(User).filter(User.role == 'admin', User.is_active.is_(True)).count() and '--force' not in argv:
            sys.exit('An active admin already exists. Use --force to add another.')
        email = input('Admin email: ').strip().lower()
        name = input('Full name: ').strip()
        if '@' not in email or not name:
            sys.exit('A valid email and a name are required.')
        if s.query(User).filter(User.email == email).first():
            sys.exit('That email is already used.')
        while True:
            pw = getpass.getpass('Password (12+ characters, hidden): ')
            reason = security.policy_error(pw, email)
            if reason:
                print(f'Not accepted: {reason.replace("_", " ")}. Try again.')
                continue
            if getpass.getpass('Repeat password: ') == pw:
                break
            print('The passwords did not match. Try again.')
        u = User(email=email, name=name, role='admin', password_hash=security.hash_password(pw), must_change_password=False)
        s.add(u)
        s.flush()
        cli_audit(s, 'user.created', u)
    print(f'Admin {email} created. Log in at http://localhost:5173')


if __name__ == '__main__':
    main(sys.argv[1:])
