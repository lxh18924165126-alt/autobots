from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from app.core.config import Settings
from app.storage.db import get_engine, init_database
from app.storage.models import DownloadFile
from app.storage.repositories import DownloadFileRepository, RepositoryBase
from app.utils.paths import ensure_child_path


@dataclass(frozen=True)
class DownloadFileLink:
    file_id: str
    file_name: str
    file_path: str
    file_size: int
    packaged_at: datetime
    download_count: int
    download_url: str


def register_download_file(settings: Settings, file_path: Path) -> DownloadFileLink:
    hosted_path = validate_installer_output_file(settings, file_path)
    file_id = build_download_file_id(hosted_path)
    stat = hosted_path.stat()
    packaged_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)

    init_database(settings)
    engine = get_engine(settings.database_url)
    with RepositoryBase.session_scope(engine) as session:
        record = DownloadFileRepository(session).upsert_download_file(
            file_id=file_id,
            file_name=hosted_path.name,
            file_path=str(hosted_path),
            file_size=stat.st_size,
            packaged_at=packaged_at,
            source_mtime_ns=stat.st_mtime_ns,
        )
        return _to_link(settings, record)


def get_download_file(settings: Settings, file_id: str) -> DownloadFileLink | None:
    init_database(settings)
    engine = get_engine(settings.database_url)
    with RepositoryBase.session_scope(engine) as session:
        record = DownloadFileRepository(session).get_by_file_id(file_id)
        if record is None:
            return None
        validate_installer_output_file(settings, Path(record.file_path))
        return _to_link(settings, record)


def increment_download_count(settings: Settings, file_id: str) -> DownloadFileLink | None:
    init_database(settings)
    engine = get_engine(settings.database_url)
    with RepositoryBase.session_scope(engine) as session:
        repository = DownloadFileRepository(session)
        record = repository.increment_download_count(file_id)
        if record is None:
            return None
        validate_installer_output_file(settings, Path(record.file_path))
        return _to_link(settings, record)


def build_download_file_id(file_path: Path) -> str:
    resolved_path = file_path.resolve()
    stat = resolved_path.stat()
    identity = f"{resolved_path}|{resolved_path.name}|{stat.st_size}|{stat.st_mtime_ns}"
    return sha256(identity.encode("utf-8")).hexdigest()[:32]


def build_download_url(settings: Settings, file_id: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/downloads/{file_id}"


def validate_installer_output_file(settings: Settings, file_path: Path) -> Path:
    for output_dir in allowed_installer_output_dirs(settings):
        try:
            resolved_path = ensure_child_path(output_dir, file_path)
        except ValueError:
            continue
        break
    else:
        raise ValueError("download file must stay under allowed installer Output directories")
    if not resolved_path.is_file():
        raise FileNotFoundError(f"download file not found: {resolved_path}")
    return resolved_path


def allowed_installer_output_dirs(settings: Settings) -> list[Path]:
    return [
        Path(settings.installer_build_working_dir) / "Output",
        Path(settings.parameterized_platform_build_working_dir) / "Output",
    ]


def _to_link(settings: Settings, record: DownloadFile) -> DownloadFileLink:
    return DownloadFileLink(
        file_id=record.file_id,
        file_name=record.file_name,
        file_path=record.file_path,
        file_size=record.file_size,
        packaged_at=record.packaged_at,
        download_count=record.download_count,
        download_url=build_download_url(settings, record.file_id),
    )
