"""add multi tenant agency sources notifications and lead fields

Revision ID: 038f65e0959c
Revises: f34df8253d50
Create Date: 2026-12-21 22:28:15.959320

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '038f65e0959c'
down_revision: Union[str, Sequence[str], None] = 'f34df8253d50'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema while preserving existing leads and seeding default agency."""
    op.create_table(
        'agencies',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('slug', sa.String(length=80), nullable=False),
        sa.Column('contact_email', sa.String(length=255), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='ACTIVE', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_agencies_id'), 'agencies', ['id'], unique=False)
    op.create_index(op.f('ix_agencies_slug'), 'agencies', ['slug'], unique=True)

    op.create_table(
        'lead_sources',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('agency_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('source_key', sa.String(length=50), nullable=False),
        sa.Column('source_type', sa.String(length=40), nullable=False),
        sa.Column('status', sa.String(length=20), server_default='ACTIVE', nullable=False),
        sa.Column('config_metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['agency_id'], ['agencies.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('agency_id', 'source_key', name='uq_lead_sources_agency_key'),
    )
    op.create_index(op.f('ix_lead_sources_agency_id'), 'lead_sources', ['agency_id'], unique=False)
    op.create_index(op.f('ix_lead_sources_id'), 'lead_sources', ['id'], unique=False)
    op.create_index(op.f('ix_lead_sources_source_key'), 'lead_sources', ['source_key'], unique=False)

    op.create_table(
        'lead_notifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('lead_id', sa.Integer(), nullable=False),
        sa.Column('agency_id', sa.Integer(), nullable=False),
        sa.Column('channel', sa.String(length=30), nullable=False),
        sa.Column('notification_type', sa.String(length=50), nullable=False),
        sa.Column('recipient', sa.String(length=255), nullable=True),
        sa.Column('status', sa.String(length=20), server_default='PENDING', nullable=False),
        sa.Column('idempotency_key', sa.String(length=120), nullable=False),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['agency_id'], ['agencies.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['lead_id'], ['leads.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_lead_notifications_agency_id'), 'lead_notifications', ['agency_id'], unique=False)
    op.create_index(op.f('ix_lead_notifications_id'), 'lead_notifications', ['id'], unique=False)
    op.create_index(op.f('ix_lead_notifications_idempotency_key'), 'lead_notifications', ['idempotency_key'], unique=True)
    op.create_index(op.f('ix_lead_notifications_lead_id'), 'lead_notifications', ['lead_id'], unique=False)
    op.create_index(op.f('ix_lead_notifications_status'), 'lead_notifications', ['status'], unique=False)

    # Seed default single-tenant workspace before adding FK on existing leads
    op.execute(
        sa.text(
            """
            INSERT INTO agencies (id, name, slug, contact_email, status)
            VALUES (1, 'Leadflow Demo Agency', 'default', 'team@leadflow.local', 'ACTIVE')
            """
        )
    )
    op.execute(
        sa.text(
            "SELECT setval(pg_get_serial_sequence('agencies', 'id'), COALESCE((SELECT MAX(id) FROM agencies), 1))"
        )
    )

    op.execute(
        sa.text(
            """
            INSERT INTO lead_sources (agency_id, name, source_key, source_type, status, config_metadata)
            VALUES
              (1, 'Hosted Inquiry Form', 'hosted_form', 'hosted_form', 'ACTIVE', '{"path": "/submit-inquiry"}'::jsonb),
              (1, 'Website Webhook', 'website_webhook', 'webhook', 'ACTIVE', '{"endpoint": "/api/v1/intake"}'::jsonb),
              (1, 'Embedded Inquiry Form', 'embedded_form', 'embed', 'ACTIVE', '{"path": "/embed/inquiry"}'::jsonb),
              (1, 'Website', 'website', 'channel', 'ACTIVE', '{}'::jsonb),
              (1, 'Webhook', 'webhook', 'webhook', 'ACTIVE', '{}'::jsonb),
              (1, 'Telegram Bot', 'telegram', 'channel', 'ACTIVE', '{}'::jsonb),
              (1, 'Email Intake', 'email', 'channel', 'ACTIVE', '{}'::jsonb),
              (1, 'Meta Lead Ads', 'meta_ads', 'planned', 'PLANNED', '{}'::jsonb),
              (1, 'Google Ads Lead Forms', 'google_ads', 'planned', 'PLANNED', '{}'::jsonb)
            """
        )
    )

    op.add_column('leads', sa.Column('agency_id', sa.Integer(), server_default='1', nullable=False))
    op.add_column('leads', sa.Column('source_id', sa.Integer(), nullable=True))
    op.add_column('leads', sa.Column('idempotency_key', sa.String(length=120), nullable=True))
    op.add_column('leads', sa.Column('company', sa.String(length=120), nullable=True))
    op.add_column('leads', sa.Column('industry', sa.String(length=100), nullable=True))
    op.add_column('leads', sa.Column('project_type', sa.String(length=100), nullable=True))
    op.add_column('leads', sa.Column('budget_currency', sa.String(length=10), server_default='INR', nullable=True))
    op.add_column('leads', sa.Column('timeline', sa.String(length=100), nullable=True))
    op.add_column('leads', sa.Column('additional_notes', sa.Text(), nullable=True))

    op.execute(
        sa.text(
            """
            UPDATE leads
            SET source_id = ls.id
            FROM lead_sources ls
            WHERE ls.agency_id = leads.agency_id
              AND LOWER(ls.source_key) = LOWER(leads.source)
            """
        )
    )

    op.create_index(op.f('ix_leads_agency_id'), 'leads', ['agency_id'], unique=False)
    op.create_index(op.f('ix_leads_source_id'), 'leads', ['source_id'], unique=False)
    op.create_unique_constraint('uq_leads_agency_idempotency', 'leads', ['agency_id', 'idempotency_key'])
    op.create_foreign_key(
        'fk_leads_agency_id_agencies',
        'leads',
        'agencies',
        ['agency_id'],
        ['id'],
        ondelete='CASCADE',
    )
    op.create_foreign_key(
        'fk_leads_source_id_lead_sources',
        'leads',
        'lead_sources',
        ['source_id'],
        ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    """Downgrade schema cleanly."""
    op.drop_constraint('fk_leads_source_id_lead_sources', 'leads', type_='foreignkey')
    op.drop_constraint('fk_leads_agency_id_agencies', 'leads', type_='foreignkey')
    op.drop_constraint('uq_leads_agency_idempotency', 'leads', type_='unique')
    op.drop_index(op.f('ix_leads_source_id'), table_name='leads')
    op.drop_index(op.f('ix_leads_agency_id'), table_name='leads')
    op.drop_column('leads', 'additional_notes')
    op.drop_column('leads', 'timeline')
    op.drop_column('leads', 'budget_currency')
    op.drop_column('leads', 'project_type')
    op.drop_column('leads', 'industry')
    op.drop_column('leads', 'company')
    op.drop_column('leads', 'idempotency_key')
    op.drop_column('leads', 'source_id')
    op.drop_column('leads', 'agency_id')
    op.drop_index(op.f('ix_lead_notifications_status'), table_name='lead_notifications')
    op.drop_index(op.f('ix_lead_notifications_lead_id'), table_name='lead_notifications')
    op.drop_index(op.f('ix_lead_notifications_idempotency_key'), table_name='lead_notifications')
    op.drop_index(op.f('ix_lead_notifications_id'), table_name='lead_notifications')
    op.drop_index(op.f('ix_lead_notifications_agency_id'), table_name='lead_notifications')
    op.drop_table('lead_notifications')
    op.drop_index(op.f('ix_lead_sources_source_key'), table_name='lead_sources')
    op.drop_index(op.f('ix_lead_sources_id'), table_name='lead_sources')
    op.drop_index(op.f('ix_lead_sources_agency_id'), table_name='lead_sources')
    op.drop_table('lead_sources')
    op.drop_index(op.f('ix_agencies_slug'), table_name='agencies')
    op.drop_index(op.f('ix_agencies_id'), table_name='agencies')
    op.drop_table('agencies')
