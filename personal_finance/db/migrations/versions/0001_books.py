"""books

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _book_fk() -> sa.ForeignKey:
    return sa.ForeignKey("books.id", ondelete="CASCADE")


def upgrade() -> None:
    op.create_table(
        "books",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "updates",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("as_of", sa.Date, nullable=False),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_name", sa.Text, nullable=True),
        sa.Column("file_bytes", sa.LargeBinary, nullable=True),
        sa.UniqueConstraint("book_id", "seq"),
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
        sa.Column("account_uid", UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", sa.Text, nullable=False),
        sa.Column("bank", sa.Text, nullable=True),
        sa.Column("account_number", sa.Text, nullable=True),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("currency", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=True),
        sa.Column("closed_date", sa.Date, nullable=True),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("valid_from", sa.Integer, nullable=False),
        sa.Column("valid_to", sa.Integer, nullable=True),
    )
    op.create_table(
        "entries",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
        sa.Column("account_uid", UUID(as_uuid=True), nullable=False),
        sa.Column("date", sa.DateTime, nullable=False),
        sa.Column("balance", sa.Double, nullable=False),
        sa.Column("transaction_number", sa.Double, nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("amount", sa.Double, nullable=True),
        sa.Column("external_id", sa.Text, nullable=True),
        sa.Column("raw", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("trade_isin", sa.Text, nullable=True),
        sa.Column("trade_name", sa.Text, nullable=True),
        sa.Column("trade_type", sa.Text, nullable=True),
        sa.Column("trade_shares", sa.Double, nullable=True),
        sa.Column("trade_price", sa.Double, nullable=True),
        sa.Column("trade_amount", sa.Double, nullable=True),
        sa.Column("valid_from", sa.Integer, nullable=False),
        sa.Column("valid_to", sa.Integer, nullable=True),
    )
    op.create_index("ix_entries_book_valid_from", "entries", ["book_id", "valid_from"])
    op.create_index("ix_entries_book_valid_to", "entries", ["book_id", "valid_to"])
    op.create_table(
        "tickers",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
        sa.Column("isin", sa.Text, nullable=False),
        sa.Column("yf_name", sa.Text, nullable=False),
        sa.Column("valid_from", sa.Integer, nullable=False),
        sa.Column("valid_to", sa.Integer, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("tickers")
    op.drop_index("ix_entries_book_valid_to", table_name="entries")
    op.drop_index("ix_entries_book_valid_from", table_name="entries")
    for name in ("entries", "accounts", "updates", "books"):
        op.drop_table(name)
