"""single company: one companies row, no company_id on other tables

The company keeps its row and its id. The id is part of every pseudonymized
IP address and username, so renumbering it would break matching with stored
data.

The migration stops before making any change when the database holds more
than one company or more than three active factories; those must be resolved
first. With one company, every company_id holds the same value, so dropping
the columns loses nothing: downgrade() restores them from the company row.

Revision ID: e5f3b8d1a624
Revises: d4e2a7c9f513
Create Date: 2026-12-26 17:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'e5f3b8d1a624'
down_revision: Union[str, None] = 'd4e2a7c9f513'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MAX_ACTIVE_FACTORIES = 3

# table -> whether company_id is indexed
TABLES = {
    'users': False,
    'factories': False,
    'network_events': True,
    'uploaded_datasets': True,
    'predictions': True,
    'notifications': True,
    'security_alerts': True,
}


def check_existing_data(connection) -> None:
    companies = connection.execute(
        sa.text('SELECT id, name FROM companies ORDER BY id')).all()

    if len(companies) > 1:
        listing = ', '.join(f'{row.id} ({row.name})' for row in companies)
        raise RuntimeError(
            f'Found {len(companies)} companies: {listing}. '
            'Keep one company before running this migration. '
            'Nothing was changed.')

    active = connection.execute(
        sa.text('SELECT count(*) FROM factories WHERE is_active')).scalar()

    if active > MAX_ACTIVE_FACTORIES:
        raise RuntimeError(
            f'Found {active} active factories; at most '
            f'{MAX_ACTIVE_FACTORIES} are allowed. Deactivate the others '
            'before running this migration. Nothing was changed.')


def upgrade() -> None:
    # Offline mode (--sql) has no connection to check.
    if not op.get_context().as_sql:
        check_existing_data(op.get_bind())

    # A new installation gets its company here: no API creates one.
    op.execute(
        "INSERT INTO companies (name) SELECT 'Company' "
        'WHERE NOT EXISTS (SELECT 1 FROM companies)')

    # Every row has the same index value, so a second row is rejected.
    op.execute(
        'CREATE UNIQUE INDEX uq_companies_single_row ON companies ((1))')

    for table, indexed in TABLES.items():
        if indexed:
            op.drop_index(f'ix_{table}_company_id', table_name=table)

        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column('company_id')


def downgrade() -> None:
    for table, indexed in TABLES.items():
        op.add_column(
            table, sa.Column('company_id', sa.Integer(), nullable=True))
        op.execute(
            f'UPDATE {table} SET company_id = (SELECT id FROM companies)')

        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                'company_id', existing_type=sa.Integer(), nullable=False)
            batch_op.create_foreign_key(
                f'{table}_company_id_fkey', 'companies',
                ['company_id'], ['id'])

        if indexed:
            op.create_index(
                f'ix_{table}_company_id', table, ['company_id'])

    op.execute('DROP INDEX uq_companies_single_row')
