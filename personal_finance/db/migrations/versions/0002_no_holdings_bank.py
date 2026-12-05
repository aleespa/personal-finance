"""Investments belong to their accounts: drop the Holdings bank row and its column.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM banks WHERE holdings")
    op.drop_column("banks", "holdings")


def downgrade() -> None:
    op.add_column("banks", sa.Column("holdings", sa.Boolean, nullable=False, server_default=sa.false()))
