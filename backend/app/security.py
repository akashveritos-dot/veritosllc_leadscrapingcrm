"""Passwords, tokens, roles and the login rate limiter. No I/O here except the in-memory limiter."""
import hashlib, secrets, threading, time
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ph = PasswordHasher()  # argon2id with library defaults
DUMMY_HASH = ph.hash(secrets.token_urlsafe(16))  # verified against for unknown users: same timing

MIN_LEN, MAX_LEN = 12, 256
COMMON = {'password1234', 'password12345', '123456789012', 'qwertyuiop12', 'iloveyou1234', 'welcome12345', 'letmein12345',
          'administrator', 'passwordpassword', 'changeme1234', 'veritos12345', 'veritosllc123', 'admin1234567', '111111111111',
          'abcdefghijkl', 'qwerty123456', 'florida12345', 'p@ssw0rd1234', 'trustno1trustno1', 'sunshine1234'}

ROLES = ('admin', 'manager', 'sales', 'viewer')
PERMISSIONS = {
    'leads.read': ROLES, 'leads.write': ('admin', 'manager', 'sales'), 'leads.assign': ('admin', 'manager'),
    'emails.approve_send': ('admin', 'manager'), 'import.read': ('admin', 'manager'), 'audit.read': ('admin', 'manager'),
    'users.manage': ('admin',), 'settings.manage': ('admin',),
    'ai.use': ('admin', 'manager', 'sales'), 'prospects.run': ('admin', 'manager'), 'export.data': ('admin', 'manager'),
}


def permissions_for(role: str) -> list[str]:
    return sorted(p for p, roles in PERMISSIONS.items() if role in roles)


def policy_error(password: str, email: str = '', current: str | None = None) -> str | None:
    """Returns a reason code, or None if the password is acceptable (NIST 800-63B style: length, not common)."""
    if len(password) < MIN_LEN:
        return 'too_short'
    if len(password) > MAX_LEN:
        return 'too_long'
    if email and password.strip().lower() == email.strip().lower():
        return 'same_as_email'
    if password.lower() in COMMON or len(set(password)) < 4:
        return 'common'
    if current is not None and password == current:
        return 'same_as_current'
    return None


def hash_password(p: str) -> str:
    return ph.hash(p)


def verify_password(hashed: str | None, p: str) -> bool:
    try:
        return ph.verify(hashed or DUMMY_HASH, p) and hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    return ph.check_needs_rehash(hashed)


def new_token() -> tuple[str, str]:
    """(token for the cookie, sha256 stored in the database)."""
    t = secrets.token_urlsafe(32)
    return t, sha256(t)


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def temporary_password() -> str:
    return secrets.token_urlsafe(12)  # 16 chars, ~96 bits


class IpLimiter:
    """Failed logins per client IP in a sliding window.
    ponytail: in-memory, per process. With --reload or several workers each keeps its own count;
    move to a DB table if the API runs as more than one process."""

    def __init__(self, limit=20, window=900):
        self.limit, self.window, self.hits, self.lock = limit, window, {}, threading.Lock()

    def _prune(self, now):
        for ip in [ip for ip, ts in self.hits.items() if not ts or ts[-1] < now - self.window]:
            del self.hits[ip]

    def blocked(self, ip: str) -> bool:
        now = time.monotonic()
        with self.lock:
            self._prune(now)
            return len([t for t in self.hits.get(ip, []) if t >= now - self.window]) >= self.limit

    def fail(self, ip: str):
        with self.lock:
            self.hits.setdefault(ip, []).append(time.monotonic())

    def reset(self):
        with self.lock:
            self.hits.clear()


ip_limiter = IpLimiter()
