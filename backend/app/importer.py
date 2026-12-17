"""One-time import of the verified lead set (crm_veritosllc_leads.florida_leads) into veritos_crm.
The source is only read. The verbatim copy (imported_leads) is write-once (DB triggers block UPDATE/DELETE).
Everything runs in one transaction: either all 1,633 rows land with their mapped records, or nothing does."""
import collections, hashlib, json, re
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from .models import (Company, Contact, Discovery, Email, FieldProvenance, ImportedLead, ImportRun, Lead, Source, utcnow)

COLS = ['tab', 'keyword', 'company', 'score', 'strength', 'why_score', 'founder_owner', 'email', 'phone', 'website', 'maps_url',
        'location', 'what_they_may_need', 'email_draft', 'first_found_ist', 'last_researched_ist', 'original_search', 'source_url', 'data_notes']
LEADER = re.compile(r'(?i)owner|founder|ceo|chief executive|president|partner|principal|chairman|managing')


def row_hash(r):
    return hashlib.sha256(json.dumps([r[c] for c in COLS], ensure_ascii=False).encode()).hexdigest()


def dedupe_key(name):
    k = re.sub(r'\b(inc|llc|pa|pllc|corp|co|the)\b', '', name.lower())
    return re.sub(r'\W', '', k) or name.lower()


def ist_to_utc(s):
    """'2026-12-17 20:59 IST' -> (naive UTC datetime, 'batch'). These are batch save times, not per-company times."""
    m = re.fullmatch(r'(\d{4}-\d\d-\d\d \d\d:\d\d) IST', s or '')
    if not m:
        return None, 'unknown'
    return datetime.strptime(m[1], '%Y-%m-%d %H:%M') - timedelta(hours=5, minutes=30), 'batch'


def emails_of(s):
    return [e.strip() for e in (s or '').split(',') if '@' in e]


def domain(url):
    return re.sub(r'^www\.', '', re.sub(r'^https?://', '', url or '').split('/')[0].lower())


def parse_breakdown(why):
    return [dict(area=a, points=int(p), max=int(m), reason=r) for a, p, m, r in re.findall(r'([\w-]+) (\d+)/(\d+) \(([^)]*)\)', why or '')]


def source_of(r, ff, ffp):
    u = r['source_url'] or ''
    if 'safer.fmcsa.dot.gov' in u:
        kind, ref = 'dot', re.search(r'query_string=(\d+)', u)[1]
    elif 'openstreetmap.org' in u:
        kind, ref = 'osm', u.split('openstreetmap.org/')[1]
    else:
        kind, ref = 'sheet', None
    return Source(kind=kind, url=u or None, ref_id=ref, label=r['original_search'], collected_at=ff, time_precision=ffp, import_id=r['id'])


def duplicate_report(rows):
    groups = {}
    for label, key in (('normalized name', lambda r: dedupe_key(r['company'])), ('phone', lambda r: re.sub(r'\D', '', r['phone'] or '')),
                       ('website domain', lambda r: domain(r['website']) if (r['website'] or '').startswith('http') else ''),
                       ('email address', lambda r: emails_of(r['email'])[0].lower() if emails_of(r['email']) else '')):
        c = collections.defaultdict(list)
        for r in rows:
            k = key(r)
            if k:
                c[k].append(r['id'])
        groups[label] = {k: v for k, v in c.items() if len(v) > 1}
    return groups


def load_source(source_url):
    with create_engine(source_url).connect() as c:
        rows = [dict(x._mapping) for x in c.execute(text(f"SELECT id,{','.join(COLS)} FROM florida_leads ORDER BY id"))]
        checksum = str(c.execute(text('CHECKSUM TABLE florida_leads')).one()[1])
    return rows, checksum


def map_row(s: Session, r, run_id):
    ff, ffp = ist_to_utc(r['first_found_ist'])
    lr, lrp = ist_to_utc(r['last_researched_ist'])
    s.add(ImportedLead(id=r['id'], **{c: r[c] for c in COLS}, row_sha256=row_hash(r), import_run_id=run_id))
    disc = source_of(r, ff, ffp)
    s.add(disc)
    site_ok = (r['website'] or '').startswith('http')
    web = Source(kind='website', url=r['website'], ref_id=domain(r['website']), label='Company website check', collected_at=lr,
                 time_precision=lrp, import_id=r['id']) if site_ok else None
    if web:
        s.add(web)
    s.flush()
    note = r['what_they_may_need'] or ''
    about = note.split('\n')[0]
    ind = re.match(r'About: (.+?) in ', about)
    veh = re.search(r'(\d+) vehicles and (\d+) drivers', note) or re.search(r'(\d+) vehicles on DOT', r['why_score'] or '')
    loc = re.match(r'^(.*), ([^,]+), FL (\d{5})$', r['location'] or '')
    co = Company(import_id=r['id'], name=r['company'], dedupe_key=dedupe_key(r['company']), industry=ind[1] if ind else None,
                 website=r['website'] if site_ok else None, website_status='checked' if site_ok else 'none_found', phone=r['phone'],
                 address=r['location'], street=loc[1] if loc else None, city=loc[2] if loc else None, state='FL' if loc else None,
                 zip=loc[3] if loc else None, maps_url=r['maps_url'], vehicles=int(veh[1]) if veh else None,
                 drivers=int(veh[2]) if veh and veh.re.groups > 1 else None)
    s.add(co)
    s.flush()
    prov = lambda f, v, st, src: s.add(FieldProvenance(entity_type='company', entity_id=co.id, field=f, value=None if v is None else str(v), status=st,
                                                     source_id=src.id if src else None, collected_at=src.collected_at if src else None,
                                                     time_precision=src.time_precision if src else 'unknown'))
    prov('name', co.name, 'public', disc)
    prov('phone', co.phone, 'public', disc)
    prov('address', co.address, 'public', disc)
    prov('website', co.website, 'verified' if site_ok else 'missing', web)
    prov('industry', co.industry, 'estimated', web or disc)
    if veh:
        prov('vehicles', co.vehicles, 'public', disc)
    f = re.match(r'^(.+?) \(([^)]+)\)$', r['founder_owner'] or '')
    if f:
        officer = f[2] == 'Company officer'
        src = disc if officer else web
        p = Contact(company_id=co.id, import_id=r['id'], name=f[1], title=f[2], is_decision_maker=bool(LEADER.search(f[2])),
                    role_confirmed=not officer, source_id=src.id if src else None)
        s.add(p)
        s.flush()
        s.add(FieldProvenance(entity_type='contact', entity_id=p.id, field='name_title', value=r['founder_owner'], status='public',
                              source_id=p.source_id, collected_at=src.collected_at if src else None, time_precision=src.time_precision if src else 'unknown'))
    else:
        prov('founder_owner', None, 'missing', None)
    for i, e in enumerate(emails_of(r['email'])):
        src = disc if i == 0 else (web or disc)
        s.add(Contact(company_id=co.id, import_id=r['id'], email=e, email_status='unverified', source_id=src.id))
        prov('email', e, 'public', src)
    lead = Lead(company_id=co.id, import_id=r['id'], list_name='top600' if r['tab'] == 'Leads' else 'overflow', score=r['score'],
                strength=r['strength'], score_breakdown_json=json.dumps(parse_breakdown(r['why_score'])), score_source='imported_baseline',
                research_notes=note, data_notes=r['data_notes'], first_found_at=ff, first_found_precision=ffp,
                last_researched_at=lr, last_researched_precision=lrp)
    s.add(lead)
    s.add(Discovery(company_id=co.id, import_id=r['id'], keyword=r['keyword'], search_query=r['original_search'], location=r['location'],
                    source_id=disc.id, discovered_at=ff, time_precision=ffp))
    s.flush()
    if r['email_draft']:
        subj, _, body = r['email_draft'].partition('\n\n')
        em = emails_of(r['email'])
        s.add(Email(lead_id=lead.id, import_id=r['id'], to_email=em[0] if em else None, subject=subj.removeprefix('Subject: '),
                    body=body, mode='professional', status='draft', provider='rule_template (leads/final.py)'))


def verify(target_url, rows, checksum_before, source_url):
    """Field-level check of every imported row against the source, plus mapped-record checks."""
    problems = []
    with create_engine(target_url).connect() as c:
        got = {x.id: dict(x._mapping) for x in c.execute(text(f"SELECT id,{','.join(COLS)},row_sha256 FROM imported_leads"))}
        for r in rows:
            g = got.get(r['id'])
            if not g:
                problems.append(f"missing id {r['id']}")
                continue
            bad = [k for k in COLS if g[k] != r[k]]
            if bad or g['row_sha256'] != row_hash(r):
                problems.append(f"id {r['id']} differs in {bad or ['hash']}")
        if set(got) - {r['id'] for r in rows}:
            problems.append('extra rows in imported_leads')
        m = {x.import_id: x for x in c.execute(text(
            'SELECT co.import_id, co.name, l.score, l.strength, l.list_name, '
            '(SELECT GROUP_CONCAT(email ORDER BY id SEPARATOR \', \') FROM contacts WHERE company_id=co.id AND email IS NOT NULL) emails, '
            '(SELECT COUNT(*) FROM emails WHERE lead_id=l.id) drafts FROM companies co JOIN leads l ON l.company_id=co.id'))}
        for r in rows:
            x = m.get(r['id'])
            if not x or x.name != r['company'] or x.score != r['score'] or x.strength != r['strength'] \
                    or (x.emails or '') != ', '.join(emails_of(r['email'])) or x.drafts != (1 if r['email_draft'] else 0) \
                    or x.list_name != ('top600' if r['tab'] == 'Leads' else 'overflow'):
                problems.append(f"mapped records differ for id {r['id']}")
        counts = {t: c.execute(text(f'SELECT COUNT(*) FROM {t}')).scalar() for t in
                  ('imported_leads', 'companies', 'contacts', 'leads', 'emails', 'discoveries', 'sources', 'field_provenance')}
    _, checksum_after = load_source(source_url)
    if checksum_after != checksum_before:
        problems.append('SOURCE TABLE CHANGED during import')
    return problems, counts, checksum_after


def run_import(target_url, source_url, backup_before='', backup_after_fn=None):
    rows, checksum = load_source(source_url)
    dups = duplicate_report(rows)
    if dups['normalized name']:
        raise SystemExit(f"duplicate companies in source, not importing: {dups['normalized name']}")
    eng = create_engine(target_url)
    with Session(eng) as s:
        if s.query(ImportRun).filter_by(status='done').count():
            raise SystemExit('An import has already completed. The imported baseline is read-only; refusing to import again.')
        run = ImportRun(source='crm_veritosllc_leads.florida_leads', source_checksum_before=checksum, rows_read=len(rows),
                        status='running', backup_before=backup_before)
        s.add(run)
        s.commit()
        run_id = run.id
    try:
        with Session(eng) as s, s.begin():
            for r in rows:
                map_row(s, r, run_id)
    except Exception:
        with Session(eng) as s, s.begin():
            s.get(ImportRun, run_id).status = 'failed'
        raise
    problems, counts, checksum_after = verify(target_url, rows, checksum, source_url)
    after = backup_after_fn() if backup_after_fn else ''
    stats = dict(
        strength=collections.Counter(r['strength'] for r in rows), lists=collections.Counter(r['tab'] for r in rows),
        with_website=sum((r['website'] or '').startswith('http') for r in rows), no_website=sum(not (r['website'] or '').startswith('http') for r in rows),
        with_email=sum(bool(emails_of(r['email'])) for r in rows), with_named_person=sum(bool(re.match(r'.+ \(.+\)$', r['founder_owner'] or '')) for r in rows),
        officer_unconfirmed=sum('(Company officer)' in (r['founder_owner'] or '') for r in rows), email_drafts=sum(bool(r['email_draft']) for r in rows),
        sources=collections.Counter(source_of(r, None, '').kind for r in rows),
        batch_timestamps=sum(ist_to_utc(r['first_found_ist'])[1] == 'batch' for r in rows))
    report = dict(rows_read=len(rows), counts=counts, problems=problems, checksum_before=checksum, checksum_after=checksum_after,
                  duplicates={k: len(v) for k, v in dups.items()}, duplicate_groups={k: v for k, v in dups.items() if k != 'normalized name'},
                  stats=stats, backup_before=backup_before, backup_after=after)
    with Session(eng) as s, s.begin():
        run = s.get(ImportRun, run_id)
        run.rows_imported, run.source_checksum_after, run.backup_after = counts['imported_leads'], checksum_after, after
        run.status = 'failed' if problems else 'done'
        run.report_json, run.finished_at = json.dumps(report, default=str), utcnow()
    return report
