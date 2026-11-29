"""importers

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "importers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "book_id", UUID(as_uuid=True), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("importer_uid", UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("account_uid", UUID(as_uuid=True), nullable=True),
        sa.Column("routes", JSONB, nullable=True),
        sa.Column("valid_from", sa.Integer, nullable=False),
        sa.Column("valid_to", sa.Integer, nullable=True),
    )
    op.create_index("ix_importers_book_valid_from", "importers", ["book_id", "valid_from"])
    op.create_index("ix_importers_book_valid_to", "importers", ["book_id", "valid_to"])
    op.add_column("updates", sa.Column("importer_row", sa.Integer, nullable=True))


def downgrade() -> None:
    op.drop_column("updates", "importer_row")
    op.drop_index("ix_importers_book_valid_to", table_name="importers")
    op.drop_index("ix_importers_book_valid_from", table_name="importers")
    op.drop_table("importers")
