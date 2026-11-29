"""coverage blocks

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "blocks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "book_id", UUID(as_uuid=True), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("account_uid", UUID(as_uuid=True), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("end_date", sa.Date, nullable=False),
        sa.Column("assumed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("origin_update", sa.Integer, nullable=False),
        sa.Column("valid_from", sa.Integer, nullable=False),
        sa.Column("valid_to", sa.Integer, nullable=True),
    )
    op.create_index("ix_blocks_book_valid_from", "blocks", ["book_id", "valid_from"])
    op.create_index("ix_blocks_book_valid_to", "blocks", ["book_id", "valid_to"])
    # Existing Books: one assumed block per account row, from its first entry to its last entry or
    # closed date, whichever is later. Only entries whose validity overlaps the row's count.
    op.execute(
        """
        INSERT INTO blocks (
            book_id, account_uid, start_date, end_date, assumed, origin_update, valid_from, valid_to
        )
        SELECT a.book_id, a.account_uid, MIN(e.date)::date, GREATEST(MAX(e.date)::date, a.closed_date), true,
               a.valid_from, a.valid_from, a.valid_to
        FROM accounts a
        JOIN entries e ON e.book_id = a.book_id AND e.account_uid = a.account_uid
            AND e.valid_from < COALESCE(a.valid_to, 2147483647)
            AND COALESCE(e.valid_to, 2147483647) > a.valid_from
        GROUP BY a.id, a.book_id, a.account_uid, a.closed_date, a.valid_from, a.valid_to
        """
    )


def downgrade() -> None:
    op.drop_index("ix_blocks_book_valid_to", table_name="blocks")
    op.drop_index("ix_blocks_book_valid_from", table_name="blocks")
    op.drop_table("blocks")
