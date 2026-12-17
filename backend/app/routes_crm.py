"""Stages 4, 5, 8, 9: scoring settings, tasks, pipeline, communications, CSV export, dashboard (docs/STAGE4_10_DESIGN.md)."""
import csv, io, json
from datetime import datetime, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from . import scoring
from .auth import Ctx, audit, get_db, require
from .models import (AuditLog, Communication, Company, Contact, Draft, Lead, LeadScore, LeadState, Prospect, Task, User, utcnow)
from .routes_leads import (STATUSES, Filters, can_assign, can_edit, filtered, forbidden, get_lead, industry_group, iso, ordered, rows_for,
                           status_col)

router = APIRouter(prefix='/api')
udict = lambda u: {'id': u.id, 'name': u.name} if u else None
leaddict = lambda lead, c: {'id': lead.id, 'company': c.name}


# --- scoring (stage 4) ---------------------------------------------------------------------------------------------------
@router.get('/scoring')
def get_scoring(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    return {'weights': scoring.get_setting(s, 'scoring_weights', scoring.DEFAULTS['weights']),
            'priority_groups': scoring.get_setting(s, 'priority_groups', scoring.DEFAULTS['priority_groups']),
            'groups': scoring.ALL_GROUPS, 'scored': s.scalar(select(func.count()).select_from(LeadScore)),
            'total': s.scalar(select(func.count()).select_from(Lead))}


class ScoringIn(BaseModel):
    weights: dict[Literal['fit', 'size', 'contact', 'web', 'engagement'], int] | None = None
    priority_groups: list[str] | None = None
    model_config = {'extra': 'forbid'}


@router.patch('/scoring')
def patch_scoring(body: ScoringIn, request: Request, ctx: Ctx = Depends(require('settings.manage')), s: Session = Depends(get_db)):
    before = get_scoring(ctx, s)
    if body.weights is not None:
        w = body.weights
        if set(w) != set(scoring.AREAS) or any(v < 0 or v > 100 for v in w.values()) or sum(w.values()) != 100:
            raise HTTPException(422, 'weights_must_total_100')
        scoring.set_setting(s, 'scoring_weights', w, ctx.user.id)
    if body.priority_groups is not None:
        if any(g not in scoring.ALL_GROUPS for g in body.priority_groups):
            raise HTTPException(422, 'unknown_group')
        scoring.set_setting(s, 'priority_groups', body.priority_groups, ctx.user.id)
    s.flush()
    audit(s, request, ctx.user.id, 'settings.scoring_changed', 'settings', 'scoring',
          before={k: before[k] for k in ('weights', 'priority_groups')}, after=body.model_dump(exclude_none=True))
    s.commit()
    return get_scoring(ctx, s)


@router.post('/scoring/run')
def run_scoring(request: Request, ctx: Ctx = Depends(require('settings.manage')), s: Session = Depends(get_db)):
    n = scoring.score_leads(s)
    audit(s, request, ctx.user.id, 'scoring.run', 'settings', 'scoring', after={'scored': n})
    s.commit()
    return {'scored': n}


def score_out(row: LeadScore | None):
    return None if not row else {'score': row.score, 'strength': row.strength, 'breakdown': json.loads(row.breakdown_json),
                                 'scored_at': iso(row.scored_at)}


@router.get('/leads/{lead_id}/score')
def lead_score(lead_id: int, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    return {'crm_score': score_out(s.get(LeadScore, lead_id))}


@router.post('/leads/{lead_id}/score')
def rescore_lead(lead_id: int, request: Request, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    if not can_edit(ctx, s.get(LeadState, lead_id)):
        raise forbidden(request, ctx, lead_id)
    scoring.score_leads(s, [lead_id])
    s.commit()
    return {'crm_score': score_out(s.get(LeadScore, lead_id))}


# --- tasks (stage 5) -----------------------------------------------------------------------------------------------------
KINDS = Literal['follow_up', 'call', 'meeting', 'todo']


def task_out(s: Session, t: Task) -> dict:
    lead = s.get(Lead, t.lead_id)
    return {'id': t.id, 'lead': leaddict(lead, s.get(Company, lead.company_id)), 'title': t.title, 'kind': t.kind, 'due_at': iso(t.due_at),
            'done_at': iso(t.done_at), 'assigned_to': udict(s.get(User, t.assigned_to) if t.assigned_to else None),
            'created_by': udict(s.get(User, t.created_by))}


def day_end(now: datetime) -> datetime:
    return datetime(now.year, now.month, now.day) + timedelta(days=1)


def task_counts(s: Session, mine_id: int | None, lead_id: int | None = None) -> dict:
    now = utcnow()
    q = select(func.count()).select_from(Task).where(Task.done_at.is_(None))
    if mine_id:
        q = q.where(Task.assigned_to == mine_id)
    if lead_id:
        q = q.where(Task.lead_id == lead_id)
    c = lambda *w: s.scalar(q.where(*w))
    return {'overdue': c(Task.due_at < now), 'today': c(Task.due_at >= now, Task.due_at < day_end(now)),
            'week': c(Task.due_at < now + timedelta(days=7)), 'open': c()}


@router.get('/tasks')
def list_tasks(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db),
               due: Literal['overdue', 'today', 'week', 'open', 'done'] = 'open', mine: bool = False, lead_id: int | None = None):
    now = utcnow()
    q = select(Task)
    q = q.where(Task.done_at.isnot(None)) if due == 'done' else q.where(Task.done_at.is_(None))
    if due == 'overdue':
        q = q.where(Task.due_at < now)
    elif due == 'today':
        q = q.where(Task.due_at >= now, Task.due_at < day_end(now))
    elif due == 'week':
        q = q.where(Task.due_at < now + timedelta(days=7))
    if mine:
        q = q.where(Task.assigned_to == ctx.user.id)
    if lead_id:
        q = q.where(Task.lead_id == lead_id)
    rows = s.scalars(q.order_by(Task.done_at.desc() if due == 'done' else Task.due_at, Task.id).limit(300)).all()
    return {'items': [task_out(s, t) for t in rows], 'counts': task_counts(s, ctx.user.id if mine else None, lead_id)}


class TaskIn(BaseModel):
    lead_id: int
    title: str = Field(min_length=1, max_length=300)
    kind: KINDS = 'follow_up'
    due_at: datetime
    assigned_to: int | None = None


def naive_utc(d: datetime) -> datetime:
    from datetime import timezone
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


@router.post('/tasks', status_code=201)
def create_task(body: TaskIn, request: Request, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, body.lead_id)
    if not can_edit(ctx, s.get(LeadState, body.lead_id)):
        raise forbidden(request, ctx, body.lead_id)
    who = body.assigned_to or ctx.user.id
    if who != ctx.user.id:
        target = s.get(User, who)
        if not can_assign(ctx) or not target or not target.is_active or target.role not in ('admin', 'manager', 'sales'):
            raise HTTPException(403 if not can_assign(ctx) else 422, 'forbidden' if not can_assign(ctx) else 'invalid_assignee')
    t = Task(lead_id=body.lead_id, title=body.title.strip(), kind=body.kind, due_at=naive_utc(body.due_at), assigned_to=who, created_by=ctx.user.id)
    s.add(t)
    s.flush()
    audit(s, request, ctx.user.id, 'lead.task_created', 'lead', body.lead_id, after={'task_id': t.id, 'kind': t.kind, 'due_at': iso(t.due_at)})
    s.commit()
    return task_out(s, t)


class TaskPatch(BaseModel):
    done: bool | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    due_at: datetime | None = None
    kind: KINDS | None = None
    model_config = {'extra': 'forbid'}


@router.patch('/tasks/{task_id}')
def patch_task(task_id: int, body: TaskPatch, request: Request, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    t = s.scalars(select(Task).where(Task.id == task_id).with_for_update()).first()
    if not t:
        raise HTTPException(404, 'not_found')
    own = ctx.user.id in (t.assigned_to, t.created_by)
    if ctx.user.role == 'viewer' or (ctx.user.role == 'sales' and not own):
        raise forbidden(request, ctx, t.lead_id)
    if body.done is not None and (body.done != bool(t.done_at)):
        t.done_at = utcnow() if body.done else None
        audit(s, request, ctx.user.id, 'lead.task_done' if body.done else 'lead.task_reopened', 'lead', t.lead_id, after={'task_id': t.id})
    if body.title is not None:
        t.title = body.title.strip()
    if body.due_at is not None:
        t.due_at = naive_utc(body.due_at)
    if body.kind is not None:
        t.kind = body.kind
    s.commit()
    return task_out(s, t)


# --- pipeline (stage 5) --------------------------------------------------------------------------------------------------
@router.get('/pipeline')
def pipeline(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db), mine: bool = False,
             per_stage: int = Query(20, ge=1, le=100)):
    mine_clause = (LeadState.assigned_to == ctx.user.id,) if mine else ()
    counts = dict(s.execute(select(status_col, func.count()).select_from(Lead).outerjoin(LeadState, LeadState.lead_id == Lead.id)
                            .where(*mine_clause).group_by(status_col)).all())
    due = dict(s.execute(select(Task.lead_id, func.min(Task.due_at)).where(Task.done_at.is_(None)).group_by(Task.lead_id)).all())
    stages = []
    for st in STATUSES:
        ids = [i for (i,) in s.execute(select(Lead.id).outerjoin(LeadState, LeadState.lead_id == Lead.id)
                                       .where(status_col == st, *mine_clause).order_by(Lead.score.desc(), Lead.id).limit(per_stage))]
        items = [{'id': r['id'], 'company': r['company'], 'score': r['score'], 'strength': r['strength'], 'city': r['city'],
                  'assigned_to': r['assigned_to'], 'next_task_due': iso(due.get(r['id']))} for r in rows_for(s, ids)]
        stages.append({'status': st, 'count': counts.get(st, 0), 'items': items})
    return {'stages': stages}


# --- communications (stage 5) --------------------------------------------------------------------------------------------
class CommIn(BaseModel):
    kind: Literal['email', 'call', 'meeting', 'reply', 'note']
    direction: Literal['out', 'in']
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=5000)
    at: datetime | None = None


def comm_out(s: Session, c: Communication) -> dict:
    return {'id': c.id, 'kind': c.kind, 'direction': c.direction, 'subject': c.subject, 'body': c.body, 'at': iso(c.at),
            'user': udict(s.get(User, c.user_id))}


@router.get('/leads/{lead_id}/communications')
def list_comms(lead_id: int, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    return [comm_out(s, c) for c in s.scalars(select(Communication).where(Communication.lead_id == lead_id).order_by(Communication.at.desc(), Communication.id.desc()))]


@router.post('/leads/{lead_id}/communications', status_code=201)
def add_comm(lead_id: int, body: CommIn, request: Request, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    if not can_edit(ctx, s.get(LeadState, lead_id)):
        raise forbidden(request, ctx, lead_id)
    c = Communication(lead_id=lead_id, kind=body.kind, direction=body.direction, subject=body.subject, body=body.body,
                      at=naive_utc(body.at) if body.at else utcnow(), user_id=ctx.user.id)
    s.add(c)
    s.flush()
    audit(s, request, ctx.user.id, 'lead.communication_added', 'lead', lead_id, after={'communication_id': c.id, 'kind': c.kind, 'direction': c.direction})
    s.commit()
    return comm_out(s, c)


# --- CSV export (stage 8) ------------------------------------------------------------------------------------------------
def csv_cell(v):
    """Spreadsheet formula injection guard: text starting with = + - @ tab or CR is prefixed with an apostrophe."""
    v = '' if v is None else str(v)
    return "'" + v if v[:1] in ('=', '+', '-', '@', '\t', '\r') else v


@router.get('/export/leads.csv')
def export_csv(request: Request, ctx: Ctx = Depends(require('export.data')), s: Session = Depends(get_db), f: Filters = Depends(),
               sort: Literal['score', 'company', 'city', 'industry', 'first_found', 'status'] = 'score', dir: Literal['asc', 'desc'] = 'desc'):
    ids = [i for (i,) in s.execute(ordered(filtered(s, ctx, f), sort, dir).limit(5000))]
    rows = rows_for(s, ids)
    emails = {}
    for lid, em, st in s.execute(select(Lead.id, Contact.email, Contact.email_status).join(Contact, Contact.company_id == Lead.company_id)
                                 .where(Lead.id.in_(ids or [0]), Contact.email.isnot(None)).order_by(Contact.id)):
        emails.setdefault(lid, (em, st))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['Lead ID', 'Company', 'Industry', 'Industry group', 'City', 'Phone', 'Imported score', 'Strength', 'List', 'Status',
                'Assigned to', 'Contact name', 'Contact title', 'Email', 'Email status', 'Website found', 'First found (batch time)'])
    for r in rows:
        em = emails.get(r['id'])
        w.writerow([csv_cell(x) for x in (r['id'], r['company'], r['industry'], r['industry_group'], r['city'], r['phone'], r['score'],
                                           r['strength'], r['list_name'], r['status'], (r['assigned_to'] or {}).get('name'), r['contact_name'],
                                           r['contact_title'], em[0] if em else '', 'not verified' if em else '',
                                           'yes' if r['website_status'] == 'checked' else 'no', r['first_found_at'])])
    audit(s, request, ctx.user.id, 'export.csv', 'export', 'leads', after={'rows': len(rows), 'query': str(request.url.query)[:300]})
    s.commit()
    name = f"veritos-leads-{utcnow():%Y%m%d-%H%M}.csv"
    return StreamingResponse(iter(['\ufeff' + buf.getvalue()]), media_type='text/csv; charset=utf-8',
                             headers={'Content-Disposition': f'attachment; filename="{name}"'})


# --- dashboard (stage 9) -------------------------------------------------------------------------------------------------
@router.get('/dashboard')
def dashboard(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db), days: Literal[7, 30, 90] = 30):
    n = lambda q: s.scalar(q) or 0
    count_leads = lambda *w: n(select(func.count()).select_from(Lead).outerjoin(LeadState, LeadState.lead_id == Lead.id).where(*w))
    tc = task_counts(s, ctx.user.id)
    kpis = {'total_leads': count_leads(), 'very_strong': count_leads(Lead.strength == 'Very Strong'),
            'strong': count_leads(Lead.strength == 'Strong'), 'assigned': count_leads(LeadState.assigned_to.isnot(None)),
            'contacted': count_leads(LeadState.status == 'contacted'), 'qualified': count_leads(LeadState.status == 'qualified'),
            'tasks_overdue': tc['overdue'], 'tasks_today': tc['today'],
            'drafts': n(select(func.count()).select_from(Draft).where(Draft.status == 'draft')),
            'approved': n(select(func.count()).select_from(Draft).where(Draft.status == 'approved')),
            'prospects_new': n(select(func.count()).select_from(Prospect).where(Prospect.status == 'new'))}
    pairs = lambda rows: [{'label': a, 'count': b} for a, b in rows]
    by_strength = dict(s.execute(select(Lead.strength, func.count()).group_by(Lead.strength)).all())
    groups: dict[str, dict] = {}
    q = (select(Company.industry, func.count(), func.sum(case((Lead.strength.in_(['Strong', 'Very Strong']), 1), else_=0)),
                func.sum(case((status_col != 'new', 1), else_=0)))
         .select_from(Lead).join(Company, Company.id == Lead.company_id).outerjoin(LeadState, LeadState.lead_id == Lead.id).group_by(Company.industry))
    for ind, cnt, strong, contacted in s.execute(q):
        g = groups.setdefault(industry_group(ind), {'label': industry_group(ind), 'count': 0, 'strong': 0, 'contacted': 0})
        g['count'] += cnt; g['strong'] += int(strong or 0); g['contacted'] += int(contacted or 0)
    since = utcnow() - timedelta(days=days - 1)
    since = datetime(since.year, since.month, since.day)
    cols = {'lead.status_changed': 'status_changes', 'lead.note_added': 'notes', 'lead.communication_added': 'communications', 'lead.task_done': 'tasks_done'}
    series = {(datetime(since.year, since.month, since.day) + timedelta(days=i)).date().isoformat(): dict.fromkeys(cols.values(), 0) for i in range(days)}
    for d, a, c in s.execute(select(func.date(AuditLog.at), AuditLog.action, func.count()).where(AuditLog.at >= since, AuditLog.action.in_(list(cols)))
                             .group_by(func.date(AuditLog.at), AuditLog.action)):
        if str(d) in series:
            series[str(d)][cols[a]] = c
    recent_rows = s.scalars(select(AuditLog).where(AuditLog.action.like('lead.%'), AuditLog.entity_type == 'lead').order_by(AuditLog.id.desc()).limit(12)).all()
    lead_ids = [int(a.entity_id) for a in recent_rows]
    names = dict(s.execute(select(Lead.id, Company.name).join(Company, Company.id == Lead.company_id).where(Lead.id.in_(lead_ids or [0]))).all())
    my_tasks = s.scalars(select(Task).where(Task.assigned_to == ctx.user.id, Task.done_at.is_(None)).order_by(Task.due_at).limit(8)).all()
    return {'kpis': kpis,
            'by_strength': [{'label': k, 'count': by_strength[k]} for k in ('Very Strong', 'Strong', 'Moderate', 'Weak', 'Very Weak') if k in by_strength],
            'by_group': sorted(groups.values(), key=lambda g: -g['count']),
            'by_city': pairs(s.execute(select(Company.city, func.count()).where(Company.city.isnot(None)).group_by(Company.city)
                                       .order_by(func.count().desc()).limit(10)).all()),
            'by_status': [{'label': st, 'count': n(select(func.count()).select_from(Lead).outerjoin(LeadState, LeadState.lead_id == Lead.id).where(status_col == st))}
                          for st in STATUSES],
            'activity': [{'date': d, **v} for d, v in series.items()],
            'my_tasks': [task_out(s, t) for t in my_tasks],
            'recent': [{'at': iso(a.at), 'user': udict(s.get(User, a.user_id) if a.user_id else None), 'action': a.action,
                        'lead': {'id': int(a.entity_id), 'company': names.get(int(a.entity_id))}} for a in recent_rows]}
