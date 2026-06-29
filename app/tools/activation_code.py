from typing import Any

from app.activation.service import ActivationCodeApplicationService
from app.core.config import Settings
from app.tools.schemas import ToolResult


def apply_activation_code(
    args: dict[str, Any],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    return ActivationCodeApplicationService(settings).apply(args, context)
