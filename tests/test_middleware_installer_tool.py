import subprocess
from datetime import datetime
from os import utime

from app.core.config import Settings
from app.tools.middleware_installer import (
    find_latest_installer_package,
    package_git_log_window,
    resolve_git_executable,
    send_middleware_installer_package,
    send_parameterized_platform_installer_package,
)


class FakeSummarizer:
    def __init__(self) -> None:
        self.calls = []

    def summarize(self, *, git_log: str, since: datetime, until: datetime) -> str:
        self.calls.append({"git_log": git_log, "since": since, "until": until})
        return "<think>hidden</think>\n### 改动简介\n\n- 修复表达式识别\n- 新增代码节点"


def test_package_git_log_window_uses_package_time_minus_seven_days():
    packaged_at = datetime(2026, 6, 17, 23, 25, 49)

    assert package_git_log_window(packaged_at) == (
        datetime(2026, 6, 10, 23, 25, 49),
        datetime(2026, 6, 17, 23, 25, 49),
    )


def test_find_latest_installer_package_uses_last_write_time(tmp_path):
    output_dir = tmp_path / "Output"
    output_dir.mkdir()
    older = output_dir / "old.exe"
    newer = output_dir / "new.exe"
    older.write_bytes(b"old")
    newer.write_bytes(b"new")

    utime(older, (100, 100))
    utime(newer, (200, 200))

    assert find_latest_installer_package(output_dir) == newer


def test_resolve_git_executable_uses_program_files_when_path_cannot_find_git(
    monkeypatch,
):
    monkeypatch.setattr("app.tools.middleware_installer.shutil.which", lambda _name: None)
    monkeypatch.setattr(
        "app.tools.middleware_installer.COMMON_WINDOWS_GIT_EXECUTABLES",
        (r"C:\Program Files\Git\cmd\git.exe",),
    )
    monkeypatch.setattr("app.tools.middleware_installer.Path.is_file", lambda _path: True)

    assert resolve_git_executable("git.exe") == r"C:\Program Files\Git\cmd\git.exe"


def test_send_middleware_installer_package_creates_markdown_with_download_link(
    monkeypatch,
    tmp_path,
):
    repo_dir = tmp_path / "repo"
    output_dir = repo_dir / "installer" / "Output"
    output_dir.mkdir(parents=True)
    package_path = output_dir / "yuxi-middleware-setup.exe"
    package_path.write_bytes(b"installer-binary")
    package_time = datetime(2026, 6, 9, 19, 30, 0).timestamp()
    utime(package_path, (package_time, package_time))
    summarizer = FakeSummarizer()
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))

        class Result:
            returncode = 0
            stdout = "abc123\t2026-06-08T10:00:00+08:00\t修复表达式识别"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.tools.middleware_installer.subprocess.run", fake_run)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        max_upload_file_mb=100,
        public_base_url="https://bot.example.com",
        installer_build_working_dir=str(repo_dir / "installer"),
        installer_build_git_repo_dir=str(repo_dir),
        installer_build_git_executable="git.exe",
    )

    result = send_middleware_installer_package(
        {},
        {
            "open_conversation_id": "open-cid-1",
            "conversation_id": "cid-1",
            "now": datetime(2026, 6, 9, 19, 30, 0),
            "git_log_summarizer": summarizer,
        },
        settings,
    )

    assert result.ok is True
    assert result.tool_name == "send_middleware_installer_package"
    assert result.files == []
    assert len(result.suggested_actions) == 1
    assert result.suggested_actions[0].action == "GROUP_PUSH"
    assert result.suggested_actions[0].message_type == "markdown"
    assert result.suggested_actions[0].target_conversation_id == "open-cid-1"
    assert "改动简介" in result.suggested_actions[0].content
    assert "下载链接" in result.suggested_actions[0].content
    assert f"https://bot.example.com/downloads/{result.data['download_file_id']}" in (
        result.suggested_actions[0].content
    )
    assert "SEND_FILE_TO_GROUP" not in str(result.suggested_actions)
    assert "分卷" not in result.suggested_actions[0].content
    assert "<think>" not in result.suggested_actions[0].content
    assert "hidden" not in result.suggested_actions[0].content
    assert result.data["download_url"].startswith("https://bot.example.com/downloads/")
    assert result.data["download_file_name"] == "yuxi-middleware-setup.exe"
    assert result.data["download_count"] == 0
    assert "source_file_path" not in result.data
    assert result.data["source_file_name"] == "yuxi-middleware-setup.exe"
    assert str(package_path) not in result.model_dump_json()

    command = commands[0][0]
    assert command[0].lower().endswith("git.exe")
    assert command[1:5] == ("-c", f"safe.directory={repo_dir}", "-C", str(repo_dir))
    assert "--since=2026-06-02 19:30:00" in command
    assert "--until=2026-06-09 19:30:00" in command
    assert summarizer.calls[0]["git_log"].startswith("abc123")


def test_send_parameterized_platform_installer_package_creates_markdown_with_download_link(
    monkeypatch,
    tmp_path,
):
    repo_dir = tmp_path / "parameterized-repo"
    installer_dir = repo_dir / "SwParaPlatform2" / "installer"
    output_dir = installer_dir / "Output"
    output_dir.mkdir(parents=True)
    package_path = output_dir / "SwParaPlatform2Setup.exe"
    package_path.write_bytes(b"parameterized-installer")
    package_time = datetime(2026, 6, 10, 9, 30, 0).timestamp()
    utime(package_path, (package_time, package_time))
    summarizer = FakeSummarizer()
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))

        class Result:
            returncode = 0
            stdout = "def456\t2026-06-09T10:00:00+08:00\t参数化配置页面优化"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.tools.middleware_installer.subprocess.run", fake_run)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        public_base_url="https://bot.example.com",
        parameterized_platform_build_working_dir=str(installer_dir),
        parameterized_platform_build_git_repo_dir=str(repo_dir),
        parameterized_platform_build_git_executable="git.exe",
    )

    result = send_parameterized_platform_installer_package(
        {},
        {
            "open_conversation_id": "open-cid-1",
            "conversation_id": "cid-1",
            "now": datetime(2026, 6, 10, 9, 30, 0),
            "git_log_summarizer": summarizer,
        },
        settings,
    )

    assert result.ok is True
    assert result.tool_name == "send_parameterized_platform_installer_package"
    assert result.files == []
    assert result.suggested_actions[0].action == "GROUP_PUSH"
    assert result.suggested_actions[0].message_type == "markdown"
    assert result.suggested_actions[0].target_conversation_id == "open-cid-1"
    assert "参数化平台安装包" in result.suggested_actions[0].content
    assert "下载链接" in result.suggested_actions[0].content
    assert f"https://bot.example.com/downloads/{result.data['download_file_id']}" in (
        result.suggested_actions[0].content
    )
    assert "SEND_FILE_TO_GROUP" not in str(result.suggested_actions)
    assert "分卷" not in result.suggested_actions[0].content
    assert result.data["download_file_name"] == "SwParaPlatform2Setup.exe"
    assert result.data["platform"] == "parameterized_platform"
    assert "source_file_path" not in result.data
    assert str(package_path) not in result.model_dump_json()

    command = commands[0][0]
    assert command[0].lower().endswith("git.exe")
    assert command[1:5] == ("-c", f"safe.directory={repo_dir}", "-C", str(repo_dir))
    assert "--since=2026-06-03 09:30:00" in command
    assert "--until=2026-06-10 09:30:00" in command
    assert summarizer.calls[0]["git_log"].startswith("def456")


def test_send_parameterized_platform_installer_package_uses_package_time_for_git_window(
    monkeypatch,
    tmp_path,
):
    repo_dir = tmp_path / "parameterized-repo"
    installer_dir = repo_dir / "SwParaPlatform2" / "installer"
    output_dir = installer_dir / "Output"
    output_dir.mkdir(parents=True)
    package_path = output_dir / "YuXiDrivePanel v5.2.2.2.exe"
    package_path.write_bytes(b"parameterized-installer")
    package_time = datetime(2026, 6, 17, 23, 25, 49).timestamp()
    utime(package_path, (package_time, package_time))
    summarizer = FakeSummarizer()
    commands = []

    def fake_run(command, **kwargs):
        commands.append((command, kwargs))

        class Result:
            returncode = 0
            stdout = "def456\t2026-06-12T10:00:00+08:00\t参数化配置页面优化"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.tools.middleware_installer.subprocess.run", fake_run)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        public_base_url="https://bot.example.com",
        parameterized_platform_build_working_dir=str(installer_dir),
        parameterized_platform_build_git_repo_dir=str(repo_dir),
        parameterized_platform_build_git_executable="git.exe",
    )

    result = send_parameterized_platform_installer_package(
        {},
        {
            "open_conversation_id": "open-cid-1",
            "conversation_id": "cid-1",
            "now": datetime(2026, 6, 22, 8, 57, 16),
            "git_log_summarizer": summarizer,
        },
        settings,
    )

    assert result.ok is True
    command = commands[0][0]
    assert "--since=2026-06-10 23:25:49" in command
    assert "--until=2026-06-17 23:25:49" in command
    assert result.data["git_since"] == "2026-06-10 23:25:49"
    assert result.data["git_until"] == "2026-06-17 23:25:49"
    assert "Git 日志范围：2026-06-10 23:25:49 到 2026-06-17 23:25:49" in (
        result.suggested_actions[0].content
    )
    assert summarizer.calls[0]["since"] == datetime(2026, 6, 10, 23, 25, 49)
    assert summarizer.calls[0]["until"] == datetime(2026, 6, 17, 23, 25, 49)


def test_send_middleware_installer_package_reuses_download_link_for_same_package_version(
    monkeypatch,
    tmp_path,
):
    repo_dir = tmp_path / "repo"
    output_dir = repo_dir / "installer" / "Output"
    output_dir.mkdir(parents=True)
    package_path = output_dir / "yuxi-middleware-setup.exe"
    package_path.write_bytes(b"installer-binary")

    def fake_run(_command, **_kwargs):
        class Result:
            returncode = 0
            stdout = "abc123\t2026-06-08T10:00:00+08:00\t修复表达式识别"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.tools.middleware_installer.subprocess.run", fake_run)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        max_upload_file_mb=100,
        public_base_url="https://bot.example.com",
        installer_build_working_dir=str(repo_dir / "installer"),
        installer_build_git_repo_dir=str(repo_dir),
    )

    first = send_middleware_installer_package(
        {},
        {
            "open_conversation_id": "open-cid-1",
            "conversation_id": "cid-1",
            "now": datetime(2026, 6, 9, 19, 30, 0),
            "git_log_summarizer": FakeSummarizer(),
        },
        settings,
    )
    second = send_middleware_installer_package(
        {},
        {
            "open_conversation_id": "open-cid-1",
            "conversation_id": "cid-1",
            "now": datetime(2026, 6, 9, 19, 30, 0),
            "git_log_summarizer": FakeSummarizer(),
        },
        settings,
    )

    assert first.ok is True
    assert second.ok is True
    assert first.data["download_file_id"] == second.data["download_file_id"]
    assert first.data["download_url"] == second.data["download_url"]


def test_send_middleware_installer_package_uses_session_reply_without_open_conversation_id(
    monkeypatch,
    tmp_path,
):
    repo_dir = tmp_path / "repo"
    output_dir = repo_dir / "installer" / "Output"
    output_dir.mkdir(parents=True)
    (output_dir / "yuxi-middleware-setup.exe").write_bytes(b"installer-binary")

    def fake_run(_command, **_kwargs):
        class Result:
            returncode = 0
            stdout = "abc123\t2026-06-08T10:00:00+08:00\t修复表达式识别"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.tools.middleware_installer.subprocess.run", fake_run)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        public_base_url="https://bot.example.com",
        installer_build_working_dir=str(repo_dir / "installer"),
        installer_build_git_repo_dir=str(repo_dir),
    )

    result = send_middleware_installer_package(
        {},
        {
            "conversation_id": "cid-without-open-id",
            "now": datetime(2026, 6, 9, 19, 30, 0),
            "git_log_summarizer": FakeSummarizer(),
        },
        settings,
    )

    assert result.ok is True
    assert result.suggested_actions[0].action == "SESSION_REPLY"
    assert "https://bot.example.com/downloads/" in result.suggested_actions[0].content


def test_send_middleware_installer_package_falls_back_when_git_log_times_out(
    monkeypatch,
    tmp_path,
):
    repo_dir = tmp_path / "repo"
    output_dir = repo_dir / "installer" / "Output"
    output_dir.mkdir(parents=True)
    (output_dir / "yuxi-middleware-setup.exe").write_bytes(b"installer-binary")

    def fake_run(_command, **_kwargs):
        raise subprocess.TimeoutExpired(cmd="git log", timeout=1)

    monkeypatch.setattr("app.tools.middleware_installer.subprocess.run", fake_run)
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path / "workspace"),
        installer_build_working_dir=str(repo_dir / "installer"),
        installer_build_git_repo_dir=str(repo_dir),
    )

    result = send_middleware_installer_package(
        {},
        {
            "open_conversation_id": "open-cid-1",
            "conversation_id": "cid-1",
            "now": datetime(2026, 6, 9, 19, 30, 0),
        },
        settings,
    )

    assert result.ok is True
    assert result.error_code is None
    assert result.suggested_actions[0].action == "GROUP_PUSH"
    assert "/downloads/" in result.suggested_actions[0].content
    assert "Git 日志暂不可用" in result.suggested_actions[0].content
    assert result.data["git_log_status"] == "unavailable"


def test_send_installer_package_not_found_error_does_not_expose_local_path(tmp_path):
    repo_dir = tmp_path / "parameterized-repo"
    installer_dir = repo_dir / "SwParaPlatform2" / "installer"
    (installer_dir / "Output").mkdir(parents=True)
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path / "workspace"),
        parameterized_platform_build_working_dir=str(installer_dir),
        parameterized_platform_build_git_repo_dir=str(repo_dir),
    )

    result = send_parameterized_platform_installer_package(
        {},
        {"conversation_id": "cid-1"},
        settings,
    )

    assert result.ok is False
    assert result.error_code == "INSTALLER_PACKAGE_NOT_FOUND"
    assert "参数化平台" in result.message
    assert str(installer_dir) not in result.message
    assert str(tmp_path) not in result.model_dump_json()
