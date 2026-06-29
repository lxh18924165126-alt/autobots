param(
    [ValidateSet("install", "start", "stop", "restart", "remove", "status")]
    [string]$Action = "install",
    [switch]$SkipDependencyInstall
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$ServiceName = "DingTalkLocalLLMAgentBot"
$ServiceDisplayName = "DingTalk Local LLM Agent Bot"
$ServiceDir = Join-Path $ProjectRoot "data\windows-service"
$ServiceExe = Join-Path $ServiceDir "$ServiceName.exe"
$ServiceXml = Join-Path $ServiceDir "$ServiceName.xml"

function Assert-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "This action requires an elevated PowerShell session. Re-run PowerShell as Administrator."
    }
}

function Assert-Python {
    if (-not (Test-Path $Python)) {
        throw "Missing virtualenv Python executable: $Python"
    }
}

function Get-ServicePort {
    $envFile = Join-Path $ProjectRoot ".env"
    if (-not (Test-Path $envFile)) {
        return "16498"
    }

    foreach ($line in Get-Content -Path $envFile) {
        if ($line -match "^\s*PORT\s*=\s*(.+?)\s*$") {
            $port = $Matches[1].Trim().Trim('"').Trim("'")
            if ($port) {
                return $port
            }
        }
    }
    return "16498"
}

function Resolve-WinSW {
    $command = Get-Command winsw -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $wingetWinSw = Get-ChildItem -Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" `
        -Recurse -Filter "winsw.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
    if ($wingetWinSw) {
        return $wingetWinSw
    }

    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "WinSW is not installed and winget is unavailable. Install WinSW first."
    }

    winget install --id CloudBees.WindowsServiceWrapper.3 -e `
        --accept-source-agreements --accept-package-agreements --silent

    $installed = Get-ChildItem -Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" `
        -Recurse -Filter "winsw.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
    if (-not $installed) {
        throw "WinSW installation completed, but winsw.exe was not found."
    }
    return $installed
}

function Write-WinSWConfig {
    New-Item -ItemType Directory -Path $ServiceDir -Force | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $ProjectRoot "logs") -Force | Out-Null

    $winSw = Resolve-WinSW
    Copy-Item -Path $winSw -Destination $ServiceExe -Force

    $port = Get-ServicePort
    $escapedProjectRoot = [Security.SecurityElement]::Escape($ProjectRoot)
    $escapedPython = [Security.SecurityElement]::Escape($Python)
    $escapedLogs = [Security.SecurityElement]::Escape((Join-Path $ProjectRoot "logs"))
    $arguments = [Security.SecurityElement]::Escape(
        "-m uvicorn app.main:app --host 0.0.0.0 --port $port"
    )

    $xml = @"
<service>
  <id>$ServiceName</id>
  <name>$ServiceDisplayName</name>
  <description>FastAPI backend for the DingTalk local LLM agent bot.</description>
  <executable>$escapedPython</executable>
  <arguments>$arguments</arguments>
  <workingdirectory>$escapedProjectRoot</workingdirectory>
  <env name="PYTHONUNBUFFERED" value="1" />
  <env name="PYTHONPATH" value="$escapedProjectRoot" />
  <logpath>$escapedLogs</logpath>
  <log mode="roll-by-size">
    <sizeThreshold>10485760</sizeThreshold>
    <keepFiles>8</keepFiles>
  </log>
  <onfailure action="restart" delay="60 sec" />
  <onfailure action="restart" delay="60 sec" />
  <onfailure action="restart" delay="60 sec" />
</service>
"@
    Set-Content -Path $ServiceXml -Value $xml -Encoding UTF8
}

function Invoke-WinSW {
    param([Parameter(Mandatory = $true)][string]$Command)
    if (-not (Test-Path $ServiceExe)) {
        throw "Missing service wrapper executable: $ServiceExe. Run install first."
    }
    & $ServiceExe $Command
}

function Remove-ExistingServiceIfPresent {
    $service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    if (-not $service) {
        return
    }

    try {
        if (Test-Path $ServiceExe) {
            & $ServiceExe stop
            & $ServiceExe uninstall
            return
        }
    } catch {
        Write-Host "WinSW uninstall skipped: $($_.Exception.Message)"
    }

    sc.exe stop $ServiceName | Out-Host
    sc.exe delete $ServiceName | Out-Host
    Start-Sleep -Seconds 2
}

Assert-Python

switch ($Action) {
    "install" {
        Assert-Admin
        if ($SkipDependencyInstall) {
            Write-Host "Skipping dependency installation because -SkipDependencyInstall was provided."
        } else {
            & $Python -m pip install -r (Join-Path $ProjectRoot "requirements.txt")
        }
        Remove-ExistingServiceIfPresent
        Write-WinSWConfig
        Invoke-WinSW install
        Invoke-WinSW start
    }
    "start" {
        Assert-Admin
        Invoke-WinSW start
    }
    "stop" {
        Assert-Admin
        Invoke-WinSW stop
    }
    "restart" {
        Assert-Admin
        Invoke-WinSW restart
    }
    "remove" {
        Assert-Admin
        if (Test-Path $ServiceExe) {
            try {
                Invoke-WinSW stop
            } catch {
                Write-Host "Service stop skipped: $($_.Exception.Message)"
            }
            Invoke-WinSW uninstall
        } else {
            Remove-ExistingServiceIfPresent
        }
    }
    "status" {
        if (Test-Path $ServiceExe) {
            Invoke-WinSW status
        } else {
            sc.exe query $ServiceName
        }
    }
}
