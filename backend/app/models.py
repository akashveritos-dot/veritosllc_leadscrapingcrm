"""Stage 1 tables. All datetimes are UTC (naive DATETIME(6), UTC by convention, enforced in code).
time_precision: 'exact' | 'batch' (save time of a collection batch) | 'unknown'."""
from datetime import datetime, timezone
from sqlalchemy import (Boolean, CHAR, Column, ForeignKey, Integer, String, Text, Index)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.dialects.mysql import DATETIME


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


DT = DATETIME(fsp=6)


class ImportRun(Base):
    __tablename__ = 'import_runs'
    id = Column(Integer, primary_key=True)
    source = Column(String(200), nullable=False)
    source_checksum_before = Column(String(40))
    source_checksum_after = Column(String(40))
    rows_read = Column(Integer)
    rows_imported = Column(Integer)
    status = Column(String(20), nullable=False)  # running | done | failed
    backup_before = Column(Text)
    backup_after = Column(Text)
    report_json = Column(Text)
    started_at = Column(DT, nullable=False, default=utcnow)
    finished_at = Column(DT)


class ImportedLead(Base):
    """Verbatim, read-only copy of crm_veritosllc_leads.florida_leads. id = original id.
    UPDATE and DELETE are blocked by database triggers (see migration 0001)."""
    __tablename__ = 'imported_leads'
    id = Column(Integer, primary_key=True, autoincrement=False)
    tab = Column(Text); keyword = Column(Text); company = Column(Text); score = Column(Integer)
    strength = Column(Text); why_score = Column(Text); founder_owner = Column(Text); email = Column(Text)
    phone = Column(Text); website = Column(Text); maps_url = Column(Text); location = Column(Text)
    what_they_may_need = Column(Text); email_draft = Column(Text); first_found_ist = Column(Text)
    last_researched_ist = Column(Text); original_search = Column(Text); source_url = Column(Text); data_notes = Column(Text)
    row_sha256 = Column(CHAR(64), nullable=False)
    import_run_id = Column(Integer, ForeignKey('import_runs.id'), nullable=False)
    imported_at = Column(DT, nullable=False, default=utcnow)


class Source(Base):
    __tablename__ = 'sources'
    id = Column(Integer, primary_key=True)
    kind = Column(String(20), nullable=False)  # dot | osm | website | sheet | sunbiz | manual
    url = Column(Text)
    ref_id = Column(String(100))
    label = Column(Text)
    collected_at = Column(DT)
    time_precision = Column(String(10), nullable=False, default='unknown')
    import_id = Column(Integer, ForeignKey('imported_leads.id'))


class Company(Base):
    __tablename__ = 'companies'
    id = Column(Integer, primary_key=True)
    import_id = Column(Integer, ForeignKey('imported_leads.id'), unique=True)
    name = Column(String(300), nullable=False)
    dedupe_key = Column(String(300), nullable=False, unique=True)
    industry = Column(String(200))
    website = Column(String(500))
    website_status = Column(String(20), nullable=False)  # checked | none_found
    phone = Column(String(40))
    address = Column(Text)
    street = Column(String(300)); city = Column(String(120)); state = Column(String(2)); zip = Column(String(10))
    maps_url = Column(Text)
    vehicles = Column(Integer); drivers = Column(Integer)
    employee_count = Column(Integer)  # not known for imported records
    created_at = Column(DT, nullable=False, default=utcnow)
    updated_at = Column(DT, nullable=False, default=utcnow, onupdate=utcnow)


class Contact(Base):
    __tablename__ = 'contacts'
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    import_id = Column(Integer, ForeignKey('imported_leads.id'))
    name = Column(String(200)); title = Column(String(200))
    email = Column(String(320))
    email_status = Column(String(20))  # unverified | valid | invalid | bounced (NULL when no email)
    is_decision_maker = Column(Boolean, nullable=False, default=False)
    role_confirmed = Column(Boolean, nullable=False, default=False)
    source_id = Column(Integer, ForeignKey('sources.id'))
    created_at = Column(DT, nullable=False, default=utcnow)


class Discovery(Base):
    __tablename__ = 'discoveries'
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, index=True)
    import_id = Column(Integer, ForeignKey('imported_leads.id'))
    keyword = Column(String(200)); search_query = Column(Text); location = Column(Text)
    source_id = Column(Integer, ForeignKey('sources.id'))
    discovered_at = Column(DT)
    time_precision = Column(String(10), nullable=False, default='unknown')


class FieldProvenance(Base):
    __tablename__ = 'field_provenance'
    id = Column(Integer, primary_key=True)
    entity_type = Column(String(30), nullable=False)
    entity_id = Column(Integer, nullable=False)
    field = Column(String(60), nullable=False)
    value = Column(Text)
    status = Column(String(15), nullable=False)  # verified | public | estimated | ai_inferred | missing | outdated
    source_id = Column(Integer, ForeignKey('sources.id'))
    collected_at = Column(DT)
    time_precision = Column(String(10), nullable=False, default='unknown')
    __table_args__ = (Index('ix_prov_entity', 'entity_type', 'entity_id'),)


class Lead(Base):
    __tablename__ = 'leads'
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey('companies.id'), nullable=False, unique=True)
    import_id = Column(Integer, ForeignKey('imported_leads.id'), unique=True)
    list_name = Column(String(20))  # top600 | overflow
    score = Column(Integer); strength = Column(String(20))
    score_breakdown_json = Column(Text)
    score_source = Column(String(30))  # imported_baseline: never auto-rescored
    research_notes = Column(Text); data_notes = Column(Text)
    research_status = Column(String(20), nullable=False, default='researched')
    first_found_at = Column(DT); first_found_precision = Column(String(10), nullable=False, default='unknown')
    last_researched_at = Column(DT); last_researched_precision = Column(String(10), nullable=False, default='unknown')
    created_at = Column(DT, nullable=False, default=utcnow)


class Email(Base):
    __tablename__ = 'emails'
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey('leads.id'), nullable=False, index=True)
    import_id = Column(Integer, ForeignKey('imported_leads.id'))
    to_email = Column(String(320))
    subject = Column(Text); body = Column(Text)
    mode = Column(String(30)); status = Column(String(20), nullable=False)  # draft (imported) .. sent
    provider = Column(String(40))
    created_at = Column(DT, nullable=False, default=utcnow)
    updated_at = Column(DT, nullable=False, default=utcnow, onupdate=utcnow)


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    email = Column(String(320), nullable=False, unique=True)  # stored lower-case
    name = Column(String(200), nullable=False)
    password_hash = Column(String(200), nullable=False)
    role = Column(String(20), nullable=False)  # admin | manager | sales | viewer
    is_active = Column(Boolean, nullable=False, default=True)
    must_change_password = Column(Boolean, nullable=False, default=True)
    failed_logins = Column(Integer, nullable=False, default=0)
    locked_until = Column(DT)
    last_login_at = Column(DT)
    created_at = Column(DT, nullable=False, default=utcnow)
    updated_at = Column(DT, nullable=False, default=utcnow, onupdate=utcnow)


class UserSession(Base):
    __tablename__ = 'sessions'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    token_sha256 = Column(CHAR(64), nullable=False, unique=True)
    csrf_token = Column(String(64), nullable=False)
    created_at = Column(DT, nullable=False, default=utcnow)
    last_seen_at = Column(DT, nullable=False, default=utcnow)
    expires_at = Column(DT, nullable=False)
    revoked_at = Column(DT)
    ip = Column(String(64))
    user_agent = Column(String(400))


class AuditLog(Base):
    """Append-only: UPDATE and DELETE are blocked by triggers (migration 0002)."""
    __tablename__ = 'audit_log'
    id = Column(Integer, primary_key=True)
    at = Column(DT, nullable=False, default=utcnow, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    action = Column(String(60), nullable=False, index=True)
    entity_type = Column(String(40))
    entity_id = Column(String(64))
    before_json = Column(Text)
    after_json = Column(Text)
    ip = Column(String(64))
    user_agent = Column(String(400))
    request_id = Column(String(36))


# --- Stage 3: CRM work lives here, never in the imported tables -------------------------------------------------------
class LeadState(Base):
    """One row per lead once anyone changes it; no row means status 'new', unassigned."""
    __tablename__ = 'lead_states'
    lead_id = Column(Integer, ForeignKey('leads.id'), primary_key=True, autoincrement=False)
    status = Column(String(20), nullable=False, default='new', index=True)
    assigned_to = Column(Integer, ForeignKey('users.id'), index=True)
    updated_at = Column(DT)
    updated_by = Column(Integer, ForeignKey('users.id'))


class LeadNote(Base):
    """Append-only for the app (SELECT, INSERT grants only)."""
    __tablename__ = 'lead_notes'
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey('leads.id'), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DT, nullable=False, default=utcnow)


# --- Stages 4-9 ---------------------------------------------------------------------------------------------------------
class AppSetting(Base):
    __tablename__ = 'app_settings'
    key = Column(String(60), primary_key=True)
    value_json = Column(Text, nullable=False)
    updated_at = Column(DT, nullable=False, default=utcnow)
    updated_by = Column(Integer, ForeignKey('users.id'))


class LeadScore(Base):
    """CRM score (separate from the imported baseline score in leads.score)."""
    __tablename__ = 'lead_scores'
    lead_id = Column(Integer, ForeignKey('leads.id'), primary_key=True, autoincrement=False)
    score = Column(Integer, nullable=False); strength = Column(String(20), nullable=False)
    breakdown_json = Column(Text, nullable=False)
    scored_at = Column(DT, nullable=False, default=utcnow)


class Task(Base):
    __tablename__ = 'tasks'
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey('leads.id'), nullable=False, index=True)
    title = Column(String(300), nullable=False)
    kind = Column(String(20), nullable=False, default='follow_up')
    due_at = Column(DT, nullable=False, index=True)
    done_at = Column(DT)
    assigned_to = Column(Integer, ForeignKey('users.id'), index=True)
    created_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    created_at = Column(DT, nullable=False, default=utcnow)


class Communication(Base):
    __tablename__ = 'communications'
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey('leads.id'), nullable=False, index=True)
    kind = Column(String(20), nullable=False); direction = Column(String(5), nullable=False)
    subject = Column(String(300)); body = Column(Text)
    at = Column(DT, nullable=False, default=utcnow)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)


class AiProvider(Base):
    __tablename__ = 'ai_providers'
    id = Column(Integer, primary_key=True)
    kind = Column(String(30), nullable=False); label = Column(String(100), nullable=False)
    model = Column(String(100), nullable=False); base_url = Column(String(300))
    key_encrypted = Column(Text, nullable=False); key_hint = Column(String(10), nullable=False)
    is_default = Column(Boolean, nullable=False, default=False)
    created_at = Column(DT, nullable=False, default=utcnow)


class AgentRun(Base):
    __tablename__ = 'agent_runs'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    status = Column(String(10), nullable=False); mode = Column(String(10), nullable=False)
    answer = Column(Text)
    steps_json = Column(Text); leads_json = Column(Text); proposals_json = Column(Text)
    created_at = Column(DT, nullable=False, default=utcnow)


class Draft(Base):
    __tablename__ = 'drafts'
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey('leads.id'), nullable=False, index=True)
    to_email = Column(String(320)); subject = Column(Text, nullable=False); body = Column(Text, nullable=False)
    mode = Column(String(30), nullable=False); status = Column(String(20), nullable=False, default='draft', index=True)
    generated_by = Column(String(10), nullable=False); facts_json = Column(Text)
    created_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    approved_by = Column(Integer, ForeignKey('users.id'))
    created_at = Column(DT, nullable=False, default=utcnow)
    updated_at = Column(DT, nullable=False, default=utcnow, onupdate=utcnow)


class ResearchRun(Base):
    __tablename__ = 'research_runs'
    id = Column(Integer, primary_key=True)
    lead_id = Column(Integer, ForeignKey('leads.id'), nullable=False, index=True)
    url = Column(String(500), nullable=False); status = Column(String(10), nullable=False); error = Column(String(300))
    result_json = Column(Text)
    at = Column(DT, nullable=False, default=utcnow)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)


class Prospect(Base):
    __tablename__ = 'prospects'
    id = Column(Integer, primary_key=True)
    osm_id = Column(String(30), nullable=False, unique=True)
    name = Column(String(300), nullable=False); category = Column(String(60), nullable=False); city = Column(String(120))
    phone = Column(String(60)); email = Column(String(320)); website = Column(String(500)); address = Column(Text)
    source_url = Column(String(300))
    status = Column(String(10), nullable=False, default='new', index=True)
    duplicate_of_lead = Column(Integer, ForeignKey('leads.id'))
    found_at = Column(DT, nullable=False, default=utcnow)
