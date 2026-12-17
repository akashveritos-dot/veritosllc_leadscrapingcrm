"""Request authentication, CSRF/origin checks, permission guards and audit helpers.
Rules (docs/STAGE2_DESIGN.md): server-side sessions, synchronizer CSRF token, role read live from users,
failure audits committed in their own transaction."""
import hmac, json
from dataclasses import dataclass
from datetime import timedelta
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from . import config, db, security
from .models import AuditLog, User, UserSession, utcnow

COOKIE = 'veritos_session'
IDLE, ABSOLUTE, TOUCH = timedelta(hours=12), timedelta(days=7), timedelta(minutes=1)
UNSAFE = {'POST', 'PUT', 'PATCH', 'DELETE'}
CHANGE_ALLOWED = {'/api/auth/me', '/api/auth/change-password', '/api/auth/logout'}
USER_FIELDS = ('id', 'email', 'name', 'role', 'is_active', 'must_change_password', 'locked_until')


def get_db():
    with db.Session() as s:
        yield s


def snapshot(u: User) -> dict:
    """Allowlist only: never hashes, tokens or passwords."""
    return {f: (getattr(u, f).isoformat() + 'Z' if f == 'locked_until' and getattr(u, f) else getattr(u, f)) for f in USER_FIELDS}


def safe_email(user) -> str:
    # Only a matched account's stored email is ever logged: free text typed into the email box (e.g. a password) never is.
    return user.email if user else '(no matching account)'


def audit(s: Session, request: Request, user_id, action, entity_type=None, entity_id=None, before=None, after=None):
    s.add(AuditLog(user_id=user_id, action=action, entity_type=entity_type, entity_id=None if entity_id is None else str(entity_id),
                   before_json=json.dumps(before, default=str) if before is not None else None,
                   after_json=json.dumps(after, default=str) if after is not None else None,
                   ip=request.client.host if request.client else None, user_agent=(request.headers.get('user-agent') or '')[:255],
                   request_id=getattr(request.state, 'request_id', None)))


def audit_now(request: Request, user_id, action, **kw):
    """Own transaction, so the record survives the error response that follows."""
    with db.Session() as s, s.begin():
        audit(s, request, user_id, action, **kw)


def user_out(u: User) -> dict:
    return {'id': u.id, 'email': u.email, 'name': u.name, 'role': u.role, 'must_change_password': u.must_change_password,
            'permissions': security.permissions_for(u.role)}


def set_cookie(response, token: str):
    response.set_cookie(COOKIE, token, max_age=int(ABSOLUTE.total_seconds()), httponly=True, samesite='lax',
                        secure=config.COOKIE_SECURE, path='/')


def clear_cookie(response):
    response.delete_cookie(COOKIE, httponly=True, samesite='lax', secure=config.COOKIE_SECURE, path='/')


def new_session(s: Session, request: Request, user: User) -> tuple[str, UserSession]:
    token, digest = security.new_token()
    now = utcnow()
    us = UserSession(user_id=user.id, token_sha256=digest, csrf_token=security.new_token()[0], created_at=now, last_seen_at=now,
                     expires_at=now + ABSOLUTE, ip=request.client.host if request.client else None,
                     user_agent=(request.headers.get('user-agent') or '')[:255])
    s.add(us)
    return token, us


def revoke_all(s: Session, user_id: int):
    s.query(UserSession).filter(UserSession.user_id == user_id, UserSession.revoked_at.is_(None)).update({'revoked_at': utcnow()})


def check_origin(request: Request):
    """Unsafe requests from a browser carry Origin; it must be ours. Fails closed when ALLOWED_ORIGINS is empty."""
    o = request.headers.get('origin')
    if request.method in UNSAFE and o is not None and o not in config.ALLOWED_ORIGINS:
        raise HTTPException(403, 'origin_rejected')


@dataclass
class Ctx:
    user: User
    session: UserSession


def current(request: Request, s: Session = Depends(get_db)) -> Ctx:
    token = request.cookies.get(COOKIE)
    row = s.query(UserSession, User).join(User, User.id == UserSession.user_id).filter(
        UserSession.token_sha256 == security.sha256(token)).first() if token else None
    now = utcnow()
    if not row:
        raise HTTPException(401, 'not_authenticated')
    us, user = row
    if us.revoked_at or now >= us.expires_at or now - us.last_seen_at >= IDLE or not user.is_active:
        raise HTTPException(401, 'not_authenticated')
    if request.method in UNSAFE:
        check_origin(request)
        if not hmac.compare_digest(request.headers.get('x-csrf-token', ''), us.csrf_token):
            raise HTTPException(403, 'csrf_failed')
    if user.must_change_password and request.url.path not in CHANGE_ALLOWED:
        raise HTTPException(403, 'password_change_required')
    if now - us.last_seen_at >= TOUCH:  # validated first, then refreshed
        us.last_seen_at = now
        s.commit()
    return Ctx(user, us)


def require(permission: str):
    def guard(request: Request, ctx: Ctx = Depends(current)) -> Ctx:
        if permission not in security.permissions_for(ctx.user.role):
            audit_now(request, ctx.user.id, 'permission.denied', entity_type='permission', entity_id=permission,
                      after={'path': request.url.path, 'method': request.method})
            raise HTTPException(403, 'forbidden')
        return ctx
    return guard
