import subprocess

import pytest

from app.tools.windows_command import WindowsCommandExecutor

SERVICE_SCHEMA = {
    "service_name": {
        "type": "string",
        "pattern": "^[A-Za-z0-9_.-]{1,80}$",
        "required": True,
    }
}


def test_windows_command_rejects_dangerous_characters():
    executor = WindowsCommandExecutor()

    with pytest.raises(ValueError, match="dangerous"):
        executor.render_command(
            ["sc.exe", "query", "{{service_name}}"],
            {"service_name": "Spooler & whoami"},
            SERVICE_SCHEMA,
        )


def test_windows_command_rejects_unknown_placeholder():
    executor = WindowsCommandExecutor()

    with pytest.raises(ValueError, match="missing"):
        executor.render_command(["sc.exe", "query", "{{missing}}"], {}, SERVICE_SCHEMA)


def test_windows_command_execute_uses_shell_false(monkeypatch):
    captured = {}

    def fake_run(args, *, shell, capture_output, text, timeout):
        captured.update(
            {
                "args": args,
                "shell": shell,
                "capture_output": capture_output,
                "text": text,
                "timeout": timeout,
            }
        )
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout="SERVICE_RUNNING",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    executor = WindowsCommandExecutor()

    result = executor.execute(
        command_template=["sc.exe", "query", "{{service_name}}"],
        args={"service_name": "Spooler"},
        args_schema=SERVICE_SCHEMA,
        timeout_seconds=5,
    )

    assert captured["shell"] is False
    assert captured["args"] == ["sc.exe", "query", "Spooler"]
    assert result.ok is True
    assert result.data["returncode"] == 0
