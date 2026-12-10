"""record whether a dataset's identifiers were pseudonymized

Revision ID: c3d8f0a6b241
Revises: b7c1e4a2d915
Create Date: 2026-12-10 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d8f0a6b241'
down_revision: Union[str, None] = 'b7c1e4a2d915'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing datasets were stored as uploaded.
    op.add_column(
        'uploaded_datasets',
        sa.Column('pseudonymized', sa.Boolean(), nullable=False,
                  server_default=sa.false()),
    )


def downgrade() -> None:
    with op.batch_alter_table('uploaded_datasets') as batch_op:
        batch_op.drop_column('pseudonymized')
