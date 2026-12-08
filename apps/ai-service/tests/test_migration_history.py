"""Giữ chuỗi migration đã phát hành khi bỏ runtime request cũ."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from infrastructure.chat_plans import ChatPlanRow
from infrastructure.db.tables import Base
from infrastructure.notification_outbox import NotificationOutboxRow


def test_chat_metadata_and_existing_migration_history_are_preserved():
    service = Path(__file__).resolve().parents[1]
    config = Config(str(service / "alembic.ini"))
    config.set_main_option("script_location", str(service / "migrations"))
    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_current_head() == "0006"
    assert [item.revision for item in scripts.walk_revisions()] == [
        "0006",
        "0005",
        "0004",
        "0003",
        "0002",
        "0001",
    ]
    assert set(Base.metadata.tables) == {
        ChatPlanRow.__tablename__,
        NotificationOutboxRow.__tablename__,
    }
    latest = (service / "migrations/versions/0006_notification_outbox.py").read_text()
    assert "drop_table" not in latest.split("def downgrade")[0]
