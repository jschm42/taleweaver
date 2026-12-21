# TaleWeaver Docker Update Script (PowerShell)
# Pulls the latest changes and recreates the container.

param(
    [switch]$NoPull
)

$ErrorActionPreference = "Stop"

# Navigate to repository root
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
Set-Location (Split-Path -Parent $scriptDir)

Write-Host "--- TaleWeaver Docker Update ---" -ForegroundColor Cyan

$oldHead = (git rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Failed to read current Git HEAD." -ForegroundColor Red
    exit 1
}

if (-not $NoPull) {
    Write-Host "[*] Pulling latest changes from Git..." -ForegroundColor Yellow
    git pull
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[!] git pull failed. Please check the error messages above." -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

# Rebuild and restart
Write-Host "[*] Rebuilding and restarting container..." -ForegroundColor Yellow
docker compose up -d --build --remove-orphans
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Docker rebuild/restart failed. Please check the error messages above." -ForegroundColor Red
    exit $LASTEXITCODE
}

# nginx.conf is bind-mounted as a single file. `git pull` replaces the file (new inode), so the
# running container keeps seeing the old one, and `up -d` does not recreate nginx because its
# image and compose definition did not change. Recreate it whenever the nginx config changed.
if (-not $NoPull) {
    git diff --quiet $oldHead HEAD -- nginx/ docker-compose.yml
    $diffExit = $LASTEXITCODE
    if ($diffExit -eq 1) {
        Write-Host "[*] nginx configuration changed, recreating nginx..." -ForegroundColor Yellow
        docker compose up -d --force-recreate --no-deps nginx
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[!] Failed to recreate nginx container." -ForegroundColor Red
            exit $LASTEXITCODE
        }
    } elseif ($diffExit -gt 1) {
        Write-Host "[!] Failed to compare nginx configuration changes." -ForegroundColor Red
        exit $diffExit
    }
}

Write-Host "--------------------------------" -ForegroundColor Green
Write-Host "[+] TaleWeaver has been updated and restarted!" -ForegroundColor Green
Write-Host "--------------------------------" -ForegroundColor Green
