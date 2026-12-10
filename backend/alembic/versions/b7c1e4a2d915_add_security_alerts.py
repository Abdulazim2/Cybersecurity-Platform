"""add security alerts and their audit trail

Revision ID: b7c1e4a2d915
Revises: 9d78022be8ca
Create Date: 2026-12-10 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c1e4a2d915'
down_revision: Union[str, None] = '9d78022be8ca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Same label classes as app/services/risk_service.py at this revision.
ATTACK_LABELS = ("malicious", "attack", "intrusion", "threat", "critical")
SUSPICIOUS_LABELS = ("suspicious", "anomaly", "abnormal")


def _in_list(values):
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        'security_alerts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('company_id', sa.Integer(), nullable=False),
        sa.Column('factory_id', sa.Integer(), nullable=False),
        sa.Column('prediction_id', sa.Integer(), nullable=False),
        sa.Column('severity', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('status_note', sa.Text(), nullable=True),
        sa.Column('updated_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['company_id'], ['companies.id']),
        sa.ForeignKeyConstraint(['factory_id'], ['factories.id']),
        sa.ForeignKeyConstraint(['prediction_id'], ['predictions.id']),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('prediction_id'),
    )
    for column in ('id', 'company_id', 'factory_id', 'severity', 'status'):
        op.create_index(
            op.f(f'ix_security_alerts_{column}'),
            'security_alerts', [column], unique=False,
        )

    op.create_table(
        'security_alert_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('alert_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('from_status', sa.String(length=20), nullable=True),
        sa.Column('to_status', sa.String(length=20), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['alert_id'], ['security_alerts.id'],
                                ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    for column in ('id', 'alert_id'):
        op.create_index(
            op.f(f'ix_security_alert_events_{column}'),
            'security_alert_events', [column], unique=False,
        )

    # Existing flagged predictions become open alerts.
    label = "lower(trim(prediction_label))"
    op.execute(
        f"""
        INSERT INTO security_alerts
            (company_id, factory_id, prediction_id, severity, status,
             created_at)
        SELECT company_id, factory_id, id,
               CASE WHEN {label} IN ({_in_list(ATTACK_LABELS)})
                    THEN 'critical' ELSE 'warning' END,
               'open', created_at
        FROM predictions
        WHERE {label} IN ({_in_list(ATTACK_LABELS + SUSPICIOUS_LABELS)})
        """
    )
    op.execute(
        """
        INSERT INTO security_alert_events (alert_id, to_status, created_at)
        SELECT id, 'open', created_at FROM security_alerts
        """
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_security_alert_events_alert_id'),
                  table_name='security_alert_events')
    op.drop_index(op.f('ix_security_alert_events_id'),
                  table_name='security_alert_events')
    op.drop_table('security_alert_events')
    for column in ('status', 'severity', 'factory_id', 'company_id', 'id'):
        op.drop_index(op.f(f'ix_security_alerts_{column}'),
                      table_name='security_alerts')
    op.drop_table('security_alerts')
