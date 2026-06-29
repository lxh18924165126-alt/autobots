import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "repackage_and_restart_windows_service.ps1"


def test_service_repackage_script_supports_safe_dry_run() -> None:
    completed = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
            "-DryRun",
            "-SkipHealthCheck",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert completed.returncode == 0, completed.stderr
    output = completed.stdout
    assert "DRY RUN" in output
    assert "Skipping administrator check because -DryRun was provided." in output
    assert "install_windows_service.ps1 install" in output
    assert "install_windows_service.ps1 restart" in output
    assert "DingTalkLocalLLMAgentBot" in output
    assert "repackage-and-restart plan completed" in output
