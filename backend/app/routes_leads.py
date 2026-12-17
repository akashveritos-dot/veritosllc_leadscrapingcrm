"""Stage 3: lead directory, profile, status, assignment, notes (docs/STAGE3_DESIGN.md).
Imported tables are only read. CRM work goes to lead_states / lead_notes, and every change is audited."""
import json, re
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, asc, desc, exists, func, or_, select, text
from sqlalchemy.orm import Session
from .auth import Ctx, audit, get_db, require
from .security import PERMISSIONS
from .models import (AuditLog, Company, Contact, Discovery, Email, FieldProvenance, Lead, LeadNote, LeadState, Source, User, utcnow)

router = APIRouter(prefix='/api/leads')
iso = lambda d: d.isoformat(timespec='seconds') + 'Z' if d else None
STATUSES = ('new', 'contacted', 'follow_up', 'qualified', 'not_interested', 'not_a_fit')
Status = Literal['new', 'contacted', 'follow_up', 'qualified', 'not_interested', 'not_a_fit']
STRENGTHS = ('Very Strong', 'Strong', 'Moderate', 'Weak', 'Very Weak')
WORKER_ROLES = ('admin', 'manager', 'sales')

# Industry groups: first match wins. Derived at read time; companies.industry is never changed.
NOT_CLEAR = 'Not clear yet'
GROUPS = (
    ('Hospitality, travel and consumer services', ('hospitality', 'restaurant', 'catering', 'travel', 'yacht', 'boat',
                                                  'preschool', 'vending', 'tinting', 'jewelry', 'appliance store')),
    ('Healthcare', ('health', 'dental', 'clinic', 'medical', 'hospital', 'chiropractic', 'orthodontic', 'dermatology', 'eye care',
                    'hearing', 'therapy', 'counseling', 'addiction', 'cosmetic surgery', 'pharmacy', 'veterinary', 'ultrasound')),
    ('Professional services', ('law firm', 'accounting', 'insurance', 'real estate', 'property management', 'title company', 'mortgage',
                               'financial', 'notary', 'engineering', 'surveying', 'executive search', 'adjuster', 'bail bond',
                               'virtual office', 'inspection')),
    ('Transportation and logistics', ('trucking', 'freight', 'logistics', 'moving', 'towing', 'transport', 'limousine', 'charter',
                                      'crane', 'railroad', 'railway', 'driving school', 'fulfillment', 'maritime', 'heavy haul')),
    ('Energy, waste and environmental', ('waste', 'recycling', 'septic', 'fuel', 'environmental', 'portable toilet', 'dumpster',
                                         'water', 'biohazard', 'grease trap', 'energy', 'gas')),
    ('Wholesale, distribution and manufacturing', ('distributor', 'wholesale', 'supplier', 'supply', 'manufactur', 'fabrication',
                                                   'equipment', 'furniture', 'timber', 'brewery', 'ice cream', 'tire', 'retail',
                                                   'store', 'jewelry', 'appliance', 'dealer', 'grower', 'farm', 'nursery')),
    ('Construction and trades', ('construction', 'concrete', 'roofing', 'paving', 'drilling', 'contractor', 'excavation', 'plumbing',
                                 'electrical', 'hvac', 'air conditioning', 'demolition', 'masonry', 'painting', 'fence', 'flooring',
                                 'window', 'glass', 'pool', 'enclosure', 'cabinet', 'garage door', 'restoration', 'locksmith',
                                 'landscaping', 'tree service', 'stump', 'irrigation', 'metal structures', 'building')),
)
OTHER = 'Other services'


def industry_group(industry: str | None) -> str:
    i = (industry or '').strip().lower()
    if not i or i == 'business':
        return NOT_CLEAR
    for group, words in GROUPS:
        if any(re.search(r'\b' + re.escape(w), i) for w in words):  # word-start match: 'tire' must not hit 'entirely'
            return group
    return OTHER


def safe_url(u: str | None) -> str | None:
    """Only http(s) links reach the browser (no javascript: or data: hrefs)."""
    return u if u and u.strip().lower().startswith(('http://', 'https://')) else None


def like(term: str) -> str:
    return '%' + term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def industries_in(s: Session, groups: list[str]) -> list[str]:
    return [i for (i,) in s.execute(select(Company.industry).distinct()) if industry_group(i) in groups]


status_col = func.coalesce(LeadState.status, 'new')
has_email = exists().where(Contact.company_id == Company.id, Contact.email.isnot(None))
has_owner = exists().where(Contact.company_id == Company.id, Contact.name.isnot(None))
SORTS = {'score': Lead.score, 'company': Company.name, 'city': Company.city, 'industry': Company.industry,
         'first_found': Lead.first_found_at, 'status': status_col}


class Filters:
    """Query-string filters shared by the lead list, the CSV export and the agent."""
    def __init__(self, q: str | None = Query(None, max_length=200), group: list[str] = Query([]), industry: list[str] = Query([]),
                 city: list[str] = Query([]), strength: list[str] = Query([]), status: list[str] = Query([]),
                 list: Literal['top600', 'overflow'] | None = Query(None), assigned: str | None = Query(None, pattern=r'^(me|none|\d+)$'),
                 email: Literal['has', 'none'] | None = None, website: Literal['checked', 'none_found'] | None = None,
                 owner: Literal['named', 'none'] | None = None, min_score: int | None = Query(None, ge=0, le=100),
                 max_score: int | None = Query(None, ge=0, le=100)):
        self.q, self.group, self.industry, self.city, self.strength, self.status = q, group, industry, city, strength, status
        self.list_, self.assigned, self.email, self.website, self.owner = list, assigned, email, website, owner
        self.min_score, self.max_score = min_score, max_score


def filtered(s: Session, ctx: Ctx, f: Filters):
    """SELECT lead ids matching the filters (joined to companies and lead_states)."""
    if any(len(v) > 100 for v in (f.group, f.industry, f.city, f.strength, f.status)):
        raise HTTPException(422, 'too_many_filter_values')
    base = select(Lead.id).join(Company, Company.id == Lead.company_id).outerjoin(LeadState, LeadState.lead_id == Lead.id)
    w = []
    if f.q and f.q.strip():
        t = like(f.q.strip())
        w.append(or_(Company.name.like(t), Company.city.like(t), Company.industry.like(t), Company.phone.like(t),
                     exists().where(Contact.company_id == Company.id, or_(Contact.name.like(t), Contact.email.like(t)))))
    if f.group:
        found = industries_in(s, f.group)
        match = Company.industry.in_([i for i in found if i is not None] or ['\0'])
        w.append(or_(match, Company.industry.is_(None)) if None in found else match)
    if f.industry:
        w.append(Company.industry.in_(f.industry))
    if f.city:
        w.append(Company.city.in_(f.city))
    if f.strength:
        w.append(Lead.strength.in_(f.strength))
    if f.status:
        w.append(status_col.in_(f.status))
    if f.list_:
        w.append(Lead.list_name == f.list_)
    if f.assigned == 'me':
        w.append(LeadState.assigned_to == ctx.user.id)
    elif f.assigned == 'none':
        w.append(LeadState.assigned_to.is_(None))
    elif f.assigned:
        w.append(LeadState.assigned_to == int(f.assigned))
    if f.email:
        w.append(has_email if f.email == 'has' else ~has_email)
    if f.website:
        w.append(Company.website_status == f.website)
    if f.owner:
        w.append(has_owner if f.owner == 'named' else ~has_owner)
    if f.min_score is not None:
        w.append(Lead.score >= f.min_score)
    if f.max_score is not None:
        w.append(Lead.score <= f.max_score)
    return base.where(and_(*w)) if w else base


def ordered(base, sort: str, dir: str):
    return base.order_by((desc if dir == 'desc' else asc)(SORTS[sort]), Lead.id)


@router.get('')
def list_leads(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db), f: Filters = Depends(),
               sort: Literal['score', 'company', 'city', 'industry', 'first_found', 'status'] = 'score',
               dir: Literal['asc', 'desc'] = 'desc', page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)):
    base = filtered(s, ctx, f)
    total = s.scalar(select(func.count()).select_from(base.subquery()))
    ids = [i for (i,) in s.execute(ordered(base, sort, dir).limit(page_size).offset((page - 1) * page_size))]
    return {'items': rows_for(s, ids), 'total': total, 'page': page, 'page_size': page_size}


def rows_for(s: Session, ids: list[int]) -> list[dict]:
    if not ids:
        return []
    rows = s.execute(select(Lead, Company, LeadState, User).join(Company, Company.id == Lead.company_id)
                     .outerjoin(LeadState, LeadState.lead_id == Lead.id).outerjoin(User, User.id == LeadState.assigned_to)
                     .where(Lead.id.in_(ids))).all()
    cids = [c.id for _, c, _, _ in rows]
    contacts = {}
    for k in s.scalars(select(Contact).where(Contact.company_id.in_(cids)).order_by(Contact.id)):
        contacts.setdefault(k.company_id, []).append(k)
    by_id = {}
    for lead, c, st, u in rows:
        ks = contacts.get(c.id, [])
        named = next((k for k in ks if k.name), None)
        by_id[lead.id] = {
            'id': lead.id, 'company': c.name, 'industry': c.industry, 'industry_group': industry_group(c.industry), 'city': c.city,
            'score': lead.score, 'strength': lead.strength, 'list_name': lead.list_name, 'status': st.status if st else 'new',
            'assigned_to': {'id': u.id, 'name': u.name} if u else None,
            'contact_name': named.name if named else None, 'contact_title': named.title if named else None,
            'email_status': 'unverified' if any(k.email for k in ks) else 'none', 'website_status': c.website_status, 'phone': c.phone,
            'first_found_at': iso(lead.first_found_at), 'first_found_precision': lead.first_found_precision}
    return [by_id[i] for i in ids]  # keep the query's order


@router.get('/facets')
def facets(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    def counts(col, *joins):
        q = select(col, func.count()).select_from(Lead).join(Company, Company.id == Lead.company_id) \
            .outerjoin(LeadState, LeadState.lead_id == Lead.id).group_by(col).order_by(func.count().desc())
        return [(v, n) for v, n in s.execute(q)]
    ind = counts(Company.industry)
    grp: dict[str, int] = {}
    for i, n in ind:
        grp[industry_group(i)] = grp.get(industry_group(i), 0) + n
    out = lambda pairs: [{'value': v, 'count': n} for v, n in pairs]
    total = s.scalar(select(func.count()).select_from(Lead))
    n_email = s.scalar(select(func.count()).select_from(Lead).join(Company, Company.id == Lead.company_id).where(has_email))
    n_owner = s.scalar(select(func.count()).select_from(Lead).join(Company, Company.id == Lead.company_id).where(has_owner))
    strengths = dict(counts(Lead.strength))
    statuses = dict(counts(status_col))
    return {
        'groups': out(sorted(grp.items(), key=lambda x: -x[1])), 'industries': out(ind),
        'cities': out([x for x in counts(Company.city) if x[0]][:60]),
        'strengths': out((k, strengths[k]) for k in STRENGTHS if k in strengths),
        'statuses': out((k, statuses.get(k, 0)) for k in STATUSES), 'lists': out(counts(Lead.list_name)),
        'email': out([('has', n_email), ('none', total - n_email)]), 'website': out(counts(Company.website_status)),
        'owner': out([('named', n_owner), ('none', total - n_owner)]),
        'assignees': [{'id': u.id, 'name': u.name, 'role': u.role} for u in
                      s.scalars(select(User).where(User.is_active.is_(True), User.role.in_(WORKER_ROLES)).order_by(User.name))]}


def can_edit(ctx: Ctx, st: LeadState | None) -> bool:
    if ctx.user.role not in PERMISSIONS['leads.write']:
        return False
    return ctx.user.role != 'sales' or bool(st and st.assigned_to == ctx.user.id)  # sales: only their own leads


def can_assign(ctx: Ctx) -> bool:
    return ctx.user.role in PERMISSIONS['leads.assign']


def state_out(s: Session, st: LeadState | None) -> dict:
    if not st:
        return {'status': 'new', 'assigned_to': None, 'updated_at': None, 'updated_by': None}
    name = lambda uid: (lambda u: {'id': u.id, 'name': u.name} if u else None)(s.get(User, uid)) if uid else None
    return {'status': st.status, 'assigned_to': name(st.assigned_to), 'updated_at': iso(st.updated_at), 'updated_by': name(st.updated_by)}


def get_lead(s: Session, lead_id: int) -> Lead:
    lead = s.get(Lead, lead_id)
    if not lead:
        raise HTTPException(404, 'not_found')
    return lead


@router.get('/{lead_id}')
def lead_detail(lead_id: int, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    lead = get_lead(s, lead_id)
    c = s.get(Company, lead.company_id)
    st = s.get(LeadState, lead_id)
    src = lambda sid: s.get(Source, sid) if sid else None
    users = {}
    uname = lambda uid: users.setdefault(uid, (lambda u: {'id': u.id, 'name': u.name} if u else None)(s.get(User, uid))) if uid else None
    contacts = s.scalars(select(Contact).where(Contact.company_id == c.id).order_by(Contact.id)).all()
    discoveries = []
    for d in s.scalars(select(Discovery).where(Discovery.company_id == c.id).order_by(Discovery.id)):
        so = src(d.source_id)
        discoveries.append({'keyword': d.keyword, 'search_query': d.search_query, 'location': d.location,
                            'discovered_at': iso(d.discovered_at), 'time_precision': d.time_precision,
                            'source': {'kind': so.kind, 'url': safe_url(so.url), 'ref_id': so.ref_id, 'label': so.label} if so else None})
    prov = s.scalars(select(FieldProvenance).where(or_(
        and_(FieldProvenance.entity_type == 'company', FieldProvenance.entity_id == c.id),
        and_(FieldProvenance.entity_type == 'contact', FieldProvenance.entity_id.in_([k.id for k in contacts] or [0])),
        and_(FieldProvenance.entity_type == 'lead', FieldProvenance.entity_id == lead.id))).order_by(FieldProvenance.id)).all()
    kinds = {so.id: so.kind for so in s.scalars(select(Source).where(Source.id.in_({p.source_id for p in prov if p.source_id} or {0})))}
    notes = s.scalars(select(LeadNote).where(LeadNote.lead_id == lead_id).order_by(LeadNote.id.desc())).all()
    acts = s.scalars(select(AuditLog).where(AuditLog.entity_type == 'lead', AuditLog.entity_id == str(lead_id),
                                            AuditLog.action.like('lead.%')).order_by(AuditLog.id.desc()).limit(200)).all()
    load = lambda j: json.loads(j) if j else None
    # audit rows keep the raw user id; the timeline shows {id, name}
    names = lambda d: {**d, 'assigned_to': uname(d['assigned_to'])} if isinstance(d, dict) and 'assigned_to' in d else d
    return {
        'id': lead.id, 'list_name': lead.list_name, 'score': lead.score, 'strength': lead.strength, 'score_source': lead.score_source,
        'score_breakdown': load(lead.score_breakdown_json) or [], 'research_notes': lead.research_notes, 'data_notes': lead.data_notes,
        'research_status': lead.research_status,
        'first_found': {'at': iso(lead.first_found_at), 'precision': lead.first_found_precision},
        'last_researched': {'at': iso(lead.last_researched_at), 'precision': lead.last_researched_precision},
        'state': state_out(s, st),
        'company': {'id': c.id, 'name': c.name, 'industry': c.industry, 'industry_group': industry_group(c.industry),
                    'website': safe_url(c.website), 'website_status': c.website_status, 'phone': c.phone, 'address': c.address,
                    'city': c.city, 'state': c.state, 'zip': c.zip, 'maps_url': safe_url(c.maps_url), 'vehicles': c.vehicles,
                    'drivers': c.drivers, 'employee_count': c.employee_count},
        'contacts': [{'id': k.id, 'name': k.name, 'title': k.title, 'email': k.email, 'email_status': k.email_status,
                      'is_decision_maker': k.is_decision_maker, 'role_confirmed': k.role_confirmed} for k in contacts],
        'discoveries': discoveries,
        'provenance': [{'entity_type': p.entity_type, 'field': p.field, 'value': p.value, 'status': p.status,
                        'collected_at': iso(p.collected_at), 'time_precision': p.time_precision,
                        'source_kind': kinds.get(p.source_id)} for p in prov],
        'emails': [{'id': e.id, 'to_email': e.to_email, 'subject': e.subject, 'body': e.body, 'mode': e.mode, 'status': e.status,
                    'created_at': iso(e.created_at)} for e in s.scalars(select(Email).where(Email.lead_id == lead_id).order_by(Email.id))],
        'notes': [{'id': n.id, 'body': n.body, 'created_at': iso(n.created_at), 'user': uname(n.user_id)} for n in notes],
        'activity': [{'at': iso(a.at), 'action': a.action, 'user': uname(a.user_id), 'before': names(load(a.before_json)),
                      'after': names(load(a.after_json))} for a in acts],
        'can': {'edit': can_edit(ctx, st), 'assign': can_assign(ctx)}}


class StateIn(BaseModel):
    status: Status | None = None
    assigned_to: int | None = None
    model_config = {'extra': 'forbid'}


def locked_state(s: Session, lead_id: int) -> LeadState:
    # ON DUPLICATE KEY UPDATE takes the row's exclusive lock at once. INSERT IGNORE takes a shared one first,
    # so two changes to the same lead deadlocked when both upgraded it.
    s.execute(text("INSERT INTO lead_states (lead_id, status) VALUES (:id, 'new') ON DUPLICATE KEY UPDATE lead_id = lead_id"),
              {'id': lead_id})
    return s.execute(select(LeadState).where(LeadState.lead_id == lead_id).with_for_update()).scalar_one()


@router.patch('/{lead_id}/state')
def update_state(lead_id: int, body: StateIn, request: Request, ctx: Ctx = Depends(require('leads.read')),
                 s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    sent = body.model_fields_set
    if not sent:
        raise HTTPException(422, 'nothing_to_change')
    if ('assigned_to' in sent and not can_assign(ctx)) or ctx.user.role not in PERMISSIONS['leads.write']:
        raise forbidden(request, ctx, lead_id)  # decided by role alone: refuse before taking any lock
    st = locked_state(s, lead_id)
    if 'status' in sent and not (can_edit(ctx, st) or can_assign(ctx)):
        raise forbidden(request, ctx, lead_id)
    if body.status is None and 'status' in sent:
        raise HTTPException(422, 'invalid_status')
    now = utcnow()
    if 'status' in sent and body.status != st.status:
        audit(s, request, ctx.user.id, 'lead.status_changed', 'lead', lead_id, before={'status': st.status}, after={'status': body.status})
        st.status = body.status
    if 'assigned_to' in sent and body.assigned_to != st.assigned_to:
        if body.assigned_to is not None:
            u = s.get(User, body.assigned_to)
            if not u or not u.is_active or u.role not in WORKER_ROLES:
                raise HTTPException(422, 'invalid_assignee')
        audit(s, request, ctx.user.id, 'lead.assigned', 'lead', lead_id, before={'assigned_to': st.assigned_to},
              after={'assigned_to': body.assigned_to})
        st.assigned_to = body.assigned_to
    st.updated_at, st.updated_by = now, ctx.user.id
    s.commit()
    return state_out(s, st)


def forbidden(request: Request, ctx: Ctx, lead_id: int) -> HTTPException:
    from .auth import audit_now
    audit_now(request, ctx.user.id, 'permission.denied', entity_type='lead', entity_id=lead_id,
              after={'path': request.url.path, 'method': request.method})
    return HTTPException(403, 'forbidden')


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


@router.post('/{lead_id}/notes', status_code=201)
def add_note(lead_id: int, body: NoteIn, request: Request, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    text_ = body.body.strip()
    if not text_:
        raise HTTPException(422, 'empty_note')
    if not can_edit(ctx, s.get(LeadState, lead_id)):
        raise forbidden(request, ctx, lead_id)
    n = LeadNote(lead_id=lead_id, user_id=ctx.user.id, body=text_)
    s.add(n)
    s.flush()
    audit(s, request, ctx.user.id, 'lead.note_added', 'lead', lead_id, after={'note_id': n.id, 'length': len(text_)})
    s.commit()
    return {'id': n.id, 'body': n.body, 'created_at': iso(n.created_at), 'user': {'id': ctx.user.id, 'name': ctx.user.name}}
