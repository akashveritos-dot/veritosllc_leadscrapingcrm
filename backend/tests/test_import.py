import re, subprocess
from datetime import datetime
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError
from app import config, importer
from conftest import TEST_URL, BACKEND

SRC = config.env('SOURCE_DATABASE_URL')
eng = lambda: create_engine(TEST_URL)


def test_unit_helpers():
    assert importer.ist_to_utc('2026-12-17 20:59 IST') == (datetime(2026, 12, 17, 15, 29), 'batch')
    assert importer.ist_to_utc('Not recorded') == (None, 'unknown')
    assert importer.dedupe_key('The Acme Co, LLC') == importer.dedupe_key('acme') == 'acme'
    assert importer.parse_breakdown('Fit 22/25 (retail) · Size 8/20 (size not known)') == [
        dict(area='Fit', points=22, max=25, reason='retail'), dict(area='Size', points=8, max=20, reason='size not known')]
    assert importer.emails_of('a@x.com, b@y.com, ') == ['a@x.com', 'b@y.com']


def test_all_rows_imported_and_verified(imported):
    assert imported['problems'] == []
    assert imported['rows_read'] == 1633
    c = imported['counts']
    assert c['imported_leads'] == c['companies'] == c['leads'] == c['discoveries'] == 1633
    assert c['emails'] == imported['stats']['email_drafts'] == 776


def test_field_level_match_independent(imported):
    """Second, independent comparison of every column of every row."""
    cols = ','.join(['id'] + importer.COLS)
    with create_engine(SRC).connect() as a, eng().connect() as b:
        src = a.execute(text(f'SELECT {cols} FROM florida_leads ORDER BY id')).all()
        dst = b.execute(text(f'SELECT {cols} FROM imported_leads ORDER BY id')).all()
    assert [tuple(r) for r in src] == [tuple(r) for r in dst]


def test_original_ids_scores_and_drafts_preserved(imported):
    with eng().connect() as c:
        assert c.execute(text('SELECT MIN(import_id), MAX(import_id), COUNT(DISTINCT import_id) FROM leads')).one() == (1, 1633, 1633)
        assert c.execute(text("SELECT COUNT(*) FROM leads WHERE score_source <> 'imported_baseline'")).scalar() == 0
        bad = c.execute(text('SELECT COUNT(*) FROM leads l JOIN imported_leads i ON i.id=l.import_id '
                             'WHERE l.score<>i.score OR l.strength<>i.strength OR l.research_notes<>i.what_they_may_need')).scalar()
        assert bad == 0
        bad = c.execute(text("SELECT COUNT(*) FROM emails e JOIN imported_leads i ON i.id=e.import_id "
                             "WHERE CONCAT('Subject: ', e.subject, '\n\n', e.body) <> i.email_draft OR e.status <> 'draft'")).scalar()
        assert bad == 0
        assert c.execute(text("SELECT COUNT(*) FROM contacts WHERE email IS NOT NULL AND email_status <> 'unverified'")).scalar() == 0


def test_imported_baseline_is_read_only(imported):
    for sql in ("UPDATE imported_leads SET score=0 WHERE id=1", "DELETE FROM imported_leads WHERE id=1"):
        with pytest.raises(OperationalError, match='read-only'):
            with eng().begin() as c:
                c.execute(text(sql))
    with eng().connect() as c:
        assert c.execute(text('SELECT COUNT(*) FROM imported_leads')).scalar() == 1633


def test_second_import_refused(imported):
    with pytest.raises(SystemExit, match='already completed'):
        importer.run_import(TEST_URL, SRC)


def test_source_table_unchanged(imported):
    assert imported['checksum_before'] == imported['checksum_after']


def test_no_duplicates(imported):
    assert imported['duplicates']['normalized name'] == 0
    with eng().connect() as c:
        assert c.execute(text('SELECT COUNT(*) - COUNT(DISTINCT dedupe_key) FROM companies')).scalar() == 0
        key = c.execute(text('SELECT dedupe_key FROM companies LIMIT 1')).scalar()
    with pytest.raises(IntegrityError):
        with eng().begin() as c:
            c.execute(text("INSERT INTO companies (name, dedupe_key, website_status, created_at, updated_at) "
                           "VALUES ('dup', :k, 'none_found', NOW(), NOW())"), {'k': key})


def test_timestamps_are_batch_not_exact(imported):
    with eng().connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM leads WHERE first_found_precision='exact' OR last_researched_precision='exact'")).scalar() == 0
        row = c.execute(text("SELECT i.first_found_ist, l.first_found_at FROM leads l JOIN imported_leads i ON i.id=l.import_id "
                             "WHERE i.first_found_ist LIKE '% IST' LIMIT 1")).one()
    assert importer.ist_to_utc(row[0])[0] == row[1]


def test_api(imported):
    from app.main import app
    cl = TestClient(app)
    assert cl.get('/api/health').json() == {'status': 'ok'}
    assert cl.get('/api/import/report').status_code == 401  # Stage 2: login required
    from app.main import import_report
    r = import_report(ctx=None)
    assert r['status'] == 'done' and r['rows_imported'] == 1633 and r['by_list'] == {'top600': 600, 'overflow': 1033}


def test_no_secrets_in_source():
    files = subprocess.run(['git', 'ls-files', '--others', '--cached', '--exclude-standard'], cwd=BACKEND.parent, capture_output=True, text=True).stdout.split()
    assert '.env' not in files
    for f in files:
        if f.endswith(('.py', '.ts', '.tsx', '.ini', '.md', '.json', '.example')):
            s = (BACKEND.parent / f).read_text(encoding='utf-8', errors='ignore')
            assert not re.search(r'mysql\+pymysql://\w+:(?!PASSWORD@)[^@]+@', s), f
            assert not re.search(r'(api[_-]?key|secret|password)\s*=\s*["\'][^"\']{6,}', s, re.I), f
