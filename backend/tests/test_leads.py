"""Stage 3: lead directory, profile, status, assignment, notes. Runs on veritos_crm_test with its own users."""
import pytest
from test_auth import ORIGIN, client, sql
from app.routes_leads import industry_group, safe_url

PW = 'Leads-test-passphrase-2026'  # test-only value, test DB only
ROLES = ('admin', 'manager', 'sales', 'sales2', 'viewer')


@pytest.fixture(scope='module')
def app(imported):
    from app.main import app as a
    from app import security
    from app.models import User
    from app.db import Session
    with Session() as s, s.begin():
        for r in ROLES:
            s.add(User(email=f'l.{r}@test.local', name=f'Lead {r.title()}', role=r.rstrip('2'),
                       password_hash=security.hash_password(PW), must_change_password=False))
    return a


def login(app, role):
    from app import security
    security.ip_limiter.reset()
    c = client(app)
    r = c.post('/api/auth/login', json={'email': f'l.{role}@test.local', 'password': PW}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    c.headers.update({**ORIGIN, 'X-CSRF-Token': r.json()['csrf_token']})
    return c


def uid(role):
    return sql('SELECT id FROM users WHERE email=:e', e=f'l.{role}@test.local').scalar()


def stage1_checksums():
    return {t: sql(f'CHECKSUM TABLE {t}').mappings().first()['Checksum']
            for t in ('imported_leads', 'companies', 'contacts', 'leads', 'emails', 'discoveries', 'sources', 'field_provenance')}


# --- pure helpers -----------------------------------------------------------------------------------------------------

def test_industry_group_and_safe_url():
    assert industry_group('Business') == 'Not clear yet' and industry_group(None) == 'Not clear yet'
    assert industry_group('Hospitality operator for parks and attractions').startswith('Hospitality')
    assert industry_group('Large hospital') == 'Healthcare'
    assert industry_group('Trucking and logistics company') == 'Transportation and logistics'
    assert industry_group('Personal injury law firm') == 'Professional services'
    assert industry_group('Roofing contractor') == 'Construction and trades'
    assert industry_group('Something entirely new') == 'Other services'
    assert safe_url('https://a.com') == 'https://a.com' and safe_url('HTTP://a.com')
    assert safe_url('javascript:alert(1)') is None and safe_url(' data:text/html,x') is None and safe_url(None) is None


# --- directory ----------------------------------------------------------------------------------------------------------

def test_list_defaults_pagination_and_counts(app):
    c = login(app, 'viewer')
    r = c.get('/api/leads').json()
    assert r['total'] == 1633 and r['page'] == 1 and len(r['items']) == 25
    scores = [i['score'] for i in r['items']]
    assert scores == sorted(scores, reverse=True)
    item = r['items'][0]
    assert set(item) >= {'id', 'company', 'industry_group', 'city', 'score', 'strength', 'status', 'assigned_to', 'email_status',
                         'website_status', 'first_found_at', 'first_found_precision'}
    assert item['first_found_precision'] == 'batch' and item['first_found_at'].endswith('Z')
    last = c.get('/api/leads', params={'page': 17, 'page_size': 100}).json()
    assert len(last['items']) == 33  # 1633 = 16*100 + 33
    ids = set()
    for p in range(1, 18):
        ids |= {i['id'] for i in c.get('/api/leads', params={'page': p, 'page_size': 100}).json()['items']}
    assert len(ids) == 1633  # stable order: no duplicates or gaps across pages
    assert c.get('/api/leads', params={'page_size': 101}).status_code == 422
    assert c.get('/api/leads', params={'sort': 'password_hash'}).status_code == 422


def test_filters_match_database(app):
    c = login(app, 'viewer')
    n = lambda **p: c.get('/api/leads', params=p).json()['total']
    assert n(strength='Very Strong') == sql("SELECT COUNT(*) FROM leads WHERE strength='Very Strong'").scalar() == 111
    assert n(strength=['Very Strong', 'Strong']) == 776
    assert n(list='overflow') == 1033 and n(list='top600') == 600
    assert n(website='none_found') == sql("SELECT COUNT(*) FROM companies WHERE website_status='none_found'").scalar()
    assert n(email='has') + n(email='none') == 1633
    assert n(owner='named') == sql('SELECT COUNT(DISTINCT company_id) FROM contacts WHERE name IS NOT NULL').scalar()
    assert n(city='Miami') == sql("SELECT COUNT(*) FROM companies WHERE city='Miami'").scalar()
    assert n(min_score=80, max_score=90) == sql('SELECT COUNT(*) FROM leads WHERE score BETWEEN 80 AND 90').scalar()
    assert n(industry='Law firm') == sql("SELECT COUNT(*) FROM companies WHERE industry='Law firm'").scalar()
    facets = c.get('/api/leads/facets').json()
    groups = {g['value']: g['count'] for g in facets['groups']}
    assert sum(groups.values()) == 1633 and groups['Not clear yet'] == 201
    for g, cnt in groups.items():
        assert n(group=g) == cnt, g
    assert n(group=['Healthcare', 'Professional services']) == groups['Healthcare'] + groups['Professional services']
    assert n(status='new') == 1633 - sql('SELECT COUNT(*) FROM lead_states WHERE status<>"new"').scalar()
    assert {f['value'] for f in facets['strengths']} == {'Very Strong', 'Strong', 'Moderate', 'Weak', 'Very Weak'}


def test_search_is_parameterised_and_matches_contacts(app):
    c = login(app, 'viewer')
    name = sql('SELECT name FROM companies WHERE id=5').scalar()
    assert any(i['id'] == 5 for i in c.get('/api/leads', params={'q': name}).json()['items'])
    email = sql('SELECT email FROM contacts WHERE email IS NOT NULL ORDER BY id LIMIT 1').scalar()
    assert c.get('/api/leads', params={'q': email}).json()['total'] >= 1
    for evil in ("' OR 1=1 -- ", '%', '_', '\\', '"; DROP TABLE leads; --'):
        r = c.get('/api/leads', params={'q': evil})
        assert r.status_code == 200 and r.json()['total'] < 1633, evil
    assert sql('SELECT COUNT(*) FROM leads').scalar() == 1633


def test_sorting(app):
    c = login(app, 'viewer')
    names = [i['company'] for i in c.get('/api/leads', params={'sort': 'company', 'dir': 'asc', 'page_size': 50}).json()['items']]
    assert names == [r[0] for r in sql('SELECT c.name FROM leads l JOIN companies c ON c.id=l.company_id ORDER BY c.name, l.id LIMIT 50')]
    assert [n[0].lower() for n in names] == sorted(n[0].lower() for n in names)
    for key in ('city', 'industry', 'first_found', 'status'):
        assert c.get('/api/leads', params={'sort': key}).status_code == 200


# --- profile ------------------------------------------------------------------------------------------------------------

def test_profile_is_complete_and_matches_import(app):
    c = login(app, 'viewer')
    d = c.get('/api/leads/5').json()
    raw = sql('SELECT * FROM imported_leads WHERE id=5').mappings().first()
    assert d['score'] == raw['score'] and d['strength'] == raw['strength'] and d['score_source'] == 'imported_baseline'
    assert d['company']['name'] == raw['company'] and sum(b['points'] for b in d['score_breakdown']) == raw['score']
    assert d['research_notes'] == raw['what_they_may_need'] and d['first_found']['precision'] == 'batch'
    assert d['discoveries'] and d['discoveries'][0]['source']['url'].startswith('https://')
    assert d['discoveries'][0]['keyword'] == raw['keyword']
    assert {p['status'] for p in d['provenance']} <= {'verified', 'public', 'estimated', 'ai_inferred', 'missing', 'outdated'}
    assert d['emails'] and all(e['status'] == 'draft' for e in d['emails'])
    assert '[Your Name]' in d['emails'][0]['body']
    assert all(k['email_status'] in (None, 'unverified') for k in d['contacts'])
    assert d['can'] == {'edit': False, 'assign': False}
    assert c.get('/api/leads/999999').status_code == 404


def test_unsafe_links_are_never_returned(app):
    # Stage 1 tables are read-only for the app, so this uses the owner connection to plant a bad URL in a scratch source,
    # checks the API, then restores it. Runs only on the _test database.
    sid = sql('SELECT source_id FROM discoveries WHERE company_id=(SELECT company_id FROM leads WHERE id=7)').scalar()
    old = sql('SELECT url FROM sources WHERE id=:i', i=sid).scalar()
    sql('UPDATE sources SET url=:u WHERE id=:i', u='javascript:alert(document.cookie)', i=sid)
    try:
        d = login(app, 'viewer').get('/api/leads/7').json()
        assert d['discoveries'][0]['source']['url'] is None
    finally:
        sql('UPDATE sources SET url=:u WHERE id=:i', u=old, i=sid)


# --- permissions --------------------------------------------------------------------------------------------------------

def test_unauthenticated_and_viewer_cannot_change(app):
    anon = client(app)
    for m, p in (('GET', '/api/leads'), ('GET', '/api/leads/facets'), ('GET', '/api/leads/5')):
        assert anon.request(m, p).status_code == 401
    assert anon.patch('/api/leads/5/state', json={'status': 'contacted'}, headers=ORIGIN).status_code == 401
    v = login(app, 'viewer')
    assert v.patch('/api/leads/5/state', json={'status': 'contacted'}).status_code == 403
    assert v.post('/api/leads/5/notes', json={'body': 'hi'}).status_code == 403
    assert v.patch('/api/leads/5/state', json={'assigned_to': uid('viewer')}).status_code == 403
    assert sql('SELECT COUNT(*) FROM lead_states WHERE lead_id=5 AND status<>"new"').scalar() == 0
    assert sql("SELECT COUNT(*) FROM audit_log WHERE action='permission.denied' AND entity_type='lead' AND entity_id='5'").scalar() >= 3


def test_csrf_required_for_changes(app):
    c = login(app, 'manager')
    c.headers.pop('X-CSRF-Token')
    assert c.patch('/api/leads/5/state', json={'status': 'contacted'}).status_code == 403
    assert c.post('/api/leads/5/notes', json={'body': 'x'}).status_code == 403


def test_assignment_and_sales_scope(app):
    m, s1, s2 = login(app, 'manager'), login(app, 'sales'), login(app, 'sales2')
    lead = 11
    # sales cannot touch an unassigned lead, nor assign
    assert s1.patch(f'/api/leads/{lead}/state', json={'status': 'contacted'}).status_code == 403
    assert s1.patch(f'/api/leads/{lead}/state', json={'assigned_to': uid('sales')}).status_code == 403
    assert s1.get(f'/api/leads/{lead}').json()['can'] == {'edit': False, 'assign': False}
    # manager assigns to sales; invalid assignees are refused
    assert m.patch(f'/api/leads/{lead}/state', json={'assigned_to': uid('viewer')}).json()['detail'] == 'invalid_assignee'
    assert m.patch(f'/api/leads/{lead}/state', json={'assigned_to': 999999}).status_code == 422
    r = m.patch(f'/api/leads/{lead}/state', json={'assigned_to': uid('sales')})
    assert r.status_code == 200 and r.json()['assigned_to']['id'] == uid('sales')
    # the assigned sales user can now work it; the other cannot
    assert s1.get(f'/api/leads/{lead}').json()['can'] == {'edit': True, 'assign': False}
    assert s1.patch(f'/api/leads/{lead}/state', json={'status': 'contacted'}).json()['status'] == 'contacted'
    assert s1.post(f'/api/leads/{lead}/notes', json={'body': 'Called, asked for a demo next week.'}).status_code == 201
    assert s2.patch(f'/api/leads/{lead}/state', json={'status': 'not_a_fit'}).status_code == 403
    assert s2.post(f'/api/leads/{lead}/notes', json={'body': 'x'}).status_code == 403
    # sales cannot sneak an assignment change in with a status change
    assert s1.patch(f'/api/leads/{lead}/state', json={'status': 'qualified', 'assigned_to': uid('sales2')}).status_code == 403
    assert sql('SELECT status, assigned_to FROM lead_states WHERE lead_id=:l', l=lead).first() == ('contacted', uid('sales'))
    # filters see the work
    assert any(i['id'] == lead for i in s1.get('/api/leads', params={'assigned': 'me', 'page_size': 100}).json()['items'])
    assert m.get('/api/leads', params={'status': 'contacted'}).json()['total'] >= 1
    acts = m.get(f'/api/leads/{lead}').json()['activity']
    assigned = next(a for a in acts if a['action'] == 'lead.assigned')
    assert assigned['before'] == {'assigned_to': None} and assigned['after']['assigned_to'] == {'id': uid('sales'), 'name': 'Lead Sales'}
    # unassign
    assert m.patch(f'/api/leads/{lead}/state', json={'assigned_to': None}).json()['assigned_to'] is None
    assert s1.patch(f'/api/leads/{lead}/state', json={'status': 'qualified'}).status_code == 403


def test_validation(app):
    m = login(app, 'manager')
    assert m.patch('/api/leads/5/state', json={'status': 'won_a_million'}).status_code == 422
    assert m.patch('/api/leads/5/state', json={}).status_code == 422
    assert m.patch('/api/leads/5/state', json={'status': None}).status_code == 422
    assert m.patch('/api/leads/5/state', json={'score': 100}).status_code == 422  # imported score cannot be changed
    assert m.post('/api/leads/5/notes', json={'body': '   '}).status_code == 422
    assert m.post('/api/leads/5/notes', json={'body': 'x' * 5001}).status_code == 422
    assert m.patch('/api/leads/999999/state', json={'status': 'contacted'}).status_code == 404
    assert m.get('/api/leads', params={'city': ['x'] * 101}).status_code == 422


def test_activity_audit_and_notes(app):
    m = login(app, 'manager')
    before = sql("SELECT COUNT(*) FROM audit_log WHERE entity_type='lead' AND entity_id='21'").scalar()
    m.patch('/api/leads/21/state', json={'status': 'follow_up'})
    m.patch('/api/leads/21/state', json={'status': 'follow_up'})  # no change: no audit row
    n = m.post('/api/leads/21/notes', json={'body': '<script>alert(1)</script> stored as plain text'}).json()
    assert n['body'].startswith('<script>')  # stored verbatim; React renders it as text
    d = m.get('/api/leads/21').json()
    assert d['notes'][0]['id'] == n['id'] and d['notes'][0]['user']['name'] == 'Lead Manager'
    acts = [a['action'] for a in d['activity']]
    assert acts[:2] == ['lead.note_added', 'lead.status_changed']
    assert d['activity'][1]['before'] == {'status': 'new'} and d['activity'][1]['after'] == {'status': 'follow_up'}
    assert sql("SELECT COUNT(*) FROM audit_log WHERE entity_type='lead' AND entity_id='21'").scalar() == before + 2
    assert 'alert' not in (sql("SELECT after_json FROM audit_log WHERE action='lead.note_added' ORDER BY id DESC LIMIT 1").scalar())


def test_concurrent_first_change_creates_one_state_row(app):
    import threading
    a, m = login(app, 'admin'), login(app, 'manager')
    codes = []
    t = [threading.Thread(target=lambda c, st: codes.append(c.patch('/api/leads/31/state', json={'status': st}).status_code), args=(c, st))
         for c, st in ((a, 'contacted'), (m, 'qualified'))]
    [x.start() for x in t]
    [x.join() for x in t]
    assert codes == [200, 200]
    assert sql('SELECT COUNT(*) FROM lead_states WHERE lead_id=31').scalar() == 1


def test_concurrent_changes_to_an_existing_row_do_not_deadlock(app):
    import threading
    a, m = login(app, 'admin'), login(app, 'manager')
    assert a.patch('/api/leads/32/state', json={'status': 'contacted'}).status_code == 200  # the row now exists
    codes = []
    def hammer(c, st):
        for i in range(10):
            codes.append(c.patch('/api/leads/32/state', json={'status': st if i % 2 else 'new'}).status_code)
    t = [threading.Thread(target=hammer, args=x) for x in ((a, 'follow_up'), (m, 'qualified'))]
    [x.start() for x in t]
    [x.join() for x in t]
    assert codes == [200] * 20


def test_imported_data_never_changes(app):
    before = stage1_checksums()
    m = login(app, 'manager')
    m.patch('/api/leads/41/state', json={'status': 'qualified', 'assigned_to': uid('sales')})
    m.post('/api/leads/41/notes', json={'body': 'checksum test'})
    assert stage1_checksums() == before
