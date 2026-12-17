# Veritos CRM

FastAPI + MariaDB back end, React 19 + Astryx + StyleX front end.

## Folders
- `backend/`: API, database models, migrations, scripts, tests
- `frontend/`: web app, unit and browser tests
- `lead-scraper/`: lead collection scripts
- `docs/`: design notes, stage reports, screenshots

## Not in this repository (public)
Passwords (`.env`), database backups and the lead data. Copy `.env.example` to `.env` and fill it in.

## Setup
```
cd backend
pip install fastapi uvicorn sqlalchemy alembic pymysql argon2-cffi python-dotenv pytest httpx
python -m alembic upgrade head
python scripts/import_verified_leads.py    # needs the source lead database
python scripts/create_db_app_user.py
python scripts/create_admin.py
python -m uvicorn app.main:app --port 8000

cd ../frontend
npm install
npx vite                                    # http://localhost:5173
```
