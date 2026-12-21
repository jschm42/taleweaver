# TaleWeaver Docker Setup Script (PowerShell)
# Builds and starts the TaleWeaver container with the Nginx reverse proxy.

$ErrorActionPreference = "Stop"

# Navigate to repository root
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
Set-Location (Split-Path -Parent $scriptDir)

Write-Host "--- TaleWeaver Docker Setup ---" -ForegroundColor Cyan

# Check for .env file
if (-not (Test-Path ".env" -PathType Leaf)) {
    Write-Host "[!] .env file not found. Creating from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "[i] Please edit the .env file and set your ENCRYPTION_KEY and API keys." -ForegroundColor Cyan
}

# Reads KEY from .env (last occurrence, quotes and trailing comments stripped)
function Get-EnvValue {
    param(
        [string]$Key,
        [string]$Default
    )
    if (-not (Test-Path ".env" -PathType Leaf)) { return $Default }
    $line = Get-Content ".env" | Where-Object { $_ -match "^\s*$Key\s*=" } | Select-Object -Last 1
    if (-not $line) { return $Default }
    $value = ($line -split "=", 2)[1].Split("#")[0].Trim().Trim('"').Trim("'")
    if ($value) { return $value }
    return $Default
}

# Read Docker port and data directory from .env (falls back to legacy FRONTEND_PORT)
$legacyFrontendPort = Get-EnvValue "FRONTEND_PORT" "5173"
$dockerHttpsPort = Get-EnvValue "DOCKER_HTTPS_PORT" $legacyFrontendPort
$dockerDataDir = Get-EnvValue "DOCKER_DATA_DIR" "./data-docker"

# Create data directory and nginx SSL directory if they don't exist
New-Item -ItemType Directory -Force -Path $dockerDataDir | Out-Null
New-Item -ItemType Directory -Force -Path "nginx/ssl" | Out-Null

# Fix common Docker mount issue where Docker creates a directory if the file is missing
if (Test-Path "nginx/nginx.conf" -PathType Container) {
    Write-Host "[!] nginx/nginx.conf is a directory. Removing it to allow file mount..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force "nginx/nginx.conf"
}

# Restore nginx.conf if missing. It is versioned in the repository; a second copy here would
# drift from it (HTTP/2, Host header, proxy timeouts, security headers).
if (-not (Test-Path "nginx/nginx.conf" -PathType Leaf)) {
    Write-Host "[*] nginx/nginx.conf missing, restoring it from Git..." -ForegroundColor Yellow
    git checkout -- nginx/nginx.conf
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[!] Could not restore nginx/nginx.conf. Copy it from the TaleWeaver repository and run this script again." -ForegroundColor Red
        exit 1
    }
}

# Generate self-signed SSL certificate if it doesn't exist
if (-not (Test-Path "nginx/ssl/nginx.crt" -PathType Leaf)) {
    Write-Host "[*] Generating self-signed SSL certificate..." -ForegroundColor Yellow
    $sslPath = (Resolve-Path "nginx/ssl").Path
    docker run --rm -v "${sslPath}:/export" alpine sh -c "apk add --no-cache openssl && openssl req -x509 -nodes -days 365 -newkey rsa:2048 -keyout /export/nginx.key -out /export/nginx.crt -subj '/CN=localhost'"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[!] Failed to generate self-signed SSL certificate." -ForegroundColor Red
        exit 1
    }
}

# Build and start
Write-Host "[*] Building and starting container..." -ForegroundColor Yellow
docker compose up -d --build
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Docker build failed. Please check the error messages above." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "--------------------------------" -ForegroundColor Green
Write-Host "[+] TaleWeaver is now running with HTTPS!" -ForegroundColor Green
Write-Host "[+] Access the UI at: https://localhost:$dockerHttpsPort" -ForegroundColor Green
Write-Host "[+] Example adventures are available in the adventure library (portal)"
Write-Host "[+] (Set TALEWEAVER_PREFETCH_ADVENTURES=1 to pre-download them on first boot)"
Write-Host "[+] Logs: docker compose logs -f"
Write-Host "--------------------------------" -ForegroundColor Green
