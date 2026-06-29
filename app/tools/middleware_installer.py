import logging
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.downloads.service import register_download_file
from app.llm.git_summary import GitLogSummarizer
from app.llm.ollama_client import OllamaClient
from app.tools.schemas import ActionDirective, ToolResult

TOOL_NAME = "send_middleware_installer_package"
PARAMETERIZED_TOOL_NAME = "send_parameterized_platform_installer_package"
INSTALLER_PATTERNS = ("*.exe", "*.msi", "*.zip")
GIT_LOG_TIMEOUT_SECONDS = 60
COMMON_WINDOWS_GIT_EXECUTABLES = (
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files\Git\bin\git.exe",
    r"C:\Program Files (x86)\Git\cmd\git.exe",
    r"C:\Program Files (x86)\Git\bin\git.exe",
)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InstallerPackageSpec:
    tool_name: str
    platform_key: str
    display_name: str
    output_dir: Path
    git_repo_dir: str
    git_executable: str
    git_timeout_seconds: int


def middleware_installer_spec(settings: Settings) -> InstallerPackageSpec:
    return InstallerPackageSpec(
        tool_name=TOOL_NAME,
        platform_key="middleware_platform",
        display_name="中间件平台",
        output_dir=Path(settings.installer_build_working_dir) / "Output",
        git_repo_dir=settings.installer_build_git_repo_dir,
        git_executable=settings.installer_build_git_executable,
        git_timeout_seconds=settings.installer_build_git_pull_timeout_seconds,
    )


def parameterized_platform_installer_spec(settings: Settings) -> InstallerPackageSpec:
    return InstallerPackageSpec(
        tool_name=PARAMETERIZED_TOOL_NAME,
        platform_key="parameterized_platform",
        display_name="参数化平台",
        output_dir=Path(settings.parameterized_platform_build_working_dir) / "Output",
        git_repo_dir=settings.parameterized_platform_build_git_repo_dir,
        git_executable=settings.parameterized_platform_build_git_executable,
        git_timeout_seconds=settings.parameterized_platform_build_git_pull_timeout_seconds,
    )


def package_git_log_window(packaged_at: datetime) -> tuple[datetime, datetime]:
    until = packaged_at.astimezone().replace(tzinfo=None) if packaged_at.tzinfo else packaged_at
    return until - timedelta(days=7), until


def find_latest_installer_package(output_dir: Path) -> Path:
    candidates: list[Path] = []
    for pattern in INSTALLER_PATTERNS:
        candidates.extend(path for path in output_dir.glob(pattern) if path.is_file())
    if not candidates:
        raise FileNotFoundError(f"installer package not found in {output_dir}")
    return max(candidates, key=lambda path: (path.stat().st_mtime, path.name))


def send_middleware_installer_package(
    args: dict[str, object],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    del args
    return send_installer_package(
        context=context,
        settings=settings,
        spec=middleware_installer_spec(settings),
    )


def send_parameterized_platform_installer_package(
    args: dict[str, object],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    del args
    return send_installer_package(
        context=context,
        settings=settings,
        spec=parameterized_platform_installer_spec(settings),
    )


def send_installer_package(
    *,
    context: dict[str, Any],
    settings: Settings,
    spec: InstallerPackageSpec,
) -> ToolResult:
    output_dir = spec.output_dir
    try:
        package_path = find_latest_installer_package(output_dir)
    except FileNotFoundError:
        return ToolResult(
            ok=False,
            tool_name=spec.tool_name,
            message=f"无法发送安装包：未找到{spec.display_name}安装包。",
            error_code="INSTALLER_PACKAGE_NOT_FOUND",
        )

    try:
        download = register_download_file(settings, package_path)
    except (FileNotFoundError, ValueError) as exc:
        return ToolResult(
            ok=False,
            tool_name=spec.tool_name,
            message="无法发送安装包：创建下载链接失败。",
            error_code="DOWNLOAD_LINK_CREATE_FAILED",
            data={"error": str(exc), "source_file_name": package_path.name},
        )

    since, until = package_git_log_window(download.packaged_at)
    git_log_status = "ok"
    try:
        git_log_result = _read_git_log(settings=settings, spec=spec, since=since, until=until)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning(
            "%s git log unavailable: %s",
            spec.tool_name,
            str(exc)[-500:],
        )
        git_log_status = "unavailable"
        summary = _git_log_unavailable_summary(spec.display_name)
    else:
        if git_log_result.returncode != 0:
            logger.warning(
                "%s git log failed with code %s: %s",
                spec.tool_name,
                git_log_result.returncode,
                git_log_result.stderr[-500:],
            )
            git_log_status = "unavailable"
            summary = _git_log_unavailable_summary(spec.display_name)
        else:
            try:
                summary = _summarize_git_log(
                    context=context,
                    settings=settings,
                    git_log=git_log_result.stdout,
                    since=since,
                    until=until,
                )
            except Exception as exc:
                summary = GitLogSummarizer.fallback_summary(
                    git_log=git_log_result.stdout,
                    since=since,
                    until=until,
                )
                summary += f"\n\n> LLM 摘要暂不可用，已使用提交标题生成简介：{exc}"
    summary = GitLogSummarizer.clean_summary_output(summary)

    markdown = _build_release_markdown(
        display_name=spec.display_name,
        package_name=download.file_name,
        packaged_at=download.packaged_at,
        download_url=download.download_url,
        since=since,
        until=until,
        summary=summary,
    )
    action = _build_delivery_action(markdown=markdown, context=context)
    return ToolResult(
        ok=True,
        tool_name=spec.tool_name,
        message=f"已生成{spec.display_name}安装包下载链接和改动简介。",
        suggested_actions=[action],
        data={
            "reply_target": "group",
            "platform": spec.platform_key,
            "source_file_name": package_path.name,
            "download_file_id": download.file_id,
            "download_file_name": download.file_name,
            "download_url": download.download_url,
            "download_count": download.download_count,
            "packaged_at": download.packaged_at.isoformat(),
            "git_since": since.isoformat(sep=" "),
            "git_until": until.isoformat(sep=" "),
            "git_log_status": git_log_status,
        },
    )

def _read_git_log(
    settings: Settings,
    spec: InstallerPackageSpec,
    *,
    since: datetime,
    until: datetime,
) -> subprocess.CompletedProcess:
    command = (
        resolve_git_executable(spec.git_executable),
        "-c",
        f"safe.directory={spec.git_repo_dir}",
        "-C",
        spec.git_repo_dir,
        "log",
        f"--since={since.strftime('%Y-%m-%d %H:%M:%S')}",
        f"--until={until.strftime('%Y-%m-%d %H:%M:%S')}",
        "--date=iso-strict",
        "--pretty=format:%h\t%ad\t%s",
    )
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=min(spec.git_timeout_seconds, GIT_LOG_TIMEOUT_SECONDS),
        check=False,
    )


def resolve_git_executable(configured_executable: str) -> str:
    executable = configured_executable.strip() or "git.exe"
    if Path(executable).parent != Path("."):
        return executable

    discovered = shutil.which(executable)
    if discovered:
        return discovered

    for candidate in COMMON_WINDOWS_GIT_EXECUTABLES:
        if Path(candidate).is_file():
            return candidate
    return executable


def _summarize_git_log(
    *,
    context: dict[str, Any],
    settings: Settings,
    git_log: str,
    since: datetime,
    until: datetime,
) -> str:
    summarizer = context.get("git_log_summarizer")
    if summarizer is None:
        summarizer = GitLogSummarizer(
            OllamaClient(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                fallback_model=settings.ollama_fallback_model,
                timeout_seconds=settings.ollama_timeout_seconds,
                temperature=settings.ollama_temperature,
            )
        )
    return summarizer.summarize(git_log=git_log, since=since, until=until)


def _git_log_unavailable_summary(display_name: str) -> str:
    return (
        "### 改动简介\n\n"
        f"- Git 日志暂不可用，已先发送{display_name}安装包下载链接。\n"
        "- 请查看服务日志确认 git 可执行文件、仓库路径或仓库访问权限。"
    )


def _build_release_markdown(
    *,
    display_name: str,
    package_name: str,
    packaged_at: datetime,
    download_url: str,
    since: datetime,
    until: datetime,
    summary: str,
) -> str:
    return (
        f"## {display_name}安装包\n\n"
        f"- 安装包：{package_name}\n"
        f"- 打包时间：{packaged_at.astimezone().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"- 下载链接：[打开下载页面]({download_url})\n"
        f"- 下载地址：{download_url}\n"
        f"- Git 日志范围：{since.strftime('%Y-%m-%d %H:%M:%S')} "
        f"到 {until.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
        f"{summary.strip()}"
    )


def _build_delivery_action(*, markdown: str, context: dict[str, Any]) -> ActionDirective:
    open_conversation_id = str(context.get("open_conversation_id") or "").strip()
    if open_conversation_id:
        return ActionDirective(
            action="GROUP_PUSH",
            message_type="markdown",
            target_conversation_id=open_conversation_id,
            title=_extract_markdown_title(markdown),
            content=markdown,
        )
    user_id = str(context.get("user_id") or "").strip()
    return ActionDirective(
        action="SESSION_REPLY",
        message_type="markdown",
        title=_extract_markdown_title(markdown),
        content=markdown,
        at_user_ids=[user_id] if user_id else [],
    )


def _extract_markdown_title(markdown: str) -> str:
    first_line = markdown.splitlines()[0].strip()
    return first_line.lstrip("#").strip() or "安装包"
