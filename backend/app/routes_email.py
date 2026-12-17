"""Stage 7: sender identity and personalised email drafts. The CRM never sends email: a person copies an approved draft
into their own mail app and then records it as sent."""
import json, re
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from . import ai
from .auth import Ctx, audit, get_db, require
from .models import Communication, Company, Contact, Draft, Lead, LeadState, ResearchRun, User, utcnow
from .routes_crm import leaddict, udict
from .routes_leads import can_edit, forbidden, get_lead, iso, industry_group
from .scoring import get_setting, set_setting

router = APIRouter(prefix='/api')
MODES = [('professional', 'Professional and formal'), ('friendly', 'Friendly and conversational'), ('consultative', 'Consultative and solution-oriented'),
         ('short', 'Short and direct'), ('executive', 'Executive-level introduction'), ('technical', 'Technical and technology-focused'),
         ('follow_up_no_reply', 'Follow-up after no response'), ('follow_up_after_talk', 'Follow-up after a previous conversation'),
         ('meeting', 'Meeting request'), ('custom', 'Custom instructions')]
MODE_VALUES = tuple(m for m, _ in MODES)
PLACEHOLDER = '[Your Name]'


@router.get('/drafts/modes')
def modes(ctx: Ctx = Depends(require('leads.read'))):
    return [{'value': v, 'label': l} for v, l in MODES]


class SenderIn(BaseModel):
    name: str = Field(default='', max_length=100); title: str = Field(default='', max_length=100)
    company: str = Field(default='', max_length=100); phone: str = Field(default='', max_length=40)
    signature: str = Field(default='', max_length=600)
    model_config = {'extra': 'forbid'}


@router.get('/sender')
def get_sender(ctx: Ctx = Depends(require('ai.use')), s: Session = Depends(get_db)):
    return get_setting(s, 'sender', {'name': '', 'title': '', 'company': 'Veritos LLC', 'phone': '', 'signature': ''})


@router.patch('/sender')
def patch_sender(body: SenderIn, request: Request, ctx: Ctx = Depends(require('settings.manage')), s: Session = Depends(get_db)):
    before = get_sender(ctx, s)
    set_setting(s, 'sender', body.model_dump(), ctx.user.id)
    audit(s, request, ctx.user.id, 'settings.sender_changed', 'settings', 'sender', before=before, after=body.model_dump())
    s.commit()
    return body.model_dump()


def signature(sender: dict) -> str:
    if sender.get('signature', '').strip():
        return sender['signature'].strip()
    lines = [sender.get('name', '').strip(), sender.get('title', '').strip(), sender.get('company', '').strip(), sender.get('phone', '').strip()]
    lines = [l for l in lines if l]
    return '\n'.join(lines) if sender.get('name', '').strip() else PLACEHOLDER


# --- facts: only things we actually hold --------------------------------------------------------------------------------
def gather(s: Session, lead: Lead) -> dict:
    c = s.get(Company, lead.company_id)
    contacts = s.scalars(select(Contact).where(Contact.company_id == c.id).order_by(Contact.id)).all()
    person = next((k for k in contacts if k.name), None)
    to = next((k.email for k in contacts if k.email), None)
    notes = {m.group(1).lower(): m.group(2).strip() for m in re.finditer(r'(?m)^(About|May need|How it helps|Ask on the call):\s*(.+)$', lead.research_notes or '')}
    facts = []
    if c.city:
        facts.append(f'Based in {c.city}, Florida')
    if c.vehicles:
        facts.append(f'Its DOT record lists {c.vehicles} vehicles' + (f' and {c.drivers} drivers' if c.drivers else ''))
    if c.website_status == 'checked':
        facts.append('Its public website was checked')
    web = s.scalars(select(ResearchRun).where(ResearchRun.lead_id == lead.id, ResearchRun.status == 'done').order_by(ResearchRun.id.desc())).first()
    web_desc = None
    if web:
        r = json.loads(web.result_json or '{}')
        web_desc = r.get('description')
        if web_desc:
            facts.append('Website says: ' + web_desc[:140])
    if notes.get('may need'):
        facts.append('Possible need (our estimate, not confirmed): ' + notes['may need'].rstrip('.'))
    return {'company': c.name, 'industry': c.industry, 'group': industry_group(c.industry), 'city': c.city, 'person': person.name if person else None,
            'title': person.title if person and person.role_confirmed else None, 'to_email': to, 'notes': notes, 'facts': facts, 'web_desc': web_desc}


def lower_first(t: str) -> str:
    return t[:1].lower() + t[1:] if t else t


def template(f: dict, mode: str, sign: str, instructions: str | None) -> tuple[str, str, list[str]]:
    first = (f['person'] or '').split(' ')[0]
    hi = f'Hi {first},' if first else 'Hello,'
    co = f['company']
    need = f['notes'].get('may need')
    help_ = f['notes'].get('how it helps')
    ask = f['notes'].get('ask on the call') or 'How do you handle this today?'
    where = f' in {f["city"]}' if f['city'] else ''
    open_ = f'I came across {co} while looking at {f["industry"].lower() if f["industry"] and f["industry"] != "Business" else "businesses"}{where}.'
    if any('DOT record' in x for x in f['facts']):
        open_ += ' ' + next(x for x in f['facts'] if 'DOT record' in x) + '.'
    if f['web_desc']:
        open_ += f' Your website describes the business as: "{f["web_desc"][:120].rstrip(".")}".'
    pitch = (f'From what we can see, {co} may benefit from {lower_first(need.rstrip("."))}.' if need else
             f'Veritos LLC builds custom software, portals and automation for growing businesses, and I thought it might be relevant to {co}.')
    value = f'{help_.rstrip(".")}.' if help_ else 'It usually means less manual work and fewer mistakes.'
    about = 'Veritos LLC designs and builds custom web, mobile and AI software.'
    subject = {'meeting': f'A short call about software for {co}', 'executive': f'Introduction: Veritos LLC and {co}', 'technical': f'Software and integration ideas for {co}',
               'follow_up_no_reply': f'Following up: {co}', 'follow_up_after_talk': f'Thanks for the conversation: {co}', 'short': f'{co}: a quick idea'
               }.get(mode, (f'Software ideas for {co}' if not need else f'An idea for {co}'))
    if mode == 'short':
        body = [hi, f'{pitch} {about} Would a 15-minute call this week make sense?']
    elif mode == 'friendly':
        body = [hi, f'{open_} Hope the week is going well!', f'{pitch} {value}', f'{about} Would you be open to a quick chat?']
    elif mode == 'executive':
        body = [hi, f'{open_}', f'{about} We work with owners and executives who want results without a long project. {pitch}', 'If useful, I can share two or three relevant examples in a 20-minute call.']
    elif mode == 'technical':
        body = [hi, open_, f'{pitch} {about} We can look at how it connects to the systems you already use.', f'One question: {ask}']
    elif mode == 'consultative':
        body = [hi, open_, f'{pitch} {value}', f'Before suggesting anything: {ask}', f'{about}']
    elif mode == 'follow_up_no_reply':
        body = [hi, f'I wrote recently about {co} and wanted to follow up in case it got buried.', f'{pitch}', 'If this is not a priority, just tell me and I will not follow up again.']
    elif mode == 'follow_up_after_talk':
        body = [hi, f'Thank you for the conversation. Here is a short summary of what we discussed for {co}:', '- [add the points you agreed here]', 'Please tell me the best next step on your side.']
    elif mode == 'meeting':
        body = [hi, f'{open_}', f'{pitch}', 'Could we set up 20 minutes next week to see if it is a fit? Tell me two times that suit you and I will send an invite.']
    else:  # professional / custom
        body = [hi, open_, f'{pitch} {value}', f'{about} Would you be open to a short call to see whether this is relevant?']
        if mode == 'custom' and instructions:
            body.insert(1, f'[Instructions to apply: {instructions.strip()[:300]}]')
    return subject, '\n\n'.join(body) + f'\n\nBest regards,\n{sign}', f['facts']


AI_SYSTEM = ('You write first-contact business emails for Veritos LLC (custom web, mobile and AI software). Use ONLY the facts you are given. '
             'Never invent problems, past conversations, relationships, numbers or buying intent; "possible need" items are estimates and must be '
             'phrased as possibilities. Keep it specific to this company, plain and polite, with one simple call to action. '
             'Reply with a JSON object only: {"subject": "...", "body": "..."}. The body must end with the given signature exactly.')


def build_draft(s: Session, lead: Lead, mode: str, instructions: str | None, to_email: str | None, sender: dict) -> tuple[str, str, str, list[str], str | None]:
    f = gather(s, lead)
    sign = signature(sender)
    prov = ai.default_provider(s)
    if prov:
        mode_label = dict(MODES)[mode]
        prompt = (f'Mode: {mode_label}\nExtra instructions from the sender: {instructions or "none"}\nSignature:\n{sign}\n\nFacts:\n'
                  + json.dumps({'company': f['company'], 'industry': f['industry'], 'city': f['city'], 'contact_name': f['person'],
                                'contact_title_confirmed': f['title'], 'facts': f['facts']}, indent=1))
        try:
            out = ai.first_json(ai.chat(prov, AI_SYSTEM, [{'role': 'user', 'content': prompt}], max_tokens=900))
            if out and isinstance(out.get('subject'), str) and isinstance(out.get('body'), str) and out['body'].strip():
                body = out['body'].strip()
                if sign not in body:
                    body += f'\n\n{sign}'
                return out['subject'].strip()[:300], body, 'ai', f['facts'], to_email or f['to_email']
        except ai.AiError:
            pass  # fall back to the template: a draft is still produced
    subject, body, facts = template(f, mode, sign, instructions)
    return subject, body, 'template', facts, to_email or f['to_email']


def draft_out(s: Session, d: Draft) -> dict:
    lead = s.get(Lead, d.lead_id)
    return {'id': d.id, 'lead': leaddict(lead, s.get(Company, lead.company_id)), 'to_email': d.to_email, 'subject': d.subject, 'body': d.body,
            'mode': d.mode, 'status': d.status, 'generated_by': d.generated_by, 'facts': json.loads(d.facts_json or '[]'),
            'created_at': iso(d.created_at), 'updated_at': iso(d.updated_at), 'approved_by': udict(s.get(User, d.approved_by) if d.approved_by else None)}


class DraftIn(BaseModel):
    mode: Literal[MODE_VALUES] = 'professional'
    instructions: str | None = Field(default=None, max_length=600)
    to_email: str | None = Field(default=None, max_length=320, pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def make(s: Session, request: Request, ctx: Ctx, lead_id: int, mode: str, instructions, to_email) -> Draft:
    lead = get_lead(s, lead_id)
    subject, body, by, facts, to = build_draft(s, lead, mode, instructions, to_email, get_sender(ctx, s))
    d = Draft(lead_id=lead_id, to_email=to, subject=subject, body=body, mode=mode, generated_by=by, facts_json=json.dumps(facts), created_by=ctx.user.id)
    s.add(d)
    s.flush()
    audit(s, request, ctx.user.id, 'lead.draft_created', 'lead', lead_id, after={'draft_id': d.id, 'mode': mode, 'generated_by': by})
    return d


@router.post('/leads/{lead_id}/drafts', status_code=201)
def create_draft(lead_id: int, body: DraftIn, request: Request, ctx: Ctx = Depends(require('ai.use')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    if not can_edit(ctx, s.get(LeadState, lead_id)):
        raise forbidden(request, ctx, lead_id)
    d = make(s, request, ctx, lead_id, body.mode, body.instructions, body.to_email)
    s.commit()
    return draft_out(s, d)


@router.get('/leads/{lead_id}/drafts')
def lead_drafts(lead_id: int, ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db)):
    get_lead(s, lead_id)
    return [draft_out(s, d) for d in s.scalars(select(Draft).where(Draft.lead_id == lead_id).order_by(Draft.id.desc()))]


@router.get('/drafts')
def all_drafts(ctx: Ctx = Depends(require('leads.read')), s: Session = Depends(get_db),
               status: Literal['draft', 'approved', 'sent_manually'] | None = None):
    q = select(Draft).order_by(Draft.updated_at.desc(), Draft.id.desc()).limit(300)
    if status:
        q = q.where(Draft.status == status)
    return {'items': [draft_out(s, d) for d in s.scalars(q)]}


class BulkIn(BaseModel):
    lead_ids: list[int] = Field(min_length=1, max_length=50)
    mode: Literal[MODE_VALUES] = 'professional'


@router.post('/drafts/bulk')
def bulk(body: BulkIn, request: Request, ctx: Ctx = Depends(require('ai.use')), s: Session = Depends(get_db)):
    made = skipped = 0
    for lid in dict.fromkeys(body.lead_ids):
        lead = s.get(Lead, lid)
        if not lead or not can_edit(ctx, s.get(LeadState, lid)) or not gather(s, lead)['to_email']:
            skipped += 1
            continue
        make(s, request, ctx, lid, body.mode, None, None)
        made += 1
    s.commit()
    return {'created': made, 'skipped': skipped}


class DraftPatch(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, min_length=1, max_length=8000)
    to_email: str | None = Field(default=None, max_length=320, pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
    model_config = {'extra': 'forbid'}


def load_draft(s: Session, draft_id: int) -> Draft:
    d = s.scalars(select(Draft).where(Draft.id == draft_id).with_for_update()).first()
    if not d:
        raise HTTPException(404, 'not_found')
    return d


@router.patch('/drafts/{draft_id}')
def edit_draft(draft_id: int, body: DraftPatch, request: Request, ctx: Ctx = Depends(require('ai.use')), s: Session = Depends(get_db)):
    d = load_draft(s, draft_id)
    if not can_edit(ctx, s.get(LeadState, d.lead_id)) or d.status == 'sent_manually':
        raise forbidden(request, ctx, d.lead_id)
    for k in ('subject', 'body', 'to_email'):
        if getattr(body, k) is not None:
            setattr(d, k, getattr(body, k).strip())
    d.status, d.approved_by = 'draft', None
    audit(s, request, ctx.user.id, 'lead.draft_edited', 'lead', d.lead_id, after={'draft_id': d.id})
    s.commit()
    return draft_out(s, d)


@router.post('/drafts/{draft_id}/approve')
def approve(draft_id: int, request: Request, ctx: Ctx = Depends(require('emails.approve_send')), s: Session = Depends(get_db)):
    d = load_draft(s, draft_id)
    if d.status == 'sent_manually':
        raise HTTPException(409, 'already_sent')
    if not get_sender(ctx, s)['name'].strip() or PLACEHOLDER in d.body or PLACEHOLDER in d.subject:
        raise HTTPException(422, 'sender_not_set')
    if not d.to_email:
        raise HTTPException(422, 'no_recipient')
    d.status, d.approved_by = 'approved', ctx.user.id
    audit(s, request, ctx.user.id, 'lead.draft_approved', 'lead', d.lead_id, after={'draft_id': d.id})
    s.commit()
    return draft_out(s, d)


@router.post('/drafts/{draft_id}/mark-sent')
def mark_sent(draft_id: int, request: Request, ctx: Ctx = Depends(require('ai.use')), s: Session = Depends(get_db)):
    d = load_draft(s, draft_id)
    if d.status != 'approved':
        raise HTTPException(409, 'not_approved')
    if not can_edit(ctx, s.get(LeadState, d.lead_id)) and ctx.user.role not in ('admin', 'manager'):
        raise forbidden(request, ctx, d.lead_id)
    d.status = 'sent_manually'
    s.add(Communication(lead_id=d.lead_id, kind='email', direction='out', subject=d.subject, body=d.body, at=utcnow(), user_id=ctx.user.id))
    audit(s, request, ctx.user.id, 'lead.draft_marked_sent', 'lead', d.lead_id, after={'draft_id': d.id})
    s.commit()
    return draft_out(s, d)
