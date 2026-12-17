"""stage 3 lead work tables (status, assignment, notes)

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None
DT = mysql.DATETIME(fsp=6)


def upgrade():
    op.create_table('lead_states',
                    sa.Column('lead_id', sa.Integer(), sa.ForeignKey('leads.id'), primary_key=True, autoincrement=False),
                    sa.Column('status', sa.String(20), nullable=False),
                    sa.Column('assigned_to', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
                    sa.Column('updated_at', DT, nullable=True),
                    sa.Column('updated_by', sa.Integer(), sa.ForeignKey('users.id'), nullable=True))
    op.create_index('ix_lead_states_status', 'lead_states', ['status'])
    op.create_index('ix_lead_states_assigned_to', 'lead_states', ['assigned_to'])
    op.create_table('lead_notes',
                    sa.Column('id', sa.Integer(), primary_key=True),
                    sa.Column('lead_id', sa.Integer(), sa.ForeignKey('leads.id'), nullable=False),
                    sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
                    sa.Column('body', sa.Text(), nullable=False),
                    sa.Column('created_at', DT, nullable=False))
    op.create_index('ix_lead_notes_lead_id', 'lead_notes', ['lead_id'])


def downgrade():
    op.drop_table('lead_notes')
    op.drop_table('lead_states')
