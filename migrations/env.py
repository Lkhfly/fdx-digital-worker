from alembic import context
from fdx.settings import Settings
from fdx.adapters.sqlite.schema import metadata
from fdx.adapters.sqlite.store import Store

if context.is_offline_mode():
    context.configure(url="sqlite:///fdx.sqlite3", target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    supplied = context.config.attributes.get("connection")
    if supplied is None:
        with Store(Settings().data).engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
    else:
        context.configure(connection=supplied, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
