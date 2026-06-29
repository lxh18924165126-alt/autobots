import re
from pathlib import Path
from typing import Any

import psutil

from app.core.config import Settings
from app.tools.schemas import GeneratedFile, ToolResult
from app.utils.paths import ensure_child_path


def system_status(
    _args: dict[str, Any],
    _context: dict[str, Any],
    _settings: Settings,
) -> ToolResult:
    data = {
        "cpu_percent": psutil.cpu_percent(interval=0),
        "memory": psutil.virtual_memory()._asdict(),
        "disk": psutil.disk_usage(str(Path.cwd()))._asdict(),
        "boot_time": psutil.boot_time(),
    }
    return ToolResult(
        ok=True,
        tool_name="system_status",
        message="系统状态查询完成",
        data=data,
    )


def generate_text_report(
    args: dict[str, Any],
    _context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    title = str(args.get("title") or "report")
    content = str(args.get("content") or "")
    safe_title = re.sub(r"[^A-Za-z0-9_.\-\u4e00-\u9fa5]+", "_", title).strip("._")
    if not safe_title:
        safe_title = "report"
    workspace = Path(settings.workspace_dir)
    report_dir = ensure_child_path(workspace, workspace / "reports")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = ensure_child_path(report_dir, report_dir / f"{safe_title}.txt")
    report_path.write_text(content, encoding="utf-8")

    return ToolResult(
        ok=True,
        tool_name="generate_text_report",
        message="报告已生成",
        files=[
            GeneratedFile(
                path=str(report_path),
                file_name=report_path.name,
                file_type="txt",
            )
        ],
    )
