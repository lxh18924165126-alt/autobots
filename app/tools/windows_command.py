import re
import subprocess
from typing import Any

from app.tools.schemas import ToolResult

DANGEROUS_CHARS = ("&", "|", ";", "`", "$", ">", "<", "\n", "\r")
PLACEHOLDER_PATTERN = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")


class WindowsCommandExecutor:
    def __init__(self, max_output_chars: int = 4000) -> None:
        self.max_output_chars = max_output_chars

    def render_command(
        self,
        command_template: list[str],
        args: dict[str, Any],
        args_schema: dict[str, dict[str, Any]],
    ) -> list[str]:
        self.validate_args(args, args_schema)
        rendered: list[str] = []
        for part in command_template:
            rendered.append(self._render_part(part, args))
        return rendered

    def execute(
        self,
        *,
        command_template: list[str],
        args: dict[str, Any],
        args_schema: dict[str, dict[str, Any]],
        timeout_seconds: int,
    ) -> ToolResult:
        command = self.render_command(command_template, args, args_schema)
        completed = subprocess.run(
            command,
            shell=False,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
        stdout = self._safe_output(completed.stdout)
        stderr = self._safe_output(completed.stderr)
        return ToolResult(
            ok=completed.returncode == 0,
            tool_name="windows_command",
            message=stdout or stderr or f"returncode={completed.returncode}",
            data={
                "returncode": completed.returncode,
                "stdout": stdout,
                "stderr": stderr,
            },
        )

    def validate_args(self, args: dict[str, Any], args_schema: dict[str, dict[str, Any]]) -> None:
        for name, schema in args_schema.items():
            if schema.get("required") and name not in args:
                raise ValueError(f"missing required argument: {name}")
            if name not in args:
                continue
            value = str(args[name])
            if any(char in value for char in DANGEROUS_CHARS):
                raise ValueError(f"dangerous characters are not allowed in argument: {name}")
            pattern = schema.get("pattern")
            if pattern and re.fullmatch(pattern, value) is None:
                raise ValueError(f"argument does not match schema: {name}")

    def _render_part(self, part: str, args: dict[str, Any]) -> str:
        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            if name not in args:
                raise ValueError(f"missing argument for placeholder: {name}")
            return str(args[name])

        return PLACEHOLDER_PATTERN.sub(replace, part)

    def _safe_output(self, output: str) -> str:
        if len(output) <= self.max_output_chars:
            return output
        return f"{output[: self.max_output_chars]}...[truncated]"
