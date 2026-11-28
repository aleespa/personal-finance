"""books

Revision ID: 0001
Revises:
"""
from alembic import op

from personal_finance.db.tables import metadata

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The first migration creates the schema as defined in tables.py.
    metadata.create_all(op.get_bind())


def downgrade() -> None:
    metadata.drop_all(op.get_bind())
