import json
from fastapi import FastAPI
from sqlalchemy import text
from .db import engine

app = FastAPI(title='Veritos CRM API')
TABLES = ('imported_leads', 'companies', 'contacts', 'leads', 'emails', 'discoveries', 'sources', 'field_provenance')


@app.get('/api/health')
def health():
    with engine.connect() as c:
        return {'status': 'ok', 'database': c.execute(text('SELECT DATABASE()')).scalar(), 'server': c.execute(text('SELECT VERSION()')).scalar()}


@app.get('/api/import/report')
def import_report():
    with engine.connect() as c:
        run = c.execute(text('SELECT * FROM import_runs ORDER BY id DESC LIMIT 1')).mappings().first()
        if not run:
            return {'status': 'not_imported'}
        counts = {t: c.execute(text(f'SELECT COUNT(*) FROM {t}')).scalar() for t in TABLES}
        by_list = dict(c.execute(text('SELECT list_name, COUNT(*) FROM leads GROUP BY list_name')).all())
        order = ['Very Strong', 'Strong', 'Moderate', 'Weak', 'Very Weak']
        st = dict(c.execute(text('SELECT strength, COUNT(*) FROM leads GROUP BY strength')).all())
        by_strength = {k: st[k] for k in sorted(st, key=lambda k: order.index(k) if k in order else 99)}
        industries = [dict(industry=i, leads=n) for i, n in c.execute(text(
            'SELECT CASE WHEN industry IS NULL OR industry = "Business" THEN "Not clear yet (check first)" ELSE industry END, COUNT(*) n FROM companies GROUP BY 1 ORDER BY n DESC LIMIT 12')).all()]
        precision = dict(c.execute(text('SELECT first_found_precision, COUNT(*) FROM leads GROUP BY 1')).all())
    rep = json.loads(run['report_json'] or '{}')
    iso = lambda d: d.isoformat(timespec='seconds') + 'Z' if d else None
    return {'status': run['status'], 'run_id': run['id'], 'source': run['source'], 'started_at': iso(run['started_at']),
            'finished_at': iso(run['finished_at']), 'rows_read': run['rows_read'], 'rows_imported': run['rows_imported'],
            'source_checksum_before': run['source_checksum_before'], 'source_checksum_after': run['source_checksum_after'],
            'problems': rep.get('problems', []), 'duplicates': rep.get('duplicates', {}), 'stats': rep.get('stats', {}),
            'counts': counts, 'by_list': by_list, 'by_strength': by_strength, 'top_industries': industries, 'time_precision': precision}
