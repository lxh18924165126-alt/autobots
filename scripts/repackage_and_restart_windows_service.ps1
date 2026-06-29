param(
    [string]$ServiceName = "DingTalkLocalLLMAgentBot",
    [switch]$SkipDependencyInstall,
    [switch]$SkipHealthCheck,
    [switch]$SkipAdminCheck,
    [switch]$DryRun,
    [int]$HealthTimeoutSeconds = 45,
    [string]$HealthUrl = ""
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$InstallScript = Join-Path $ProjectRoot "scripts\install_windows_service.ps1"
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$ExpectedServiceName = "DingTalkLocalLLMAgentBot"

function Write-Step {
    param([Parameter(Mandatory = $true)][string]$Message)
    Write-Host "[repackage-service] $Message"
}

function Assert-Admin {
    if ($DryRun) {
        Write-Step "Skipping administrator check because -DryRun was provided."
        return
    }
    if ($SkipAdminCheck) {
        Write-Step "Skipping administrator check because -SkipAdminCheck was provided."
        return
    }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw "This script requires an elevated PowerShell session. Re-run PowerShell as Administrator."
    }
}

function Assert-ProjectLayout {
    if ($ServiceName -ne $ExpectedServiceName) {
        throw "Unsupported service name '$ServiceName'. This project script only manages '$ExpectedServiceName'."
    }
    if (-not (Test-Path $InstallScript)) {
        throw "Missing Windows Service install script: $InstallScript"
    }
    if (-not (Test-Path $Python)) {
        throw "Missing virtualenv Python executable: $Python"
    }
    if (-not (Test-Path (Join-Path $ProjectRoot "app\main.py"))) {
        throw "Project root check failed. app\main.py was not found under $ProjectRoot"
    }
}

function Get-ServicePort {
    $envFile = Join-Path $ProjectRoot ".env"
    if (-not (Test-Path $envFile)) {
        return "16498"
    }
    foreach ($line in Get-Content -LiteralPath $envFile) {
        if ($line -match "^\s*PORT\s*=\s*(.+?)\s*$") {
            $port = $Matches[1].Trim().Trim('"').Trim("'")
            if ($port) {
                return $port
            }
        }
    }
    return "16498"
}

function Invoke-ProjectScript {
    param(
        [Parameter(Mandatory = $true)][string]$Action,
        [string[]]$ExtraArgs = @()
    )
    $display = "install_windows_service.ps1 $Action"
    if ($ExtraArgs.Count -gt 0) {
        $display = "$display $($ExtraArgs -join ' ')"
    }
    if ($DryRun) {
        Write-Step "DRY RUN: would run $display"
        return
    }

    Write-Step "Running $display"
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $InstallScript $Action @ExtraArgs
    if ($LASTEXITCODE -ne 0) {
        throw "$display failed with exit code $LASTEXITCODE"
    }
}

function Wait-HealthCheck {
    if ($SkipHealthCheck) {
        Write-Step "Skipping health check because -SkipHealthCheck was provided."
        return
    }

    $targetUrl = $HealthUrl
    if (-not $targetUrl) {
        $targetUrl = "http://127.0.0.1:$(Get-ServicePort)/health"
    }
    if ($DryRun) {
        Write-Step "DRY RUN: would poll $targetUrl for up to $HealthTimeoutSeconds seconds"
        return
    }

    $deadline = (Get-Date).AddSeconds($HealthTimeoutSeconds)
    do {
        try {
            $response = Invoke-RestMethod -Uri $targetUrl -TimeoutSec 3
            if ($response.ok -eq $true) {
                Write-Step "Health check passed: $targetUrl"
                return
            }
        } catch {
            Start-Sleep -Seconds 2
        }
    } while ((Get-Date) -lt $deadline)

    throw "Health check did not pass before timeout: $targetUrl"
}

function Show-ServiceStatus {
    if ($DryRun) {
        Write-Step "DRY RUN: would query service status for $ServiceName"
        return
    }
    $service = Get-Service -Name $ServiceName -ErrorAction Stop
    Write-Step "Service status: $($service.Name) $($service.Status)"
}

Write-Step "Starting repackage-and-restart plan for $ServiceName"
if ($DryRun) {
    Write-Step "DRY RUN mode is enabled; no service changes will be made."
}

Assert-ProjectLayout
Assert-Admin

$installArgs = @()
if ($SkipDependencyInstall) {
    $installArgs += "-SkipDependencyInstall"
}

Invoke-ProjectScript -Action "install" -ExtraArgs $installArgs
Invoke-ProjectScript -Action "restart"
Show-ServiceStatus
Wait-HealthCheck

Write-Step "repackage-and-restart plan completed for $ServiceName"
