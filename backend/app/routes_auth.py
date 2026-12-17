from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session
from . import security
from .auth import (COOKIE, Ctx, audit, audit_now, check_origin, clear_cookie, current, get_db, new_session, revoke_all, safe_email,
                   set_cookie, user_out)
from .models import User, UserSession, utcnow

router = APIRouter(prefix='/api/auth')
MAX_FAILS, LOCK = 5, timedelta(minutes=15)


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=security.MAX_LEN)


class ChangeIn(BaseModel):
    current_password: str = Field(max_length=security.MAX_LEN)
    new_password: str = Field(max_length=security.MAX_LEN + 1)  # +1 so the policy can answer too_long


def record_failure(request: Request, user: User | None, email: str):
    """Own transactions: survives the 401. Atomic counter. Attempts on a locked account do not extend the lock."""
    security.ip_limiter.fail(request.client.host if request.client else '?')
    audit_now(request, user.id if user else None, 'auth.login_failed', entity_type='user', entity_id=user.id if user else None,
              after={'email': safe_email(email)})
    if not user or not user.is_active or (user.locked_until and user.locked_until > utcnow()):
        return
    from . import db
    with db.Session() as s, s.begin():
        s.execute(update(User).where(User.id == user.id).values(failed_logins=User.failed_logins + 1))
        n = s.get(User, user.id).failed_logins
        if n >= MAX_FAILS:
            s.execute(update(User).where(User.id == user.id).values(failed_logins=0, locked_until=utcnow() + LOCK))
            audit(s, request, user.id, 'auth.locked', 'user', user.id, after={'locked_minutes': 15})


@router.post('/login')
def login(body: LoginIn, request: Request, response: Response, s: Session = Depends(get_db)):
    check_origin(request)
    ip = request.client.host if request.client else '?'
    if security.ip_limiter.blocked(ip):
        raise HTTPException(429, 'too_many_attempts')
    email = body.email.strip().lower()
    old = request.cookies.get(COOKIE)  # never reuse a presented session (fixation)
    if old:
        s.query(UserSession).filter(UserSession.token_sha256 == security.sha256(old)).update({'revoked_at': utcnow()})
    user = s.query(User).filter(User.email == email).first()
    now = utcnow()
    usable = user is not None and user.is_active and not (user.locked_until and user.locked_until > now)
    ok = security.verify_password(user.password_hash if usable else None, body.password)  # dummy hash keeps timing equal
    if not ok:
        s.commit()
        record_failure(request, user, email)
        raise HTTPException(401, 'invalid_credentials')
    s.query(UserSession).filter(UserSession.user_id == user.id, UserSession.expires_at < now).delete()
    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
    if security.needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(body.password)
    token, us = new_session(s, request, user)
    audit(s, request, user.id, 'auth.login_success', 'user', user.id)
    s.commit()
    set_cookie(response, token)
    return {'user': user_out(user), 'csrf_token': us.csrf_token}


@router.post('/logout', status_code=204)
def logout(request: Request, response: Response, ctx: Ctx = Depends(current), s: Session = Depends(get_db)):
    ctx.session.revoked_at = utcnow()
    audit(s, request, ctx.user.id, 'auth.logout', 'user', ctx.user.id)
    s.commit()
    clear_cookie(response)
    response.status_code = 204
    return response


@router.get('/me')
def me(ctx: Ctx = Depends(current)):
    return {'user': user_out(ctx.user), 'csrf_token': ctx.session.csrf_token}


@router.post('/change-password')
def change_password(body: ChangeIn, request: Request, response: Response, ctx: Ctx = Depends(current), s: Session = Depends(get_db)):
    user = ctx.user
    if not security.verify_password(user.password_hash, body.current_password):
        s.commit()
        record_failure(request, user, user.email)  # not an unthrottled guessing oracle
        raise HTTPException(401, 'invalid_credentials')
    reason = security.policy_error(body.new_password, user.email, body.current_password)
    if reason:
        raise HTTPException(422, f'password_policy:{reason}')
    user.password_hash, user.must_change_password = security.hash_password(body.new_password), False
    revoke_all(s, user.id)
    token, us = new_session(s, request, user)
    audit(s, request, user.id, 'auth.password_changed', 'user', user.id)
    s.commit()
    set_cookie(response, token)
    return {'user': user_out(user), 'csrf_token': us.csrf_token}
