$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

if (-not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Missing .venv. Create it with: py -3.10 -m venv .venv"
    exit 1
}

.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 16498 --reload
