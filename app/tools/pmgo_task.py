from typing import Any

from app.core.config import Settings
from app.pmgo.service import PmgoTaskApplicationService
from app.tools.schemas import ToolResult


def create_pmgo_task(
    args: dict[str, Any],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    return PmgoTaskApplicationService(settings).apply(args, context)
