from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory


def _config() -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    return cfg


def head_revision() -> str:
    """The Alembic revision this code migrates to."""
    return ScriptDirectory.from_config(_config()).get_current_head()


def revision_history() -> list[str]:
    """Every Alembic revision, oldest first; the last one is the head."""
    return [r.revision for r in reversed(list(ScriptDirectory.from_config(_config()).walk_revisions()))]


def upgrade(url: str, revision: str = "head") -> None:
    cfg = _config()
    cfg.attributes["url"] = url
    command.upgrade(cfg, revision)
