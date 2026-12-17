"""Stage 4: transparent 0-100 CRM score. Separate from the imported baseline score, which is never changed.
Each area gets a share (0..1) of its weight; the breakdown with reasons is stored for the UI."""
import json
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from .models import AppSetting, Communication, Company, Contact, Lead, LeadNote, LeadScore, LeadState, utcnow
from .routes_leads import industry_group

AREAS = ('fit', 'size', 'contact', 'web', 'engagement')
LABELS = {'fit': 'Fit', 'size': 'Size', 'contact': 'Contact', 'web': 'Website', 'engagement': 'Engagement'}
ALL_GROUPS = ['Transportation and logistics', 'Wholesale, distribution and manufacturing', 'Construction and trades',
              'Energy, waste and environmental', 'Healthcare', 'Professional services', 'Hospitality, travel and consumer services',
              'Other services', 'Not clear yet']
DEFAULTS = {'weights': {'fit': 25, 'size': 20, 'contact': 25, 'web': 10, 'engagement': 20}, 'priority_groups': ALL_GROUPS[:7]}
STATUS_SHARE = {'new': 0, 'contacted': .4, 'follow_up': .6, 'qualified': 1, 'not_interested': 0, 'not_a_fit': 0}


def get_setting(s: Session, key: str, default):
    row = s.get(AppSetting, key)
    return json.loads(row.value_json) if row else default


def set_setting(s: Session, key: str, value, user_id: int | None):
    row = s.get(AppSetting, key)
    if row:
        row.value_json, row.updated_at, row.updated_by = json.dumps(value), utcnow(), user_id
    else:
        s.add(AppSetting(key=key, value_json=json.dumps(value), updated_by=user_id))


def strength_for(score: int) -> str:
    return 'Very Strong' if score >= 80 else 'Strong' if score >= 65 else 'Moderate' if score >= 45 else 'Weak' if score >= 30 else 'Very Weak'


def compute(f: dict, weights: dict, priority: list[str]) -> tuple[int, list[dict]]:
    """f: industry, vehicles, has_email, has_named, role_confirmed, has_phone, website_status, status, touches."""
    g = industry_group(f['industry'])
    shares = {}
    if g in priority:
        shares['fit'] = (1, f'{g}: a priority industry')
    elif g == 'Not clear yet':
        shares['fit'] = (.3, 'industry not clear yet')
    else:
        shares['fit'] = (.5, f'{g}: not a priority industry')
    v = f['vehicles']
    shares['size'] = ((.25, 'size not known') if not v else (1, f'{v} vehicles on DOT record') if v >= 26 else
                      (.75, f'{v} vehicles on DOT record') if v >= 11 else (.5, f'{v} vehicles on DOT record'))
    c = (.4 if f['has_email'] else 0) + (.3 if f['has_named'] else 0) + (.1 if f['role_confirmed'] else 0) + (.2 if f['has_phone'] else 0)
    parts = [t for ok, t in ((f['has_email'], 'email'), (f['has_named'], 'named person'), (f['role_confirmed'], 'role confirmed'),
                             (f['has_phone'], 'phone')) if ok]
    shares['contact'] = (min(c, 1), ', '.join(parts) or 'no contact details')
    shares['web'] = ((1, 'website found') if f['website_status'] == 'checked' else (0, 'no website found'))
    e = min(STATUS_SHARE.get(f['status'], 0) + (.2 if f['touches'] else 0), 1)
    shares['engagement'] = (e, f"status {f['status'].replace('_', ' ')}" + (f", {f['touches']} notes or contacts" if f['touches'] else ''))
    out, total = [], 0
    for a in AREAS:
        pts = round(weights[a] * shares[a][0])
        total += pts
        out.append({'area': LABELS[a], 'points': pts, 'max': weights[a], 'reason': shares[a][1]})
    return min(total, 100), out


def features(s: Session, lead_ids: list[int] | None = None) -> dict[int, dict]:
    q = select(Lead.id, Lead.company_id, Company.industry, Company.vehicles, Company.phone, Company.website_status,
               func.coalesce(LeadState.status, 'new')).join(Company, Company.id == Lead.company_id).outerjoin(LeadState, LeadState.lead_id == Lead.id)
    if lead_ids is not None:
        q = q.where(Lead.id.in_(lead_ids))
    rows = s.execute(q).all()
    contacts: dict[int, list] = {}
    for cid, name, email, confirmed in s.execute(select(Contact.company_id, Contact.name, Contact.email, Contact.role_confirmed)):
        contacts.setdefault(cid, []).append((name, email, confirmed))
    touches: dict[int, int] = {}
    for model in (LeadNote, Communication):
        for lid, n in s.execute(select(model.lead_id, func.count()).group_by(model.lead_id)):
            touches[lid] = touches.get(lid, 0) + n
    out = {}
    for lid, cid, industry, vehicles, phone, web, status in rows:
        ks = contacts.get(cid, [])
        out[lid] = {'industry': industry, 'vehicles': vehicles, 'has_phone': bool(phone), 'website_status': web, 'status': status,
                    'has_email': any(k[1] for k in ks), 'has_named': any(k[0] for k in ks), 'role_confirmed': any(k[2] for k in ks),
                    'touches': touches.get(lid, 0)}
    return out


def score_leads(s: Session, lead_ids: list[int] | None = None) -> int:
    weights, priority = get_setting(s, 'scoring_weights', DEFAULTS['weights']), get_setting(s, 'priority_groups', DEFAULTS['priority_groups'])
    now = utcnow()
    n = 0
    for lid, f in features(s, lead_ids).items():
        score, breakdown = compute(f, weights, priority)
        row = s.get(LeadScore, lid)
        vals = dict(score=score, strength=strength_for(score), breakdown_json=json.dumps(breakdown), scored_at=now)
        if row:
            for k, v in vals.items():
                setattr(row, k, v)
        else:
            s.add(LeadScore(lead_id=lid, **vals))
        n += 1
    return n
