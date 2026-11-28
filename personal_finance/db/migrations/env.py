from alembic import context

from personal_finance.db import session
from personal_finance.db.tables import metadata

config = context.config
url = config.attributes.get("url") or session.database_url()

engine = session.make_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
