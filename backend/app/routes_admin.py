import json
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from . import security
from .auth import Ctx, audit, get_db, require, revoke_all, snapshot
from .models import AuditLog, User

router = APIRouter(prefix='/api')
Role = Literal['admin', 'manager', 'sales', 'viewer']
iso = lambda d: d.isoformat(timespec='seconds') + 'Z' if d else None


def user_row(u: User) -> dict:
    return {'id': u.id, 'email': u.email, 'name': u.name, 'role': u.role, 'is_active': u.is_active, 'must_change_password': u.must_change_password,
            'locked_until': iso(u.locked_until), 'last_login_at': iso(u.last_login_at), 'created_at': iso(u.created_at)}


class UserIn(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
    name: str = Field(min_length=1, max_length=200)
    role: Role


class UserPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    role: Role | None = None
    is_active: bool | None = None
    unlock: bool | None = None


@router.get('/users')
def list_users(ctx: Ctx = Depends(require('users.manage')), s: Session = Depends(get_db)):
    return [user_row(u) for u in s.query(User).order_by(User.name)]


@router.post('/users', status_code=201)
def create_user(body: UserIn, request: Request, response: Response, ctx: Ctx = Depends(require('users.manage')), s: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if s.query(User).filter(User.email == email).first():
        raise HTTPException(409, 'email_taken')
    temp = security.temporary_password()
    u = User(email=email, name=body.name.strip(), role=body.role, password_hash=security.hash_password(temp), must_change_password=True)
    s.add(u)
    s.flush()
    audit(s, request, ctx.user.id, 'user.created', 'user', u.id, after=snapshot(u))
    s.commit()
    response.headers['Cache-Control'] = 'no-store'
    return {'user': user_row(u), 'temporary_password': temp}


@router.patch('/users/{user_id}')
def update_user(user_id: int, body: UserPatch, request: Request, ctx: Ctx = Depends(require('users.manage')), s: Session = Depends(get_db)):
    # Lock every active admin row, then the target: two admins demoting each other are serialised (no zero-admin race).
    # Locking reads see the latest committed rows; a plain COUNT would read the transaction's older snapshot (REPEATABLE READ).
    active_admins = s.query(User.id).filter(User.role == 'admin', User.is_active.is_(True)).with_for_update().all()
    u = s.query(User).filter(User.id == user_id).with_for_update().first()
    if not u:
        raise HTTPException(404, 'not_found')
    before = snapshot(u)
    demote = (body.role is not None and body.role != u.role) or body.is_active is False
    if u.id == ctx.user.id and demote:
        raise HTTPException(409, 'cannot_modify_self')
    if u.role == 'admin' and u.is_active and demote:
        if len(active_admins) <= 1:
            raise HTTPException(409, 'last_admin')
    if body.name is not None:
        u.name = body.name.strip()
    if body.role is not None:
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
        if not body.is_active:
            revoke_all(s, u.id)
    if body.unlock:
        u.locked_until, u.failed_logins = None, 0
    s.flush()
    audit(s, request, ctx.user.id, 'user.updated', 'user', u.id, before=before, after=snapshot(u))
    s.commit()
    return user_row(u)


@router.post('/users/{user_id}/reset-password')
def reset_password(user_id: int, request: Request, response: Response, ctx: Ctx = Depends(require('users.manage')), s: Session = Depends(get_db)):
    u = s.get(User, user_id)
    if not u:
        raise HTTPException(404, 'not_found')
    temp = security.temporary_password()
    u.password_hash, u.must_change_password, u.locked_until, u.failed_logins = security.hash_password(temp), True, None, 0
    revoke_all(s, u.id)
    audit(s, request, ctx.user.id, 'user.password_reset', 'user', u.id)
    s.commit()
    response.headers['Cache-Control'] = 'no-store'
    return {'temporary_password': temp}


@router.get('/audit')
def audit_log(ctx: Ctx = Depends(require('audit.read')), s: Session = Depends(get_db), action: str | None = Query(None, max_length=60),
              user_id: int | None = None, entity_type: str | None = Query(None, max_length=40), date_from: datetime | None = Query(None, alias='from'),
              date_to: datetime | None = Query(None, alias='to'), page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    q = s.query(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id)
    if action:
        term = action.replace('\\', '').replace('%', '').replace('_', '\\_')
        q = q.filter(AuditLog.action.like(f'%{term}%'))
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type)
    utc = lambda d: d if d.tzinfo is None else d.astimezone(timezone.utc).replace(tzinfo=None)  # naive input = UTC
    if date_from:
        q = q.filter(AuditLog.at >= utc(date_from))
    if date_to:
        q = q.filter(AuditLog.at <= utc(date_to))
    total = q.count()
    rows = q.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    load = lambda t: json.loads(t) if t else None
    return {'items': [{'id': a.id, 'at': iso(a.at), 'user_id': a.user_id, 'user_email': e, 'action': a.action, 'entity_type': a.entity_type,
                       'entity_id': a.entity_id, 'before': load(a.before_json), 'after': load(a.after_json), 'ip': a.ip} for a, e in rows],
            'total': total, 'page': page, 'page_size': page_size}
