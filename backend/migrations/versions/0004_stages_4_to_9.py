"""stages 4-9: settings, CRM scores, tasks, communications, AI providers, agent runs, drafts, research, prospects

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision, down_revision, branch_labels, depends_on = '0004', '0003', None, None
DT = mysql.DATETIME(fsp=6)
FK = sa.ForeignKey


def upgrade():
    c = sa.Column
    op.create_table('app_settings', c('key', sa.String(60), primary_key=True), c('value_json', sa.Text, nullable=False),
                    c('updated_at', DT, nullable=False), c('updated_by', sa.Integer, FK('users.id')))
    op.create_table('lead_scores', c('lead_id', sa.Integer, FK('leads.id'), primary_key=True, autoincrement=False),
                    c('score', sa.Integer, nullable=False), c('strength', sa.String(20), nullable=False),
                    c('breakdown_json', sa.Text, nullable=False), c('scored_at', DT, nullable=False))
    op.create_table('tasks', c('id', sa.Integer, primary_key=True), c('lead_id', sa.Integer, FK('leads.id'), nullable=False, index=True),
                    c('title', sa.String(300), nullable=False), c('kind', sa.String(20), nullable=False),
                    c('due_at', DT, nullable=False, index=True), c('done_at', DT),
                    c('assigned_to', sa.Integer, FK('users.id'), index=True), c('created_by', sa.Integer, FK('users.id'), nullable=False),
                    c('created_at', DT, nullable=False))
    op.create_table('communications', c('id', sa.Integer, primary_key=True),
                    c('lead_id', sa.Integer, FK('leads.id'), nullable=False, index=True),
                    c('kind', sa.String(20), nullable=False), c('direction', sa.String(5), nullable=False),
                    c('subject', sa.String(300)), c('body', sa.Text), c('at', DT, nullable=False),
                    c('user_id', sa.Integer, FK('users.id'), nullable=False))
    op.create_table('ai_providers', c('id', sa.Integer, primary_key=True), c('kind', sa.String(30), nullable=False),
                    c('label', sa.String(100), nullable=False), c('model', sa.String(100), nullable=False),
                    c('base_url', sa.String(300)), c('key_encrypted', sa.Text, nullable=False), c('key_hint', sa.String(10), nullable=False),
                    c('is_default', sa.Boolean, nullable=False), c('created_at', DT, nullable=False))
    op.create_table('agent_runs', c('id', sa.Integer, primary_key=True), c('user_id', sa.Integer, FK('users.id'), nullable=False, index=True),
                    c('prompt', sa.Text, nullable=False), c('status', sa.String(10), nullable=False), c('mode', sa.String(10), nullable=False),
                    c('answer', sa.Text), c('steps_json', sa.Text), c('leads_json', sa.Text), c('proposals_json', sa.Text),
                    c('created_at', DT, nullable=False))
    op.create_table('drafts', c('id', sa.Integer, primary_key=True), c('lead_id', sa.Integer, FK('leads.id'), nullable=False, index=True),
                    c('to_email', sa.String(320)), c('subject', sa.Text, nullable=False), c('body', sa.Text, nullable=False),
                    c('mode', sa.String(30), nullable=False), c('status', sa.String(20), nullable=False, index=True),
                    c('generated_by', sa.String(10), nullable=False), c('facts_json', sa.Text),
                    c('created_by', sa.Integer, FK('users.id'), nullable=False), c('approved_by', sa.Integer, FK('users.id')),
                    c('created_at', DT, nullable=False), c('updated_at', DT, nullable=False))
    op.create_table('research_runs', c('id', sa.Integer, primary_key=True), c('lead_id', sa.Integer, FK('leads.id'), nullable=False, index=True),
                    c('url', sa.String(500), nullable=False), c('status', sa.String(10), nullable=False), c('error', sa.String(300)),
                    c('result_json', sa.Text), c('at', DT, nullable=False), c('user_id', sa.Integer, FK('users.id'), nullable=False))
    op.create_table('prospects', c('id', sa.Integer, primary_key=True), c('osm_id', sa.String(30), nullable=False, unique=True),
                    c('name', sa.String(300), nullable=False), c('category', sa.String(60), nullable=False), c('city', sa.String(120)),
                    c('phone', sa.String(60)), c('email', sa.String(320)), c('website', sa.String(500)), c('address', sa.Text),
                    c('source_url', sa.String(300)), c('status', sa.String(10), nullable=False, index=True),
                    c('duplicate_of_lead', sa.Integer, FK('leads.id')), c('found_at', DT, nullable=False))


def downgrade():
    for t in ('prospects', 'research_runs', 'drafts', 'agent_runs', 'ai_providers', 'communications', 'tasks', 'lead_scores', 'app_settings'):
        op.drop_table(t)
