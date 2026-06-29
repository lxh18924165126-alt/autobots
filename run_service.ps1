$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$LogDir = Join-Path $ProjectRoot "logs"
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}

$Port = 16498
$EnvFile = Join-Path $ProjectRoot ".env"
if (Test-Path $EnvFile) {
    foreach ($Line in Get-Content -Path $EnvFile) {
        if ($Line -match "^\s*PORT\s*=\s*(.+?)\s*$") {
            $Port = $Matches[1].Trim().Trim('"').Trim("'")
            break
        }
    }
}

$Uvicorn = Join-Path $ProjectRoot ".venv\Scripts\uvicorn.exe"
if (-not (Test-Path $Uvicorn)) {
    throw "Missing uvicorn executable: $Uvicorn. Create .venv and install requirements first."
}

$env:PYTHONUNBUFFERED = "1"
$env:PYTHONPATH = $ProjectRoot

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$LogFile = Join-Path $LogDir "service-$Timestamp.log"

"[$(Get-Date -Format o)] Starting dingtalk-local-llm-agent-bot on 0.0.0.0:$Port" | Out-File -FilePath $LogFile -Encoding utf8 -Append
$PreviousErrorActionPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $Uvicorn app.main:app --host 0.0.0.0 --port $Port *>> $LogFile
$ExitCode = $LASTEXITCODE
$ErrorActionPreference = $PreviousErrorActionPreference
"[$(Get-Date -Format o)] Service process exited with code $ExitCode" | Out-File -FilePath $LogFile -Encoding utf8 -Append
exit $ExitCode
