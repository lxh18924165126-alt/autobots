from typing import Any

from app.core.config import Settings
from app.pmgo.batch_service import PmgoTaskBatchApplicationService
from app.tools.schemas import ToolResult


def create_pmgo_task_batch(
    args: dict[str, Any],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    return PmgoTaskBatchApplicationService(settings).apply(args, context)
