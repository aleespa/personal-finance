"""banks

Banks become records: a versioned `banks` table, and accounts point at a bank by `bank_uid`
instead of storing its name. Existing names become banks with palette colours.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

from personal_finance.books.banks import banks_from_accounts

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "banks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "book_id", UUID(as_uuid=True), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("bank_uid", UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("color", sa.Text, nullable=False),
        sa.Column("holdings", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("valid_from", sa.Integer, nullable=False),
        sa.Column("valid_to", sa.Integer, nullable=True),
    )
    op.create_index("ix_banks_book_valid_from", "banks", ["book_id", "valid_from"])
    op.create_index("ix_banks_book_valid_to", "banks", ["book_id", "valid_to"])
    op.add_column("accounts", sa.Column("bank_uid", UUID(as_uuid=True), nullable=True))

    conn = op.get_bind()
    books = conn.execute(sa.text("SELECT id FROM books")).scalars().all()
    for book_id in books:
        accounts = [dict(r) for r in conn.execute(sa.text(
            "SELECT id, bank, position, valid_from, valid_to FROM accounts WHERE book_id = :b ORDER BY id"
        ), {"b": book_id}).mappings()]
        seqs = conn.execute(sa.text(
            "SELECT seq FROM updates WHERE book_id = :b AND undone_at IS NULL ORDER BY seq"
        ), {"b": book_id}).scalars().all()
        banks, accounts = banks_from_accounts(accounts, list(seqs))
        for bank in banks:
            conn.execute(sa.text(
                "INSERT INTO banks (book_id, bank_uid, name, color, holdings, valid_from, valid_to) "
                "VALUES (:book_id, :bank_uid, :name, :color, :holdings, :valid_from, :valid_to)"
            ), {"book_id": book_id, **bank})
        for account in accounts:
            if account["bank_uid"] is not None:
                conn.execute(sa.text("UPDATE accounts SET bank_uid = :u WHERE id = :id"),
                             {"u": account["bank_uid"], "id": account["id"]})
    op.drop_column("accounts", "bank")


def downgrade() -> None:
    op.add_column("accounts", sa.Column("bank", sa.Text, nullable=True))
    op.execute(
        "UPDATE accounts SET bank = banks.name FROM banks "
        "WHERE banks.book_id = accounts.book_id AND banks.bank_uid = accounts.bank_uid "
        "AND banks.valid_from <= accounts.valid_from "
        "AND (banks.valid_to IS NULL OR banks.valid_to > accounts.valid_from)"
    )
    op.drop_column("accounts", "bank_uid")
    op.drop_index("ix_banks_book_valid_to", table_name="banks")
    op.drop_index("ix_banks_book_valid_from", table_name="banks")
    op.drop_table("banks")
