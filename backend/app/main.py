import json, uuid
from fastapi import Depends, FastAPI, Request
from sqlalchemy import text
from . import config, routes_admin, routes_auth, routes_leads, routes_crm, routes_email
from .auth import Ctx, current, require
from .db import engine

dev = config.DEV_MODE
app = FastAPI(title='Veritos CRM API', docs_url='/api/docs' if dev else None, redoc_url=None, openapi_url='/api/openapi.json' if dev else None)
app.include_router(routes_auth.router)
app.include_router(routes_admin.router)
app.include_router(routes_leads.router)
app.include_router(routes_crm.router)
app.include_router(routes_email.router)


@app.middleware('http')
async def headers(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())  # server-generated only
    r = await call_next(request)
    r.headers.update({'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'same-origin',
                      'X-Request-ID': request.state.request_id})
    if request.url.path.startswith('/api'):
        r.headers['Cache-Control'] = 'no-store'
    return r
TABLES = ('imported_leads', 'companies', 'contacts', 'leads', 'emails', 'discoveries', 'sources', 'field_provenance')


@app.get('/api/health')
def health():
    return {'status': 'ok'}


@app.get('/api/health/details')
def health_details(ctx: Ctx = Depends(current)):
    with engine.connect() as c:
        return {'status': 'ok', 'database': c.execute(text('SELECT DATABASE()')).scalar(), 'server': c.execute(text('SELECT VERSION()')).scalar()}


@app.get('/api/import/report')
def import_report(ctx: Ctx = Depends(require('import.read'))):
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
