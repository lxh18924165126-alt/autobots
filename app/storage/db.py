from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.storage.models import Base


def resolve_sqlite_path(database_url: str) -> Path:
    if not database_url.startswith("sqlite:///"):
        raise ValueError("Only sqlite:/// database URLs are supported in the MVP")
    raw_path = database_url.removeprefix("sqlite:///")
    return Path(raw_path)


def ensure_runtime_dirs(settings: Settings) -> None:
    for dirname in ("data", "logs", settings.workspace_dir):
        Path(dirname).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=8)
def get_engine(database_url: str) -> Engine:
    if not database_url.startswith("sqlite:///"):
        raise ValueError("Only sqlite:/// database URLs are supported in the MVP")
    return create_engine(
        database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )


SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False, future=True)


def get_session_factory(database_url: str) -> sessionmaker:
    return sessionmaker(
        bind=get_engine(database_url),
        autoflush=False,
        expire_on_commit=False,
        future=True,
    )


def init_database(settings: Settings) -> Path:
    ensure_runtime_dirs(settings)
    db_path = resolve_sqlite_path(settings.database_url)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = get_engine(settings.database_url)
    Base.metadata.create_all(engine)
    _ensure_pmgo_task_request_schema(engine)
    return db_path


def _ensure_pmgo_task_request_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    if "pmgo_task_requests" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("pmgo_task_requests")}
    missing_json_columns = [
        column_name
        for column_name in ("message_attachments_json", "project_candidates_json")
        if column_name not in columns
    ]
    if not missing_json_columns:
        return
    with engine.begin() as connection:
        for column_name in missing_json_columns:
            connection.execute(
                text(f"ALTER TABLE pmgo_task_requests ADD COLUMN {column_name} JSON")
            )


def check_database(database_url: str) -> dict[str, object]:
    parsed = urlparse(database_url)
    if parsed.scheme != "sqlite":
        return {"ok": False, "type": parsed.scheme or "unknown", "message": "unsupported database"}
    try:
        db_path = resolve_sqlite_path(database_url)
    except ValueError as exc:
        return {"ok": False, "type": "sqlite", "message": str(exc)}
    if not db_path.exists():
        return {"ok": False, "type": "sqlite", "path": str(db_path), "message": "database missing"}
    try:
        with get_engine(database_url).connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - defensive health-check guard
        return {"ok": False, "type": "sqlite", "path": str(db_path), "message": str(exc)}
    return {"ok": True, "type": "sqlite", "path": str(db_path)}
