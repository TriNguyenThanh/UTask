from alembic import context
from sqlalchemy import create_engine

from config import get_settings
from infrastructure.chat_plans import ChatPlanRow  # noqa: F401
from infrastructure.db.tables import Base
from infrastructure.notification_outbox import NotificationOutboxRow  # noqa: F401


def run_migrations():
    url = get_settings().database_url
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        engine = create_engine(url)
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
        engine.dispose()


run_migrations()
