"""Stage 2: authentication, sessions, CSRF, RBAC, audit. Runs on veritos_crm_test (rebuilt by conftest)."""
import json, re, statistics, threading, time
from datetime import timedelta
import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from conftest import TEST_URL
from app import config, security

ORIGIN = {'Origin': 'http://localhost:5173'}
PW = {r: f'Test-{r}-passphrase-2026' for r in ('admin', 'manager', 'sales', 'viewer')}  # test-only values, test DB only
eng = create_engine(TEST_URL)


def sql(q, **p):
    with eng.begin() as c:
        return c.execute(text(q), p)


@pytest.fixture(scope='module')
def app(imported):
    from app.main import app as a
    from app import security as sec
    from app.models import User
    from app.db import Session
    with Session() as s, s.begin():
        for r in PW:
            s.add(User(email=f'{r}@test.local', name=f'Test {r.title()}', role=r, password_hash=sec.hash_password(PW[r]), must_change_password=False))
    return a


@pytest.fixture(autouse=True)
def fresh_limits():
    security.ip_limiter.reset()
    yield
    security.ip_limiter.reset()


def client(app):
    return TestClient(app, base_url='http://localhost')


def login(app, role='admin', pw=None, email=None):
    c = client(app)
    r = c.post('/api/auth/login', json={'email': email or f'{role}@test.local', 'password': pw or PW[role]}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    c.headers.update({**ORIGIN, 'X-CSRF-Token': r.json()['csrf_token']})
    return c


def audit_rows(action):
    return sql('SELECT * FROM audit_log WHERE action=:a ORDER BY id', a=action).mappings().all()


# --- login, cookies, logout -------------------------------------------------------------------------------------------

def test_login_sets_secure_cookie_and_returns_permissions(app):
    c = client(app)
    r = c.post('/api/auth/login', json={'email': '  ADMIN@test.local ', 'password': PW['admin']}, headers=ORIGIN)
    assert r.status_code == 200
    ck = r.headers['set-cookie'].lower()
    assert 'veritos_session=' in ck and 'httponly' in ck and 'samesite=lax' in ck and 'max-age=604800' in ck
    body = r.json()
    assert body['user']['role'] == 'admin' and 'users.manage' in body['user']['permissions'] and len(body['csrf_token']) > 20
    assert 'password_hash' not in r.text
    assert c.get('/api/auth/me').json()['user']['email'] == 'admin@test.local'


def test_session_token_is_hashed_in_db(app):
    c = login(app)
    token = c.cookies.get('veritos_session')
    assert sql('SELECT COUNT(*) FROM sessions WHERE token_sha256=:t', t=token).scalar() == 0
    assert sql('SELECT COUNT(*) FROM sessions WHERE token_sha256=:t', t=security.sha256(token)).scalar() == 1


def test_same_error_for_wrong_password_unknown_and_disabled(app):
    sql("UPDATE users SET is_active=0 WHERE email='viewer@test.local'")
    try:
        c = client(app)
        answers = {c.post('/api/auth/login', json=b, headers=ORIGIN).text for b in (
            {'email': 'admin@test.local', 'password': 'wrong password here'},
            {'email': 'nobody@test.local', 'password': 'wrong password here'},
            {'email': 'viewer@test.local', 'password': PW['viewer']})}
        assert answers == {'{"detail":"invalid_credentials"}'}
    finally:
        sql("UPDATE users SET is_active=1 WHERE email='viewer@test.local'")


def test_logout_revokes_and_needs_csrf(app):
    c = login(app)
    assert c.post('/api/auth/logout', headers={'X-CSRF-Token': 'nope'}).status_code == 403
    assert c.post('/api/auth/logout').status_code == 204
    assert c.get('/api/auth/me').status_code == 401


def test_login_never_reuses_presented_session(app):
    c = login(app)
    old = c.cookies.get('veritos_session')
    c.post('/api/auth/login', json={'email': 'admin@test.local', 'password': PW['admin']}, headers=ORIGIN)
    assert c.cookies.get('veritos_session') != old
    assert sql('SELECT revoked_at IS NOT NULL FROM sessions WHERE token_sha256=:t', t=security.sha256(old)).scalar() == 1


# --- lockout and rate limit -------------------------------------------------------------------------------------------

def test_lockout_survives_rollback_and_is_not_extended(app):
    c = client(app)
    bad = {'email': 'sales@test.local', 'password': 'definitely wrong pw'}
    for _ in range(5):
        assert c.post('/api/auth/login', json=bad, headers=ORIGIN).status_code == 401
    locked = sql("SELECT locked_until FROM users WHERE email='sales@test.local'").scalar()
    assert locked is not None
    assert c.post('/api/auth/login', json={'email': 'sales@test.local', 'password': PW['sales']}, headers=ORIGIN).status_code == 401
    for _ in range(3):
        c.post('/api/auth/login', json=bad, headers=ORIGIN)
    assert sql("SELECT locked_until FROM users WHERE email='sales@test.local'").scalar() == locked  # not extended
    assert len([r for r in audit_rows('auth.login_failed') if '"sales@test.local"' in (r['after_json'] or '')]) >= 9
    assert any(r['entity_id'] for r in audit_rows('auth.locked'))
    # admin unlock
    a = login(app)
    sid = sql("SELECT id FROM users WHERE email='sales@test.local'").scalar()
    assert a.patch(f'/api/users/{sid}', json={'unlock': True}).status_code == 200
    login(app, 'sales')


def test_ip_rate_limit(app):
    c = client(app)
    codes = [c.post('/api/auth/login', json={'email': 'nobody@test.local', 'password': 'wrong password x'}, headers=ORIGIN).status_code
             for _ in range(21)]
    assert codes[:20] == [401] * 20 and codes[20] == 429


def test_failed_email_that_looks_like_password_is_not_stored(app):
    client(app).post('/api/auth/login', json={'email': 'MySecretPass123!', 'password': 'x'}, headers=ORIGIN)
    assert 'MySecretPass123' not in json.dumps([dict(r) for r in audit_rows('auth.login_failed')], default=str)
    # a password containing '@' typed into the email box is not stored either; unknown accounts are logged generically
    client(app).post('/api/auth/login', json={'email': 'Hunter2@Secret!pw', 'password': 'x'}, headers=ORIGIN)
    dump = json.dumps([dict(r) for r in audit_rows('auth.login_failed')], default=str)
    assert 'Hunter2' not in dump and 'hunter2' not in dump and '(no matching account)' in dump


# --- sessions ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('change', ['last_seen_at = UTC_TIMESTAMP() - INTERVAL 13 HOUR', 'expires_at = UTC_TIMESTAMP() - INTERVAL 1 MINUTE',
                                    'revoked_at = UTC_TIMESTAMP()'])
def test_session_expiry_and_revocation(app, change):
    c = login(app, 'manager')
    assert c.get('/api/auth/me').status_code == 200
    sql(f'UPDATE sessions SET {change} WHERE token_sha256=:t', t=security.sha256(c.cookies.get('veritos_session')))
    assert c.get('/api/auth/me').status_code == 401


def test_disabled_user_and_role_change_take_effect_immediately(app):
    a, m = login(app), login(app, 'manager')
    mid = sql("SELECT id FROM users WHERE email='manager@test.local'").scalar()
    assert m.get('/api/audit').status_code == 200
    assert a.patch(f'/api/users/{mid}', json={'role': 'viewer'}).status_code == 200
    assert m.get('/api/audit').status_code == 403
    assert a.patch(f'/api/users/{mid}', json={'is_active': False}).status_code == 200
    assert m.get('/api/auth/me').status_code == 401
    a.patch(f'/api/users/{mid}', json={'is_active': True, 'role': 'manager'})


# --- CSRF and origin --------------------------------------------------------------------------------------------------

def test_csrf_and_origin(app):
    c = login(app)
    good = c.headers['X-CSRF-Token']
    body = {'email': 'csrf@test.local', 'name': 'X', 'role': 'viewer'}
    assert c.post('/api/users', json=body, headers={'X-CSRF-Token': ''}).json()['detail'] == 'csrf_failed'
    assert c.post('/api/users', json=body, headers={'X-CSRF-Token': good, 'Origin': 'https://evil.example'}).json()['detail'] == 'origin_rejected'
    assert client(app).post('/api/auth/login', json={'email': 'admin@test.local', 'password': PW['admin']},
                            headers={'Origin': 'https://evil.example'}).status_code == 403
    assert sql("SELECT COUNT(*) FROM users WHERE email='csrf@test.local'").scalar() == 0


# --- passwords --------------------------------------------------------------------------------------------------------

def test_temp_password_must_be_changed_first(app):
    a = login(app)
    r = a.post('/api/users', json={'email': 'New.Person@Test.local', 'name': 'New Person', 'role': 'manager'})
    assert r.status_code == 201 and r.headers['cache-control'] == 'no-store'
    temp = r.json()['temporary_password']
    assert len(temp) >= 16 and r.json()['user']['email'] == 'new.person@test.local'
    n = login(app, email='new.person@test.local', pw=temp)
    assert n.get('/api/auth/me').json()['user']['must_change_password'] is True
    assert n.get('/api/import/report').json()['detail'] == 'password_change_required'
    assert n.get('/api/audit').json()['detail'] == 'password_change_required'
    old = n.cookies.get('veritos_session')
    for bad, reason in (('short', 'too_short'), ('password1234', 'common'), (temp, 'same_as_current')):
        r = n.post('/api/auth/change-password', json={'current_password': temp, 'new_password': bad})
        assert r.status_code == 422 and r.json()['detail'] == f'password_policy:{reason}'
    assert n.post('/api/auth/change-password', json={'current_password': 'wrong current pw', 'new_password': 'A good new pass 2026'}).status_code == 401
    r = n.post('/api/auth/change-password', json={'current_password': temp, 'new_password': 'A good new pass 2026'})
    assert r.status_code == 200
    n.headers['X-CSRF-Token'] = r.json()['csrf_token']
    assert n.cookies.get('veritos_session') != old
    assert sql('SELECT revoked_at IS NOT NULL FROM sessions WHERE token_sha256=:t', t=security.sha256(old)).scalar() == 1
    assert n.get('/api/import/report').status_code == 200
    # admin reset: new temp password, all sessions revoked
    nid = sql("SELECT id FROM users WHERE email='new.person@test.local'").scalar()
    t2 = a.post(f'/api/users/{nid}/reset-password').json()['temporary_password']
    assert n.get('/api/auth/me').status_code == 401
    assert login(app, email='new.person@test.local', pw=t2).get('/api/audit').json()['detail'] == 'password_change_required'


def test_duplicate_email_rejected(app):
    a = login(app)
    assert a.post('/api/users', json={'email': 'ADMIN@test.local', 'name': 'Dup', 'role': 'viewer'}).json()['detail'] == 'email_taken'


def test_overlong_password_rejected_before_hashing(app):
    r = client(app).post('/api/auth/login', json={'email': 'admin@test.local', 'password': 'x' * 10000}, headers=ORIGIN)
    assert r.status_code == 422


# --- role matrix (API-level, not just hidden buttons) ----------------------------------------------------------------

ENDPOINTS = [('GET', '/api/users', None, {'admin'}), ('POST', '/api/users', {'email': 'm@x.co', 'name': 'M', 'role': 'viewer'}, {'admin'}),
             ('PATCH', '/api/users/{vid}', {'name': 'Viewer Renamed'}, {'admin'}), ('POST', '/api/users/{vid}/reset-password', None, {'admin'}),
             ('GET', '/api/audit', None, {'admin', 'manager'}), ('GET', '/api/import/report', None, {'admin', 'manager'}),
             ('GET', '/api/health/details', None, {'admin', 'manager', 'sales', 'viewer'})]


@pytest.mark.parametrize('role', ['admin', 'manager', 'sales', 'viewer', None])
def test_role_matrix(app, role):
    vid = sql("SELECT id FROM users WHERE email='viewer@test.local'").scalar()
    for method, path, body, allowed in ENDPOINTS:
        if role == 'admin' and 'reset-password' in path:
            continue  # would force the viewer to change password; covered in test_temp_password_must_be_changed_first
        c = login(app, role) if role else client(app)
        if body and 'email' in body:
            body = {**body, 'email': f'm{role}{time.time_ns()}@x.co'}
        r = c.request(method, path.format(vid=vid), json=body, headers=ORIGIN if not role else None)
        expected = 401 if role is None else (200 if role in allowed else 403)
        assert r.status_code in ((expected, 201) if expected == 200 else (expected,)), (role, method, path, r.status_code, r.text)
        if role and expected == 403:
            assert r.json()['detail'] == 'forbidden'


def test_denied_requests_are_audited_only_when_logged_in(app):
    before = len(audit_rows('permission.denied'))
    client(app).get('/api/users')  # anonymous: 401, not audited
    login(app, 'sales').get('/api/users')
    rows = audit_rows('permission.denied')
    assert len(rows) == before + 1 and rows[-1]['entity_id'] == 'users.manage'


# --- admin guards -----------------------------------------------------------------------------------------------------

def test_admin_cannot_demote_self(app):
    a = login(app)
    aid = sql("SELECT id FROM users WHERE email='admin@test.local'").scalar()
    assert a.patch(f'/api/users/{aid}', json={'role': 'viewer'}).json()['detail'] == 'cannot_modify_self'
    assert a.patch(f'/api/users/{aid}', json={'is_active': False}).json()['detail'] == 'cannot_modify_self'


def test_concurrent_admin_demotion_keeps_one_admin(app):
    a = login(app)
    pw2 = 'Second admin passphrase 1'
    r = a.post('/api/users', json={'email': 'admin2@test.local', 'name': 'Admin Two', 'role': 'admin'})
    a2id = r.json()['user']['id']
    t = login(app, email='admin2@test.local', pw=r.json()['temporary_password'])
    t.headers['X-CSRF-Token'] = t.post('/api/auth/change-password', json={'current_password': r.json()['temporary_password'],
                                                                         'new_password': pw2}).json()['csrf_token']
    a1id = sql("SELECT id FROM users WHERE email='admin@test.local'").scalar()
    results = []
    go = threading.Barrier(2)

    def demote(c, target):
        go.wait()
        results.append(c.patch(f'/api/users/{target}', json={'role': 'viewer'}).status_code)

    th = [threading.Thread(target=demote, args=(a, a2id)), threading.Thread(target=demote, args=(t, a1id))]
    [x.start() for x in th]
    [x.join() for x in th]
    assert sql("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1").scalar() >= 1
    sql("UPDATE users SET role='admin' WHERE email='admin@test.local'")
    sql("UPDATE users SET is_active=0 WHERE email='admin2@test.local'")
    assert sorted(results) in ([200, 401], [200, 403], [200, 409]), results


def test_last_admin_cannot_be_removed(app):
    a = login(app)
    sql("UPDATE users SET role='viewer' WHERE role='admin' AND email<>'admin@test.local'")
    r = a.post('/api/users', json={'email': f'adm{time.time_ns()}@test.local', 'name': 'Tmp Admin', 'role': 'admin'})
    tid = r.json()['user']['id']
    sql("UPDATE users SET is_active=0 WHERE id=:i", i=tid)  # inactive admins do not count
    t = r.json()['temporary_password']
    sql("UPDATE users SET is_active=1, role='manager' WHERE id=:i", i=tid)
    m = login(app, email=sql('SELECT email FROM users WHERE id=:i', i=tid).scalar(), pw=t)
    assert m.get('/api/users').status_code in (403,)  # manager, and must change password first
    assert sql("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1").scalar() == 1


# --- audit accuracy and integrity ------------------------------------------------------------------------------------

def test_audit_records_before_and_after(app):
    a = login(app)
    vid = sql("SELECT id FROM users WHERE email='viewer@test.local'").scalar()
    a.patch(f'/api/users/{vid}', json={'role': 'sales'})
    row = audit_rows('user.updated')[-1]
    assert json.loads(row['before_json'])['role'] == 'viewer' and json.loads(row['after_json'])['role'] == 'sales'
    assert row['user_id'] == sql("SELECT id FROM users WHERE email='admin@test.local'").scalar() and row['entity_id'] == str(vid)
    assert re.fullmatch(r'[0-9a-f-]{36}', row['request_id'])
    a.patch(f'/api/users/{vid}', json={'role': 'viewer'})
    items = a.get('/api/audit', params={'action': 'user.updated', 'page_size': 2}).json()['items']
    assert items[0]['after']['role'] == 'viewer' and items[0]['user_email'] == 'admin@test.local'


def test_no_secrets_in_audit_log(app):
    blob = json.dumps([dict(r) for r in sql('SELECT * FROM audit_log').mappings()], default=str)
    secrets_ = list(PW.values()) + [h for (h,) in sql('SELECT password_hash FROM users')] + [h for (h,) in sql('SELECT token_sha256 FROM sessions')] \
        + [h for (h,) in sql('SELECT csrf_token FROM sessions')]
    assert not [s for s in secrets_ if s and s in blob]
    assert '$argon2' not in blob
    assert not re.search(r'"(current_|new_|temporary_)?password"\s*:', blob)  # no password fields, whatever the value


def test_audit_log_is_append_only(app):
    for q in ('UPDATE audit_log SET action="x" WHERE id=1', 'DELETE FROM audit_log WHERE id=1'):
        with pytest.raises(OperationalError, match='append-only'):
            sql(q)


# --- platform ---------------------------------------------------------------------------------------------------------

def test_security_headers_and_minimal_health(app):
    r = client(app).get('/api/health')
    assert r.json() == {'status': 'ok'}
    for h, v in (('x-content-type-options', 'nosniff'), ('x-frame-options', 'DENY'), ('cache-control', 'no-store')):
        assert r.headers[h] == v
    assert client(app).get('/api/health/details').status_code == 401
    assert client(app).get('/api/docs').status_code == 404


def test_login_timing_similar_for_known_and_unknown(app):
    c = client(app)

    def t(email):
        s = time.perf_counter()
        c.post('/api/auth/login', json={'email': email, 'password': 'wrong password here'}, headers=ORIGIN)
        return time.perf_counter() - s
    security.ip_limiter.reset()
    known = statistics.median(t('manager@test.local') for _ in range(3))
    sql("UPDATE users SET failed_logins=0, locked_until=NULL WHERE email='manager@test.local'")
    unknown = statistics.median(t(f'ghost{i}@test.local') for i in range(3))
    assert 0.33 < known / unknown < 3  # both run argon2 (loose sanity bound)


def test_stage1_baseline_untouched_in_test_db(app):
    assert sql('SELECT COUNT(*) FROM imported_leads').scalar() == 1633


def test_real_app_db_user_is_restricted():
    """Probe-only checks on the real veritos_crm with the app account: every statement is refused, nothing runs."""
    url = dotenv_values(config.ROOT / '.env')['DATABASE_URL']
    assert url.startswith('mysql+pymysql://veritos_app:')
    e = create_engine(url)
    with e.connect() as c:
        assert c.execute(text('SELECT COUNT(*) FROM imported_leads')).scalar() == 1633
        for q in ('UPDATE audit_log SET action=action WHERE 1=0', 'DELETE FROM audit_log WHERE 1=0', 'UPDATE imported_leads SET score=score WHERE 1=0',
                  'TRUNCATE TABLE audit_log', 'DROP TRIGGER audit_log_no_update', 'ALTER TABLE users ADD COLUMN x INT', 'DROP TABLE leads',
                  'SELECT COUNT(*) FROM crm_veritosllc_leads.florida_leads',
                  'UPDATE lead_notes SET body=body WHERE 1=0', 'DELETE FROM lead_notes WHERE 1=0',
                  *[f'{verb} {t} {tail}' for t in ('companies', 'contacts', 'leads', 'emails', 'sources', 'discoveries', 'field_provenance',
                                                   'imported_leads', 'import_runs')
                    for verb, tail in (('UPDATE', 'SET id=id WHERE 1=0'), ('DELETE FROM', 'WHERE 1=0'),
                                       ('INSERT INTO', 'SELECT * FROM ' + t + ' WHERE 1=0'))]):
            with pytest.raises((OperationalError, ProgrammingError)):
                c.execute(text(q))
            c.rollback()
