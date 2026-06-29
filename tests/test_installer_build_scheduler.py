import json
from datetime import datetime
from pathlib import Path

import pytest

from app.workers.task_runner import (
    ScheduledPowerShellTask,
    WeeklyPowerShellTaskRunner,
    create_installer_build_runners,
    is_current_process_admin,
    load_git_credentials,
    next_weekly_run_after,
    previous_weekly_run_at_or_before,
)


def expected_git_pull_command(repo_dir: Path) -> tuple[str, ...]:
    return (
        "git.exe",
        "-c",
        f"safe.directory={repo_dir}",
        "-C",
        str(repo_dir),
        "pull",
        "--ff-only",
    )


def test_next_weekly_run_uses_same_wednesday_before_1800():
    now = datetime(2026, 6, 10, 17, 30, 0)

    next_run = next_weekly_run_after(now, weekday=2, hour=18, minute=0)

    assert next_run == datetime(2026, 6, 10, 18, 0, 0)


def test_next_weekly_run_rolls_to_next_week_after_1800():
    now = datetime(2026, 6, 10, 18, 1, 0)

    next_run = next_weekly_run_after(now, weekday=2, hour=18, minute=0)

    assert next_run == datetime(2026, 6, 17, 18, 0, 0)


def test_previous_weekly_run_uses_same_wednesday_after_1800():
    now = datetime(2026, 6, 24, 18, 5, 0)

    previous_run = previous_weekly_run_at_or_before(now, weekday=2, hour=18, minute=0)

    assert previous_run == datetime(2026, 6, 24, 18, 0, 0)


def test_previous_weekly_run_rolls_to_previous_week_before_1800():
    now = datetime(2026, 6, 24, 17, 59, 0)

    previous_run = previous_weekly_run_at_or_before(now, weekday=2, hour=18, minute=0)

    assert previous_run == datetime(2026, 6, 17, 18, 0, 0)


@pytest.mark.asyncio
async def test_runner_executes_powershell_script_without_shell(monkeypatch, tmp_path):
    script_path = tmp_path / "build_installer.ps1"
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    calls = []

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return b"packed", b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=tmp_path,
        timeout_seconds=30,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is True
    assert result.returncode == 0
    assert result.stdout == "packed"
    args, kwargs = calls[0]
    assert args == (
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script_path),
    )
    assert kwargs["cwd"] == str(tmp_path)
    assert "shell" not in kwargs


@pytest.mark.asyncio
async def test_runner_writes_status_file_and_run_log_for_success(monkeypatch, tmp_path):
    script_path = tmp_path / "build_installer.ps1"
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    status_path = tmp_path / "data" / "installer-build-status.json"
    run_log_dir = tmp_path / "logs" / "installer-builds"

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return "打包完成".encode(), b""

    async def fake_create_subprocess_exec(*_args, **_kwargs):
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=tmp_path,
        timeout_seconds=30,
        status_path=status_path,
        run_log_dir=run_log_dir,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once(
        scheduled_at=datetime(2026, 6, 24, 18, 0, 0),
        trigger="scheduled",
    )

    assert result.succeeded is True
    assert result.log_path is not None
    status = json.loads(status_path.read_text(encoding="utf-8"))
    task_status = status["tasks"]["installer_build"]
    assert task_status["status"] == "succeeded"
    assert task_status["last_success_scheduled_at"] == "2026-06-24T18:00:00"
    assert task_status["last_stdout_tail"] == "打包完成"
    assert Path(task_status["last_log_path"]).is_file()
    assert "stdout:" in Path(task_status["last_log_path"]).read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_runner_writes_status_file_and_run_log_for_early_failure(tmp_path):
    status_path = tmp_path / "data" / "installer-build-status.json"
    run_log_dir = tmp_path / "logs" / "installer-builds"
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=tmp_path / "missing.ps1",
        working_dir=tmp_path,
        timeout_seconds=30,
        status_path=status_path,
        run_log_dir=run_log_dir,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once(
        scheduled_at=datetime(2026, 6, 24, 18, 0, 0),
        trigger="scheduled",
    )

    assert result.succeeded is False
    status = json.loads(status_path.read_text(encoding="utf-8"))
    task_status = status["tasks"]["installer_build"]
    assert task_status["status"] == "failed"
    assert "script not found" in task_status["last_error"]
    assert Path(task_status["last_log_path"]).is_file()
    assert "script not found" in Path(task_status["last_log_path"]).read_text(
        encoding="utf-8"
    )


def test_waiting_status_preserves_previous_failure_details(tmp_path):
    status_path = tmp_path / "data" / "installer-build-status.json"
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=tmp_path / "missing.ps1",
        working_dir=tmp_path,
        timeout_seconds=30,
        status_path=status_path,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    runner._record_status("failed", last_error="git pull failed")
    runner._record_status("waiting", next_run_at="2026-07-01T18:00:00")

    status = json.loads(status_path.read_text(encoding="utf-8"))
    task_status = status["tasks"]["installer_build"]
    assert task_status["status"] == "waiting"
    assert task_status["last_error"] == "git pull failed"
    assert task_status["next_run_at"] == "2026-07-01T18:00:00"


@pytest.mark.asyncio
async def test_runner_catches_up_recent_missed_schedule(monkeypatch, tmp_path):
    script_path = tmp_path / "build_installer.ps1"
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    status_path = tmp_path / "data" / "installer-build-status.json"
    calls = []

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return b"packed", b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=tmp_path,
        timeout_seconds=30,
        weekday=2,
        hour=18,
        minute=0,
        status_path=status_path,
        run_log_dir=tmp_path / "logs" / "installer-builds",
        catch_up_window_seconds=3600,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_startup_catch_up(
        now=datetime(2026, 6, 24, 18, 5, 0)
    )

    assert result is not None
    assert result.succeeded is True
    assert len(calls) == 1
    status = json.loads(status_path.read_text(encoding="utf-8"))
    task_status = status["tasks"]["installer_build"]
    assert task_status["last_trigger"] == "catch_up"
    assert task_status["last_success_scheduled_at"] == "2026-06-24T18:00:00"


@pytest.mark.asyncio
async def test_runner_does_not_catch_up_when_schedule_already_succeeded(
    monkeypatch,
    tmp_path,
):
    script_path = tmp_path / "build_installer.ps1"
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    status_path = tmp_path / "data" / "installer-build-status.json"
    status_path.parent.mkdir()
    status_path.write_text(
        json.dumps(
            {
                "tasks": {
                    "installer_build": {
                        "status": "succeeded",
                        "last_success_scheduled_at": "2026-06-24T18:00:00",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    called = False

    async def fake_create_subprocess_exec(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("catch-up should not spawn after a recorded success")

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=tmp_path,
        timeout_seconds=30,
        weekday=2,
        hour=18,
        minute=0,
        status_path=status_path,
        run_log_dir=tmp_path / "logs" / "installer-builds",
        catch_up_window_seconds=3600,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_startup_catch_up(
        now=datetime(2026, 6, 24, 18, 5, 0)
    )

    assert result is None
    assert called is False


@pytest.mark.asyncio
async def test_runner_passes_powershell_script_arguments_without_shell(
    monkeypatch,
    tmp_path,
):
    script_path = tmp_path / "build_installer.ps1"
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    calls = []

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return b"packed", b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=tmp_path,
        timeout_seconds=30,
        script_args=("-SkipVersionBump",),
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is True
    args, kwargs = calls[0]
    assert args == (
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script_path),
        "-SkipVersionBump",
    )
    assert kwargs["cwd"] == str(tmp_path)
    assert "shell" not in kwargs


@pytest.mark.asyncio
async def test_runner_pulls_git_before_packaging(monkeypatch, tmp_path):
    script_path = tmp_path / "installer" / "build_installer.ps1"
    script_path.parent.mkdir()
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    calls = []

    class FakeProcess:
        def __init__(self, returncode: int, stdout: bytes):
            self.returncode = returncode
            self._stdout = stdout

        async def communicate(self):
            return self._stdout, b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == "git.exe":
            return FakeProcess(0, b"Already up to date.")
        return FakeProcess(0, b"packed")

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=script_path.parent,
        timeout_seconds=30,
        git_pull_enabled=True,
        git_repo_dir=repo_dir,
        git_pull_timeout_seconds=20,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is True
    assert result.stdout == "packed"
    assert calls[0][0] == expected_git_pull_command(repo_dir)
    assert calls[1][0][0] == "powershell.exe"
    assert "shell" not in calls[0][1]
    assert "shell" not in calls[1][1]


@pytest.mark.asyncio
async def test_runner_pulls_git_with_credentials_from_ini(monkeypatch, tmp_path):
    script_path = tmp_path / "installer" / "build_installer.ps1"
    script_path.parent.mkdir()
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    credentials_ini = tmp_path / "git_credentials.local.ini"
    credentials_ini.write_text(
        "[gitee]\nusername = test-user\npassword = test-password\n",
        encoding="utf-8",
    )
    calls = []

    class FakeProcess:
        def __init__(self, returncode: int, stdout: bytes):
            self.returncode = returncode
            self._stdout = stdout

        async def communicate(self):
            return self._stdout, b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == "git.exe":
            return FakeProcess(0, b"Already up to date.")
        return FakeProcess(0, b"packed")

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=script_path.parent,
        timeout_seconds=30,
        git_pull_enabled=True,
        git_repo_dir=repo_dir,
        git_pull_timeout_seconds=20,
        git_credentials_ini_path=credentials_ini,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is True
    git_args, git_kwargs = calls[0]
    assert git_args == (
        "git.exe",
        "-c",
        f"safe.directory={repo_dir}",
        "-c",
        "credential.helper=",
        "-C",
        str(repo_dir),
        "pull",
        "--ff-only",
    )
    assert git_kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert git_kwargs["env"]["GCM_INTERACTIVE"] == "never"
    assert git_kwargs["env"]["BOT_GIT_USERNAME"] == "test-user"
    assert git_kwargs["env"]["BOT_GIT_PASSWORD"] == "test-password"
    assert "GIT_ASKPASS" in git_kwargs["env"]
    assert "test-password" not in " ".join(git_args)
    assert Path(git_kwargs["env"]["GIT_ASKPASS"]).exists() is False
    assert calls[1][0][0] == "powershell.exe"


def test_load_git_credentials_returns_none_for_missing_or_incomplete_ini(tmp_path):
    missing_ini = tmp_path / "missing.ini"
    incomplete_ini = tmp_path / "git_credentials.local.ini"
    incomplete_ini.write_text("[gitee]\nusername = test-user\n", encoding="utf-8")

    assert load_git_credentials(missing_ini, "gitee") is None
    assert load_git_credentials(incomplete_ini, "gitee") is None


@pytest.mark.asyncio
async def test_runner_pulls_git_and_invokes_inno_setup_compiler(monkeypatch, tmp_path):
    iss_path = tmp_path / "SwParaPlatform2" / "installer" / "TestSetup.iss"
    iss_path.parent.mkdir(parents=True)
    iss_path.write_text("[Setup]", encoding="utf-8")
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    calls = []

    class FakeProcess:
        def __init__(self, stdout: bytes):
            self.returncode = 0
            self._stdout = stdout

        async def communicate(self):
            return self._stdout, b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == "git.exe":
            return FakeProcess(b"Already up to date.")
        return FakeProcess(b"compiled")

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="parameterized_platform_build",
        script_path=iss_path,
        working_dir=iss_path.parent,
        timeout_seconds=30,
        command=("ISCC.exe", str(iss_path)),
        git_pull_enabled=True,
        git_repo_dir=repo_dir,
        git_pull_timeout_seconds=20,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is True
    assert result.stdout == "compiled"
    assert calls[0][0] == expected_git_pull_command(repo_dir)
    assert calls[1][0] == ("ISCC.exe", str(iss_path))
    assert calls[1][1]["cwd"] == str(iss_path.parent)
    assert "shell" not in calls[1][1]


@pytest.mark.asyncio
async def test_runner_builds_release_before_inno_setup(monkeypatch, tmp_path):
    iss_path = tmp_path / "SwParaPlatform2" / "installer" / "TestSetup.iss"
    csproj_path = tmp_path / "SwParaPlatform2" / "SwParaPlatform2.csproj"
    iss_path.parent.mkdir(parents=True)
    iss_path.write_text("[Setup]", encoding="utf-8")
    csproj_path.write_text("<Project />", encoding="utf-8")
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    calls = []

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return b"ok", b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    monkeypatch.setattr("app.workers.task_runner.is_current_process_admin", lambda: True)
    task = ScheduledPowerShellTask(
        name="parameterized_platform_build",
        script_path=iss_path,
        working_dir=iss_path.parent,
        timeout_seconds=30,
        command=("ISCC.exe", str(iss_path)),
        git_pull_enabled=True,
        git_repo_dir=repo_dir,
        git_pull_timeout_seconds=20,
        require_admin=True,
        pre_commands=(
            (
                "MSBuild.exe",
                str(csproj_path),
                "/t:Build",
                "/p:Configuration=Release",
                "/p:Platform=AnyCPU",
            ),
        ),
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is True
    assert calls[0][0] == expected_git_pull_command(repo_dir)
    assert calls[1][0] == (
        "MSBuild.exe",
        str(csproj_path),
        "/t:Build",
        "/p:Configuration=Release",
        "/p:Platform=AnyCPU",
    )
    assert calls[2][0] == ("ISCC.exe", str(iss_path))
    assert all("shell" not in kwargs for _args, kwargs in calls)


def test_parameterized_runner_includes_target_framework_root_when_configured(tmp_path):
    from app.core.config import Settings

    framework_root = tmp_path / "reference-assemblies"
    settings = Settings(
        _env_file=None,
        parameterized_platform_build_msbuild_target_framework_root_path=str(framework_root),
    )
    runner = next(
        r for r in create_installer_build_runners(settings)
        if r.task.name == "parameterized_platform_build"
    )

    assert runner.task.pre_commands[0][-1] == f"/p:TargetFrameworkRootPath={framework_root}"


def test_installer_build_runner_skips_version_bump_by_default():
    from app.core.config import Settings

    settings = Settings(_env_file=None)
    runner = next(
        r for r in create_installer_build_runners(settings)
        if r.task.name == "installer_build"
    )

    assert runner.task.script_args == ("-SkipVersionBump",)


@pytest.mark.asyncio
async def test_runner_skips_release_build_when_admin_is_required_but_missing(
    monkeypatch,
    tmp_path,
):
    iss_path = tmp_path / "SwParaPlatform2" / "installer" / "TestSetup.iss"
    iss_path.parent.mkdir(parents=True)
    iss_path.write_text("[Setup]", encoding="utf-8")
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    calls = []

    class FakeProcess:
        returncode = 0

        async def communicate(self):
            return b"Already up to date.", b""

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    monkeypatch.setattr("app.workers.task_runner.is_current_process_admin", lambda: False)
    task = ScheduledPowerShellTask(
        name="parameterized_platform_build",
        script_path=iss_path,
        working_dir=iss_path.parent,
        timeout_seconds=30,
        command=("ISCC.exe", str(iss_path)),
        git_pull_enabled=True,
        git_repo_dir=repo_dir,
        git_pull_timeout_seconds=20,
        require_admin=True,
        pre_commands=(("MSBuild.exe", "SwParaPlatform2.csproj"),),
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is False
    assert "administrator privileges required" in result.stderr
    assert len(calls) == 1
    assert calls[0][0] == expected_git_pull_command(repo_dir)


def test_admin_check_returns_bool():
    assert isinstance(is_current_process_admin(), bool)


@pytest.mark.asyncio
async def test_runner_skips_packaging_when_git_pull_fails(monkeypatch, tmp_path):
    script_path = tmp_path / "installer" / "build_installer.ps1"
    script_path.parent.mkdir()
    script_path.write_text("Write-Output 'ok'", encoding="utf-8")
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    calls = []

    class FakeProcess:
        returncode = 1

        async def communicate(self):
            return b"", b"local changes would be overwritten"

    async def fake_create_subprocess_exec(*args, **kwargs):
        calls.append((args, kwargs))
        return FakeProcess()

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=script_path,
        working_dir=script_path.parent,
        timeout_seconds=30,
        git_pull_enabled=True,
        git_repo_dir=repo_dir,
        git_pull_timeout_seconds=20,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is False
    assert "git pull failed" in result.stderr
    assert len(calls) == 1
    assert calls[0][0] == expected_git_pull_command(repo_dir)


@pytest.mark.asyncio
async def test_runner_rejects_missing_script_without_spawning(monkeypatch, tmp_path):
    called = False

    async def fake_create_subprocess_exec(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("subprocess should not start for a missing script")

    monkeypatch.setattr(
        "app.workers.task_runner.asyncio.create_subprocess_exec",
        fake_create_subprocess_exec,
    )
    task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=Path("E:/missing/build_installer.ps1"),
        working_dir=tmp_path,
        timeout_seconds=30,
    )
    runner = WeeklyPowerShellTaskRunner(task)

    result = await runner.run_once()

    assert result.succeeded is False
    assert "script not found" in result.stderr
    assert called is False
