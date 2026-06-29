import asyncio
import configparser
import contextlib
import ctypes
import json
import logging
import os
import stat
import sys
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from app.core.config import Settings

logger = logging.getLogger(__name__)
STATUS_TAIL_CHARS = 4000


def is_current_process_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _validate_weekly_schedule(*, weekday: int, hour: int, minute: int) -> None:
    if not 0 <= weekday <= 6:
        raise ValueError("weekday must be between 0 and 6")
    if not 0 <= hour <= 23:
        raise ValueError("hour must be between 0 and 23")
    if not 0 <= minute <= 59:
        raise ValueError("minute must be between 0 and 59")


def next_weekly_run_after(now: datetime, *, weekday: int, hour: int, minute: int) -> datetime:
    _validate_weekly_schedule(weekday=weekday, hour=hour, minute=minute)

    next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    days_until = (weekday - now.weekday()) % 7
    if days_until == 0 and next_run <= now:
        days_until = 7
    return next_run + timedelta(days=days_until)


def previous_weekly_run_at_or_before(
    now: datetime, *, weekday: int, hour: int, minute: int
) -> datetime:
    _validate_weekly_schedule(weekday=weekday, hour=hour, minute=minute)

    previous_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    days_since = (now.weekday() - weekday) % 7
    if days_since == 0 and previous_run > now:
        days_since = 7
    return previous_run - timedelta(days=days_since)


def _isoformat(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _tail(value: str, limit: int = STATUS_TAIL_CHARS) -> str:
    if len(value) <= limit:
        return value
    return value[-limit:]


@dataclass(frozen=True)
class ScheduledPowerShellTask:
    name: str
    script_path: Path
    working_dir: Path
    timeout_seconds: int
    weekday: int = 2
    hour: int = 18
    minute: int = 0
    powershell_executable: str = "powershell.exe"
    enabled: bool = True
    command: tuple[str, ...] | None = None
    script_args: tuple[str, ...] = ()
    pre_commands: tuple[tuple[str, ...], ...] = ()
    pre_command_working_dir: Path | None = None
    pre_command_timeout_seconds: int | None = None
    require_admin: bool = False
    git_pull_enabled: bool = False
    git_repo_dir: Path | None = None
    git_executable: str = "git.exe"
    git_pull_timeout_seconds: int = 300
    git_credentials_ini_path: Path | None = None
    git_credentials_section: str = "gitee"
    status_path: Path | None = None
    run_log_dir: Path | None = None
    catch_up_enabled: bool = True
    catch_up_window_seconds: int = 172800


@dataclass(frozen=True)
class PowerShellTaskResult:
    task_name: str
    succeeded: bool
    returncode: int | None
    stdout: str
    stderr: str
    log_path: str | None = None


@dataclass(frozen=True)
class GitCredentials:
    username: str
    password: str = field(repr=False)


def load_git_credentials(ini_path: Path | None, section: str) -> GitCredentials | None:
    if ini_path is None or not ini_path.is_file():
        return None

    parser = configparser.ConfigParser()
    parser.read(ini_path, encoding="utf-8")
    if not parser.has_section(section):
        return None

    username = parser.get(section, "username", fallback="").strip()
    password = parser.get(section, "password", fallback="").strip()
    if not username or not password:
        return None
    return GitCredentials(username=username, password=password)


@contextlib.contextmanager
def git_credentials_env(credentials: GitCredentials | None) -> Iterator[Mapping[str, str] | None]:
    if credentials is None:
        yield None
        return

    with tempfile.TemporaryDirectory(prefix="git-askpass-") as temp_dir:
        temp_path = Path(temp_dir)
        askpass_py = temp_path / "askpass.py"
        askpass_py.write_text(
            "\n".join(
                (
                    "import os",
                    "import sys",
                    'prompt = sys.argv[1].lower() if len(sys.argv) > 1 else ""',
                    'if "username" in prompt:',
                    '    print(os.environ["BOT_GIT_USERNAME"])',
                    'elif "password" in prompt:',
                    '    print(os.environ["BOT_GIT_PASSWORD"])',
                    "else:",
                    '    print("")',
                    "",
                )
            ),
            encoding="utf-8",
        )
        if os.name == "nt":
            askpass_executable = temp_path / "askpass.cmd"
            askpass_executable.write_text(
                f'@echo off\r\n"{sys.executable}" "{askpass_py}" %*\r\n',
                encoding="ascii",
            )
        else:
            askpass_executable = temp_path / "askpass.sh"
            askpass_executable.write_text(
                f'#!/bin/sh\nexec "{sys.executable}" "{askpass_py}" "$@"\n',
                encoding="utf-8",
            )
            askpass_executable.chmod(
                askpass_executable.stat().st_mode | stat.S_IXUSR
            )

        env = os.environ.copy()
        env.update(
            {
                "GIT_ASKPASS": str(askpass_executable),
                "GIT_TERMINAL_PROMPT": "0",
                "GCM_INTERACTIVE": "never",
                "BOT_GIT_USERNAME": credentials.username,
                "BOT_GIT_PASSWORD": credentials.password,
            }
        )
        yield env


class WeeklyPowerShellTaskRunner:
    def __init__(self, task: ScheduledPowerShellTask) -> None:
        self.task = task
        self._loop_task: asyncio.Task[None] | None = None
        self._running = False

    def start(self) -> None:
        if not self.task.enabled:
            logger.info("scheduled task disabled: %s", self.task.name)
            self._record_status("disabled", enabled=False)
            return
        if self._loop_task and not self._loop_task.done():
            return
        self._loop_task = asyncio.create_task(self._run_loop(), name=f"{self.task.name}_scheduler")

    async def stop(self) -> None:
        if not self._loop_task:
            return
        self._loop_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._loop_task

    async def _run_loop(self) -> None:
        await self.run_startup_catch_up()
        while True:
            now = datetime.now()
            next_run = next_weekly_run_after(
                now,
                weekday=self.task.weekday,
                hour=self.task.hour,
                minute=self.task.minute,
            )
            delay_seconds = max((next_run - now).total_seconds(), 0)
            logger.info(
                "scheduled task %s next run at %s",
                self.task.name,
                next_run.isoformat(timespec="seconds"),
            )
            self._record_status(
                "waiting",
                enabled=True,
                next_run_at=_isoformat(next_run),
            )
            await asyncio.sleep(delay_seconds)
            await self.run_once(scheduled_at=next_run, trigger="scheduled")

    async def run_startup_catch_up(
        self, *, now: datetime | None = None
    ) -> PowerShellTaskResult | None:
        if not self.task.catch_up_enabled:
            return None
        now = now or datetime.now()
        previous_run = previous_weekly_run_at_or_before(
            now,
            weekday=self.task.weekday,
            hour=self.task.hour,
            minute=self.task.minute,
        )
        age_seconds = (now - previous_run).total_seconds()
        if age_seconds < 0 or age_seconds > self.task.catch_up_window_seconds:
            return None
        if self._has_success_for_schedule(previous_run):
            return None

        logger.warning(
            "scheduled task %s missed recent run at %s; running catch-up",
            self.task.name,
            _isoformat(previous_run),
        )
        return await self.run_once(scheduled_at=previous_run, trigger="catch_up")

    async def run_once(
        self,
        *,
        scheduled_at: datetime | None = None,
        trigger: str = "manual",
    ) -> PowerShellTaskResult:
        if self._running:
            return PowerShellTaskResult(
                task_name=self.task.name,
                succeeded=False,
                returncode=None,
                stdout="",
                stderr="task already running",
            )

        self._running = True
        started_at = datetime.now()
        run_log_path = self._new_run_log_path(started_at)
        self._append_run_log(
            run_log_path,
            "\n".join(
                (
                    f"task: {self.task.name}",
                    f"trigger: {trigger}",
                    f"started_at: {_isoformat(started_at)}",
                    f"scheduled_at: {_isoformat(scheduled_at) if scheduled_at else ''}",
                    "",
                )
            ),
        )
        self._record_status(
            "running",
            enabled=True,
            last_trigger=trigger,
            last_started_at=_isoformat(started_at),
            last_scheduled_at=_isoformat(scheduled_at) if scheduled_at else "",
            last_error="",
            last_stdout_tail="",
            last_stderr_tail="",
            last_log_path=str(run_log_path),
        )
        try:
            result = await self._execute_once(run_log_path)
        except Exception as exc:
            result = self._failed(f"unexpected task error: {exc}", run_log_path)
        finally:
            self._running = False
        finished_at = datetime.now()
        final_fields: dict[str, object] = {
            "last_finished_at": _isoformat(finished_at),
            "last_succeeded": result.succeeded,
            "last_returncode": result.returncode,
            "last_error": "" if result.succeeded else result.stderr,
            "last_stdout_tail": _tail(result.stdout),
            "last_stderr_tail": _tail(result.stderr),
            "last_log_path": result.log_path or str(run_log_path),
        }
        if scheduled_at is not None:
            if result.succeeded:
                final_fields["last_success_scheduled_at"] = _isoformat(scheduled_at)
            else:
                final_fields["last_failed_scheduled_at"] = _isoformat(scheduled_at)
        self._record_status("succeeded" if result.succeeded else "failed", **final_fields)
        return result

    async def _execute_once(self, run_log_path: Path | None) -> PowerShellTaskResult:
        script_path = self.task.script_path
        working_dir = self.task.working_dir
        if not script_path.is_file():
            return self._failed(f"script not found: {script_path}", run_log_path)
        if not working_dir.is_dir():
            return self._failed(f"working dir not found: {working_dir}", run_log_path)
        if self.task.git_pull_enabled:
            git_result = await self._pull_git_updates(run_log_path)
            if not git_result.succeeded:
                return git_result
        if self.task.require_admin and not is_current_process_admin():
            return self._failed("administrator privileges required", run_log_path)
        pre_commands_result = await self._run_pre_commands(run_log_path)
        if pre_commands_result is not None and not pre_commands_result.succeeded:
            return pre_commands_result

        command = self._build_command(script_path)
        logger.info("starting scheduled task %s", self.task.name)
        result = await self._run_command(
            command,
            cwd=working_dir,
            timeout_seconds=self.task.timeout_seconds,
            failure_prefix="task failed",
            run_log_path=run_log_path,
            label="task command",
        )
        succeeded = result.succeeded
        if succeeded:
            logger.info("scheduled task %s completed successfully", self.task.name)
        else:
            logger.warning(
                "scheduled task %s failed with returncode %s",
                self.task.name,
                result.returncode,
            )
        return result

    async def _pull_git_updates(self, run_log_path: Path | None) -> PowerShellTaskResult:
        repo_dir = self.task.git_repo_dir
        if repo_dir is None:
            return self._failed("git repo dir not configured", run_log_path)
        if not repo_dir.is_dir():
            return self._failed(f"git repo dir not found: {repo_dir}", run_log_path)

        credentials = load_git_credentials(
            self.task.git_credentials_ini_path,
            self.task.git_credentials_section,
        )
        command = (
            self.task.git_executable,
            "-c",
            f"safe.directory={repo_dir}",
            "-C",
            str(repo_dir),
            "pull",
            "--ff-only",
        )
        if credentials is not None:
            command = (
                self.task.git_executable,
                "-c",
                f"safe.directory={repo_dir}",
                "-c",
                "credential.helper=",
                "-C",
                str(repo_dir),
                "pull",
                "--ff-only",
            )
        logger.info("pulling git updates before scheduled task %s", self.task.name)
        with git_credentials_env(credentials) as env:
            result = await self._run_command(
                command,
                cwd=repo_dir,
                timeout_seconds=self.task.git_pull_timeout_seconds,
                failure_prefix="git pull failed",
                env=env,
                run_log_path=run_log_path,
                label="git pull",
            )
        if not result.succeeded and result.stderr.startswith("timed out after"):
            return self._failed(
                f"git pull timed out after {self.task.git_pull_timeout_seconds}s",
                run_log_path,
            )
        if not result.succeeded:
            return self._failed(
                f"git pull failed: {result.stderr or result.stdout}",
                run_log_path,
            )

        logger.info("git pull completed before scheduled task %s", self.task.name)
        return result

    async def _run_pre_commands(
        self, run_log_path: Path | None
    ) -> PowerShellTaskResult | None:
        if not self.task.pre_commands:
            return None
        cwd = self.task.pre_command_working_dir or self.task.working_dir
        if not cwd.is_dir():
            return self._failed(f"pre-command working dir not found: {cwd}", run_log_path)
        timeout_seconds = self.task.pre_command_timeout_seconds or self.task.timeout_seconds
        for command in self.task.pre_commands:
            logger.info("starting scheduled pre-command for task %s", self.task.name)
            result = await self._run_command(
                command,
                cwd=cwd,
                timeout_seconds=timeout_seconds,
                failure_prefix="pre-command failed",
                run_log_path=run_log_path,
                label="pre-command",
            )
            if not result.succeeded:
                return self._failed(result.stderr or result.stdout, run_log_path)
        return PowerShellTaskResult(
            task_name=self.task.name,
            succeeded=True,
            returncode=0,
            stdout="",
            stderr="",
            log_path=str(run_log_path),
        )

    async def _run_command(
        self,
        command: tuple[str, ...],
        *,
        cwd: Path,
        timeout_seconds: int,
        failure_prefix: str,
        env: Mapping[str, str] | None = None,
        run_log_path: Path | None = None,
        label: str = "command",
    ) -> PowerShellTaskResult:
        if run_log_path is not None:
            self._append_run_log(
                run_log_path,
                f"[{_isoformat(datetime.now())}] starting {label}: "
                f"{self._format_command(command)}\ncwd: {cwd}",
            )
        try:
            process_kwargs = {
                "cwd": str(cwd),
                "stdout": asyncio.subprocess.PIPE,
                "stderr": asyncio.subprocess.PIPE,
            }
            if env is not None:
                process_kwargs["env"] = dict(env)
            process = await asyncio.create_subprocess_exec(
                *command,
                **process_kwargs,
            )
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout_seconds,
            )
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            if run_log_path is not None:
                self._append_run_log(run_log_path, f"{label} timed out after {timeout_seconds}s")
            return PowerShellTaskResult(
                task_name=self.task.name,
                succeeded=False,
                returncode=None,
                stdout="",
                stderr=f"timed out after {timeout_seconds}s",
                log_path=str(run_log_path) if run_log_path else None,
            )
        except Exception as exc:
            if run_log_path is not None:
                self._append_run_log(run_log_path, f"{label} failed to start: {exc}")
            return PowerShellTaskResult(
                task_name=self.task.name,
                succeeded=False,
                returncode=None,
                stdout="",
                stderr=f"{failure_prefix}: {exc}",
                log_path=str(run_log_path) if run_log_path else None,
            )

        stdout = stdout_bytes.decode("utf-8", errors="replace").strip()
        stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
        if run_log_path is not None:
            self._append_run_log(
                run_log_path,
                "\n".join(
                    (
                        f"[{_isoformat(datetime.now())}] finished {label} "
                        f"returncode={process.returncode}",
                        f"stdout:\n{stdout}",
                        f"stderr:\n{stderr}",
                    )
                ),
            )
        if process.returncode != 0:
            message = stderr or stdout or f"returncode {process.returncode}"
            return PowerShellTaskResult(
                task_name=self.task.name,
                succeeded=False,
                returncode=process.returncode,
                stdout=stdout,
                stderr=message,
                log_path=str(run_log_path) if run_log_path else None,
            )

        return PowerShellTaskResult(
            task_name=self.task.name,
            succeeded=True,
            returncode=process.returncode,
            stdout=stdout,
            stderr=stderr,
            log_path=str(run_log_path) if run_log_path else None,
        )

    def _failed(self, stderr: str, run_log_path: Path | None = None) -> PowerShellTaskResult:
        logger.warning("scheduled task %s failed: %s", self.task.name, stderr)
        if run_log_path is not None:
            self._append_run_log(run_log_path, f"[{_isoformat(datetime.now())}] error: {stderr}")
        return PowerShellTaskResult(
            task_name=self.task.name,
            succeeded=False,
            returncode=None,
            stdout="",
            stderr=stderr,
            log_path=str(run_log_path) if run_log_path else None,
        )

    def _build_command(self, script_path: Path) -> tuple[str, ...]:
        if self.task.command is not None:
            return self.task.command
        return (
            self.task.powershell_executable,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script_path),
            *self.task.script_args,
        )

    def _new_run_log_path(self, started_at: datetime) -> Path | None:
        if self.task.run_log_dir is None:
            return None
        timestamp = started_at.strftime("%Y%m%d-%H%M%S-%f")
        safe_name = "".join(
            char if char.isalnum() or char in ("-", "_") else "_"
            for char in self.task.name
        )
        return self.task.run_log_dir / f"{timestamp}-{safe_name}.log"

    def _append_run_log(self, path: Path | None, content: str) -> None:
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(content.rstrip())
            handle.write("\n")

    def _read_status(self) -> dict[str, object]:
        path = self.task.status_path
        if path is None:
            return {"tasks": {}}
        if not path.is_file():
            return {"tasks": {}}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"tasks": {}}
        if not isinstance(payload, dict):
            return {"tasks": {}}
        tasks = payload.get("tasks")
        if not isinstance(tasks, dict):
            payload["tasks"] = {}
        return payload

    def _record_status(self, status: str, **fields: object) -> None:
        path = self.task.status_path
        if path is None:
            return
        payload = self._read_status()
        tasks = payload.setdefault("tasks", {})
        if not isinstance(tasks, dict):
            tasks = {}
            payload["tasks"] = tasks
        current = tasks.get(self.task.name)
        if not isinstance(current, dict):
            current = {}
        current.update(
            {
                "name": self.task.name,
                "status": status,
                "updated_at": _isoformat(datetime.now()),
            }
        )
        current.update(fields)
        tasks[self.task.name] = current
        payload["updated_at"] = _isoformat(datetime.now())
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(f"{path.name}.tmp")
        temp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        temp_path.replace(path)

    def _has_success_for_schedule(self, scheduled_at: datetime) -> bool:
        payload = self._read_status()
        tasks = payload.get("tasks")
        if not isinstance(tasks, dict):
            return False
        current = tasks.get(self.task.name)
        if not isinstance(current, dict):
            return False
        return current.get("last_success_scheduled_at") == _isoformat(scheduled_at)

    def _format_command(self, command: tuple[str, ...]) -> str:
        return " ".join(f'"{part}"' if " " in part else part for part in command)


def create_installer_build_runner(settings: Settings) -> WeeklyPowerShellTaskRunner:
    return create_installer_build_runners(settings)[0]


def create_installer_build_runners(settings: Settings) -> list[WeeklyPowerShellTaskRunner]:
    installer_script_args: tuple[str, ...] = ()
    if settings.installer_build_skip_version_bump:
        installer_script_args = ("-SkipVersionBump",)
    middleware_task = ScheduledPowerShellTask(
        name="installer_build",
        script_path=Path(settings.installer_build_script_path),
        working_dir=Path(settings.installer_build_working_dir),
        timeout_seconds=settings.installer_build_timeout_seconds,
        weekday=settings.installer_build_weekday,
        hour=settings.installer_build_hour,
        minute=settings.installer_build_minute,
        powershell_executable=settings.installer_build_powershell_executable,
        enabled=settings.installer_build_scheduler_enabled,
        script_args=installer_script_args,
        git_pull_enabled=settings.installer_build_git_pull_enabled,
        git_repo_dir=Path(settings.installer_build_git_repo_dir),
        git_executable=settings.installer_build_git_executable,
        git_pull_timeout_seconds=settings.installer_build_git_pull_timeout_seconds,
        git_credentials_ini_path=Path(settings.installer_build_git_credentials_ini_path),
        git_credentials_section=settings.installer_build_git_credentials_section,
        status_path=Path(settings.installer_build_status_path),
        run_log_dir=Path(settings.installer_build_run_log_dir),
        catch_up_enabled=settings.installer_build_catch_up_enabled,
        catch_up_window_seconds=settings.installer_build_catch_up_window_seconds,
    )
    parameterized_iss_path = Path(settings.parameterized_platform_build_iss_path)
    parameterized_pre_commands: tuple[tuple[str, ...], ...] = ()
    if settings.parameterized_platform_build_release_enabled:
        msbuild_command = (
            settings.parameterized_platform_build_msbuild_executable,
            settings.parameterized_platform_build_project_path,
            "/t:Build",
            f"/p:Configuration={settings.parameterized_platform_build_msbuild_configuration}",
            f"/p:Platform={settings.parameterized_platform_build_msbuild_platform}",
        )
        if settings.parameterized_platform_build_msbuild_target_framework_root_path:
            msbuild_command = (
                *msbuild_command,
                "/p:TargetFrameworkRootPath="
                f"{settings.parameterized_platform_build_msbuild_target_framework_root_path}",
            )
        parameterized_pre_commands = (
            msbuild_command,
        )
    parameterized_task = ScheduledPowerShellTask(
        name="parameterized_platform_build",
        script_path=parameterized_iss_path,
        working_dir=Path(settings.parameterized_platform_build_working_dir),
        timeout_seconds=settings.parameterized_platform_build_timeout_seconds,
        weekday=settings.installer_build_weekday,
        hour=settings.installer_build_hour,
        minute=settings.installer_build_minute,
        enabled=settings.parameterized_platform_build_enabled,
        pre_commands=parameterized_pre_commands,
        pre_command_working_dir=Path(settings.parameterized_platform_build_project_working_dir),
        pre_command_timeout_seconds=settings.parameterized_platform_build_release_timeout_seconds,
        require_admin=settings.parameterized_platform_build_require_admin,
        command=(
            settings.parameterized_platform_build_inno_compiler_executable,
            str(parameterized_iss_path),
        ),
        git_pull_enabled=settings.parameterized_platform_build_git_pull_enabled,
        git_repo_dir=Path(settings.parameterized_platform_build_git_repo_dir),
        git_executable=settings.parameterized_platform_build_git_executable,
        git_pull_timeout_seconds=settings.parameterized_platform_build_git_pull_timeout_seconds,
        git_credentials_ini_path=Path(
            settings.parameterized_platform_build_git_credentials_ini_path
        ),
        git_credentials_section=settings.parameterized_platform_build_git_credentials_section,
        status_path=Path(settings.installer_build_status_path),
        run_log_dir=Path(settings.installer_build_run_log_dir),
        catch_up_enabled=settings.installer_build_catch_up_enabled,
        catch_up_window_seconds=settings.installer_build_catch_up_window_seconds,
    )
    return [
        WeeklyPowerShellTaskRunner(middleware_task),
        WeeklyPowerShellTaskRunner(parameterized_task),
    ]
