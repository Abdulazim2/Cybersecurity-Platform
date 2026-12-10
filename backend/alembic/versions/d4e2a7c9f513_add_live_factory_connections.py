"""live factory connections: data type per connection, live datasets

Revision ID: d4e2a7c9f513
Revises: c3d8f0a6b241
Create Date: 2026-12-10 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4e2a7c9f513'
down_revision: Union[str, None] = 'c3d8f0a6b241'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing sensors send network traffic events.
    with op.batch_alter_table('factory_sensors') as batch_op:
        batch_op.add_column(sa.Column(
            'data_type', sa.String(length=50), nullable=False,
            server_default='traffic_logs'))
        batch_op.add_column(sa.Column(
            'token_hint', sa.String(length=8), nullable=True))
        batch_op.add_column(sa.Column(
            'records_received', sa.BigInteger(), nullable=False,
            server_default='0'))

    # Existing datasets were uploaded as files.
    with op.batch_alter_table('uploaded_datasets') as batch_op:
        # Live data has no uploading user.
        batch_op.alter_column(
            'uploaded_by', existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(sa.Column(
            'source', sa.String(length=10), nullable=False,
            server_default='upload'))
        batch_op.add_column(sa.Column(
            'sensor_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column(
            'live_window_start', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(
            'fk_uploaded_datasets_sensor_id', 'factory_sensors',
            ['sensor_id'], ['id'])
        batch_op.create_index(
            'ix_uploaded_datasets_sensor_id', ['sensor_id'])


def downgrade() -> None:
    with op.batch_alter_table('uploaded_datasets') as batch_op:
        batch_op.drop_index('ix_uploaded_datasets_sensor_id')
        batch_op.drop_constraint(
            'fk_uploaded_datasets_sensor_id', type_='foreignkey')
        batch_op.drop_column('live_window_start')
        batch_op.drop_column('sensor_id')
        batch_op.drop_column('source')
        # Fails while live datasets exist: they have no uploading user.
        batch_op.alter_column(
            'uploaded_by', existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table('factory_sensors') as batch_op:
        batch_op.drop_column('records_received')
        batch_op.drop_column('token_hint')
        batch_op.drop_column('data_type')
