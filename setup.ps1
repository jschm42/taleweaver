# TaleWeaver Setup Script (PowerShell)
# This script sets up the Python environment, database, and frontend dependencies.

param (
    [switch]$SkipStart
)

$ErrorActionPreference = "Stop"

# Change directory to the repository root directory
$scriptPath = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if ($scriptPath) { Set-Location $scriptPath } else { $scriptPath = (Get-Location).Path }

Write-Host "--- TaleWeaver Setup ---" -ForegroundColor Cyan

# Helper: set or append a key=value pair in .env
# If the key line already exists it is replaced, otherwise appended.
function Set-EnvKey {
    param([string]$Key, [string]$Value)
    $content = Get-Content ".env" -Raw
    if ($content -match "(?m)^${Key}=") {
        $content = $content -replace "(?m)^${Key}=.*", "${Key}=${Value}"
    } else {
        $content = $content.TrimEnd() + "`r`n${Key}=${Value}`r`n"
    }
    Set-Content ".env" $content -NoNewline
}

# 1. Environment Variables (.env)
$envCreated = $false
if (-not (Test-Path ".env")) {
    Write-Host "[*] Creating .env from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    $envCreated = $true
}

$envFile = Get-Content ".env" -Raw
if ($envFile -notmatch "PROJECT_NAME=") {
    $envFile = "PROJECT_NAME=`"TaleWeaver`"`r`n" + $envFile
} else {
    $envFile = $envFile -replace "PROJECT_NAME=.*", "PROJECT_NAME=`"TaleWeaver`""
}
Set-Content ".env" $envFile

# 2. Dependency Management (Python 3.13 + Poetry, both set up here when missing)

# Runs a command and returns its output, or $null when it is missing or fails.
# Windows PowerShell turns redirected native stderr into terminating errors, hence the catch.
function Invoke-Quiet {
    param([string]$Command, [string[]]$Arguments)
    try {
        $output = & $Command @Arguments 2>$null
        if ($LASTEXITCODE -eq 0) { return $output }
    } catch { }
    return $null
}

# Returns the path of a usable Python 3.13, or $null
function Find-Python313 {
    $probe = "import ensurepip, sys; assert sys.version_info[:2] == (3, 13); print(sys.executable)"
    foreach ($candidate in @(@("py", "-3.13"), @("python3.13"), @("python"), @("python3"))) {
        $arguments = @($candidate | Select-Object -Skip 1) + @("-c", $probe)
        $path = Invoke-Quiet $candidate[0] $arguments
        if ($path) { return $path }
    }
    return $null
}

# Downloads Python 3.13 for the current user with uv; no administrator rights, PATH unchanged
function Install-Python313 {
    $uvCommand = Get-Command uv -ErrorAction SilentlyContinue
    if ($uvCommand) {
        $uv = $uvCommand.Source
    } else {
        Write-Host "[*] Downloading uv (Python installer) to .tools\..." -ForegroundColor Yellow
        $toolsDir = Join-Path $scriptPath ".tools"
        New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null
        $installer = Join-Path $toolsDir "uv-installer.ps1"
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest "https://github.com/astral-sh/uv/releases/latest/download/uv-installer.ps1" -OutFile $installer -UseBasicParsing
        $env:UV_INSTALL_DIR = $toolsDir
        $env:UV_NO_MODIFY_PATH = "1"
        & (Get-Process -Id $PID).Path -NoProfile -ExecutionPolicy Bypass -File $installer | Out-Host
        Remove-Item $installer
        $uv = Join-Path $toolsDir "uv.exe"
    }
    & $uv python install 3.13 | Out-Host
    return Invoke-Quiet $uv @("python", "find", "--no-project", "3.13")
}

function Get-Python313 {
    $path = Find-Python313
    if ($path) { return $path }
    Write-Host "[*] No usable Python 3.13 found. Installing it for your user account..." -ForegroundColor Yellow
    try { $path = Install-Python313 } catch { Write-Host "[!] $_" -ForegroundColor Red }
    if (-not $path) {
        Write-Host "[!] Error: Python 3.13 could not be installed automatically. Install it from https://www.python.org/downloads/ and run this script again." -ForegroundColor Red
        exit 1
    }
    Write-Host "[+] Python 3.13 is ready: $path" -ForegroundColor Green
    return $path
}

Write-Host "[*] Setting up Python dependencies with Poetry..." -ForegroundColor Yellow
$python313 = $null
if (Get-Command poetry -ErrorAction SilentlyContinue) {
    Write-Host "[+] Using system Poetry..." -ForegroundColor Green
    $RUN_CMD = "poetry run"
    $poetry = "poetry"
} else {
    $RUN_CMD = ".\venv\Scripts\poetry.exe run"
    $poetry = ".\venv\Scripts\poetry.exe"
    if (-not (Test-Path $poetry)) {
        Write-Host "[*] Poetry not found. Installing it into the project's virtual environment (venv)..." -ForegroundColor Yellow
        $python313 = Get-Python313
        & $python313 -m venv venv
        .\venv\Scripts\python.exe -m pip install --upgrade pip "poetry>=2.0.0"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[!] Error: Poetry could not be installed (exit code $LASTEXITCODE)." -ForegroundColor Red
            exit 1
        }
    }
}

# Poetry needs Python 3.13 for the project; point it there when its own choice does not fit
$poetryPython = Invoke-Quiet $poetry @("run", "python", "-c", "import sys; print(sys.version_info[:2] == (3, 13))")
if ("$poetryPython".Trim() -ne "True") {
    if (-not $python313) { $python313 = Get-Python313 }
    & $poetry env use $python313
}
& $poetry install
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Error: 'poetry install' failed with exit code $LASTEXITCODE." -ForegroundColor Red
    exit 1
}

# 3. Ports (asked once for a new .env; run.ps1 checks them before every start)
if ($envCreated) {
    Write-Host "[*] Configure ports (press Enter for the default). Use different ports per checkout." -ForegroundColor Yellow
    $backendPort = Read-Host "Backend port [8000]"
    $frontendPort = Read-Host "Frontend port [5173]"
    if ($backendPort -match "^\d+$") { Set-EnvKey "BACKEND_PORT" $backendPort }
    if ($frontendPort -match "^\d+$") { Set-EnvKey "FRONTEND_PORT" $frontendPort }
}

# 4. Security Keys
if (-not (Test-Path "data")) {
    Write-Host "[*] Creating data directory..." -ForegroundColor Yellow
    New-Item -ItemType Directory -Path "data" | Out-Null
}

$envFile = Get-Content ".env" -Raw

# ENCRYPTION_KEY
if ($envFile -notmatch "(?m)^ENCRYPTION_KEY=[a-zA-Z0-9+/=_-]{20,}") {
    Write-Host "[*] Generating ENCRYPTION_KEY..." -ForegroundColor Yellow
    $key = Invoke-Expression "$RUN_CMD python -c `"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())`""
    Set-EnvKey "ENCRYPTION_KEY" $key
    Write-Host "[+] ENCRYPTION_KEY written to .env" -ForegroundColor Green
}

# SECRET_KEY
$envFile = Get-Content ".env" -Raw
if ($envFile -notmatch "(?m)^SECRET_KEY=[a-fA-F0-9]{64}") {
    Write-Host "[*] Generating SECRET_KEY..." -ForegroundColor Yellow
    $skey = Invoke-Expression "$RUN_CMD python -c `"import secrets; print(secrets.token_hex(32))`""
    Set-EnvKey "SECRET_KEY" $skey
    Write-Host "[+] SECRET_KEY written to .env" -ForegroundColor Green
}


# 5. Database Setup (Migrations)
Write-Host "[*] Running database migrations..." -ForegroundColor Yellow
Invoke-Expression "$RUN_CMD alembic upgrade head"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Error: Database migrations ('alembic upgrade head') failed with exit code $LASTEXITCODE." -ForegroundColor Red
    exit 1
}

# 6. Frontend Setup
Write-Host "[*] Installing frontend dependencies..." -ForegroundColor Yellow
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "[!] Error: 'npm' is not installed or not in PATH. Please install Node.js and npm first." -ForegroundColor Red
    exit 1
}
if (Get-Command node -ErrorAction SilentlyContinue) {
    $nodeVersion = node --version
    Write-Host "[+] Found Node.js version: $nodeVersion" -ForegroundColor Green
}
Set-Location frontend
npm install --include=dev
if ($LASTEXITCODE -ne 0) {
    Set-Location ..
    Write-Host "[!] Error: 'npm install --include=dev' failed with exit code $LASTEXITCODE." -ForegroundColor Red
    exit 1
}
if (-not ((Test-Path "node_modules/.bin/vite.cmd") -or (Test-Path "node_modules/.bin/vite"))) {
    Set-Location ..
    Write-Host "[!] Error: Vite executable not found in frontend/node_modules/.bin after npm install." -ForegroundColor Red
    exit 1
}
Set-Location ..

# 7. Git Hooks Setup
if (Test-Path ".git") {
    Write-Host "[*] Configuring Git pre-commit hooks..." -ForegroundColor Yellow
    git config core.hooksPath .githooks
    Write-Host "[+] Git hooks linked to .githooks" -ForegroundColor Green
}

Write-Host "`n--- Setup Complete! ---" -ForegroundColor Green
Write-Host "Start the application with: .\run.ps1"
Write-Host "(Backend only: $RUN_CMD taleweaver | Frontend only: cd frontend; npm run dev)`n"

# 8. Start (Optional / Interactive) - run.ps1 owns the start logic incl. port checks
if (-not $SkipStart) {
    $start = Read-Host "Would you like to start the application now? (y/n)"
    if ($start -eq "y" -or $start -eq "Y") {
        & (Join-Path $scriptPath "run.ps1") -NoPull
    }
}
