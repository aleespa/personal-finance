import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID


def _book_fk() -> sa.ForeignKey:
    return sa.ForeignKey("books.id", ondelete="CASCADE")


metadata = sa.MetaData()

books = sa.Table(
    "books", metadata,
    sa.Column("id", UUID(as_uuid=True), primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

updates = sa.Table(
    "updates", metadata,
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
    sa.Column("importer_row", sa.Integer, nullable=True),  # importers.id an import used
    sa.UniqueConstraint("book_id", "seq"),
)

accounts = sa.Table(
    "accounts", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
    sa.Column("account_uid", UUID(as_uuid=True), nullable=False),
    sa.Column("account_id", sa.Text, nullable=False),
    sa.Column("bank_uid", UUID(as_uuid=True), nullable=True),
    sa.Column("account_number", sa.Text, nullable=True),
    sa.Column("type", sa.Text, nullable=False),
    sa.Column("currency", sa.Text, nullable=False),
    sa.Column("status", sa.Text, nullable=True),
    sa.Column("closed_date", sa.Date, nullable=True),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("valid_from", sa.Integer, nullable=False),
    sa.Column("valid_to", sa.Integer, nullable=True),
)

entries = sa.Table(
    "entries", metadata,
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
    sa.Index("ix_entries_book_valid_from", "book_id", "valid_from"),
    sa.Index("ix_entries_book_valid_to", "book_id", "valid_to"),
)

tickers = sa.Table(
    "tickers", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
    sa.Column("isin", sa.Text, nullable=False),
    sa.Column("yf_name", sa.Text, nullable=False),
    sa.Column("valid_from", sa.Integer, nullable=False),
    sa.Column("valid_to", sa.Integer, nullable=True),
)

blocks = sa.Table(
    "blocks", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
    sa.Column("account_uid", UUID(as_uuid=True), nullable=False),
    sa.Column("start_date", sa.Date, nullable=False),
    sa.Column("end_date", sa.Date, nullable=False),
    sa.Column("assumed", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("origin_update", sa.Integer, nullable=False),  # seq of the update that first added it
    sa.Column("valid_from", sa.Integer, nullable=False),
    sa.Column("valid_to", sa.Integer, nullable=True),
    sa.Index("ix_blocks_book_valid_from", "book_id", "valid_from"),
    sa.Index("ix_blocks_book_valid_to", "book_id", "valid_to"),
)

importers = sa.Table(
    "importers", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
    sa.Column("importer_uid", UUID(as_uuid=True), nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("account_uid", UUID(as_uuid=True), nullable=True),
    sa.Column("routes", JSONB, nullable=True),  # {name: {"value": account uid string}}
    sa.Column("valid_from", sa.Integer, nullable=False),
    sa.Column("valid_to", sa.Integer, nullable=True),
    sa.Index("ix_importers_book_valid_from", "book_id", "valid_from"),
    sa.Index("ix_importers_book_valid_to", "book_id", "valid_to"),
)

banks = sa.Table(
    "banks", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", UUID(as_uuid=True), _book_fk(), nullable=False),
    sa.Column("bank_uid", UUID(as_uuid=True), nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("color", sa.Text, nullable=False),
    sa.Column("holdings", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("valid_from", sa.Integer, nullable=False),
    sa.Column("valid_to", sa.Integer, nullable=True),
    sa.Index("ix_banks_book_valid_from", "book_id", "valid_from"),
    sa.Index("ix_banks_book_valid_to", "book_id", "valid_to"),
)
