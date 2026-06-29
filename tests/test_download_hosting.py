import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, reset_settings_cache
from app.downloads.service import get_download_file, register_download_file
from app.main import create_app
from app.storage.db import init_database


def _settings(tmp_path):
    repo_dir = tmp_path / "repo"
    installer_dir = repo_dir / "installer"
    output_dir = installer_dir / "Output"
    output_dir.mkdir(parents=True)
    parameterized_installer_dir = tmp_path / "parameterized-repo" / "SwParaPlatform2" / "installer"
    (parameterized_installer_dir / "Output").mkdir(parents=True)
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        public_base_url="https://bot.example.com/base",
        installer_build_working_dir=str(installer_dir),
        parameterized_platform_build_working_dir=str(parameterized_installer_dir),
        installer_build_scheduler_enabled=False,
        installer_build_git_pull_enabled=False,
    )


def _configure_env(monkeypatch, settings: Settings) -> None:
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    monkeypatch.setenv("WORKSPACE_DIR", settings.workspace_dir)
    monkeypatch.setenv("PUBLIC_BASE_URL", settings.public_base_url)
    monkeypatch.setenv("INSTALLER_BUILD_WORKING_DIR", settings.installer_build_working_dir)
    monkeypatch.setenv(
        "PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR",
        settings.parameterized_platform_build_working_dir,
    )
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("INSTALLER_BUILD_GIT_PULL_ENABLED", "false")
    reset_settings_cache()


def test_register_download_file_reuses_same_url_for_same_package_version(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    package_path = (
        tmp_path / "repo" / "installer" / "Output" / "yuxi-middleware-setup.exe"
    )
    package_path.write_bytes(b"installer-binary")

    first = register_download_file(settings, package_path)
    second = register_download_file(settings, package_path)

    assert first.file_id == second.file_id
    assert first.download_url == f"https://bot.example.com/base/downloads/{first.file_id}"
    assert first.file_name == "yuxi-middleware-setup.exe"
    assert first.download_count == 0

    stored = get_download_file(settings, first.file_id)
    assert stored is not None
    assert stored.file_path == str(package_path.resolve())
    assert stored.download_count == 0


def test_register_download_file_allows_parameterized_platform_output(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    package_path = (
        tmp_path
        / "parameterized-repo"
        / "SwParaPlatform2"
        / "installer"
        / "Output"
        / "SwParaPlatform2Setup.exe"
    )
    package_path.write_bytes(b"parameterized-installer")

    download = register_download_file(settings, package_path)

    assert download.file_name == "SwParaPlatform2Setup.exe"
    assert download.download_url == f"https://bot.example.com/base/downloads/{download.file_id}"


def test_register_download_file_rejects_files_outside_installer_output(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    outside_path = tmp_path / "outside.exe"
    outside_path.write_bytes(b"not-hosted")

    with pytest.raises(ValueError, match="installer Output"):
        register_download_file(settings, outside_path)


def test_download_page_shows_metadata_and_file_endpoint_counts_downloads(
    monkeypatch,
    tmp_path,
):
    settings = _settings(tmp_path)
    init_database(settings)
    package_path = (
        tmp_path / "repo" / "installer" / "Output" / "yuxi-middleware-setup.exe"
    )
    package_path.write_bytes(b"installer-binary")
    download = register_download_file(settings, package_path)
    _configure_env(monkeypatch, settings)

    with TestClient(create_app()) as client:
        page = client.get(f"/downloads/{download.file_id}")
        assert page.status_code == 200
        assert "安装包下载" in page.text
        assert "中间件平台安装包下载" not in page.text
        assert "yuxi-middleware-setup.exe" in page.text
        assert "打包时间" in page.text
        assert "下载次数：0" in page.text
        assert f"/downloads/{download.file_id}/file" in page.text
        assert str(package_path) not in page.text

        file_response = client.get(f"/downloads/{download.file_id}/file")
        assert file_response.status_code == 200
        assert file_response.content == b"installer-binary"
        assert "yuxi-middleware-setup.exe" in file_response.headers["content-disposition"]

        updated_page = client.get(f"/downloads/{download.file_id}")
        assert "下载次数：1" in updated_page.text


def test_download_page_returns_404_for_unknown_file_id(monkeypatch, tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    _configure_env(monkeypatch, settings)

    with TestClient(create_app()) as client:
        response = client.get("/downloads/missing-file-id")

    assert response.status_code == 404
