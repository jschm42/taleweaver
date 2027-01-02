#!/usr/bin/env bash
# TaleWeaver Setup Script (Bash)
# This script sets up the Python environment, database, and frontend dependencies.

set -e

# Parse arguments
SKIP_START=false
for arg in "$@"; do
    if [ "$arg" == "--skip-start" ]; then
        SKIP_START=true
    fi
done

echo "--- TaleWeaver Setup ---"

# 1. Environment Variables (.env)
ENV_CREATED=false
if [ ! -f .env ]; then
    echo "[*] Creating .env from .env.example..."
    cp .env.example .env
    ENV_CREATED=true
fi

if ! grep -q "PROJECT_NAME=" .env; then
    sed -i '1i PROJECT_NAME="TaleWeaver"' .env
else
    if [[ "$OSTYPE" == "darwin"* ]]; then
        sed -i '' 's/PROJECT_NAME=.*/PROJECT_NAME="TaleWeaver"/' .env
    else
        sed -i 's/PROJECT_NAME=.*/PROJECT_NAME="TaleWeaver"/' .env
    fi
fi

# 2. Dependency Management (Python 3.13 + Poetry, both set up here when missing)
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" ]]; then
    VENV_BIN="./venv/Scripts"
else
    VENV_BIN="./venv/bin"
fi

# Prints the path of a usable Python 3.13. ensurepip is checked too: Debian and Ubuntu ship
# Python without it unless python3-venv is installed, and then no venv can be created.
find_python313() {
    local candidate
    for candidate in python3.13 python3 python "py -3.13"; do
        # shellcheck disable=SC2086 # "py -3.13" is a command with an argument
        $candidate -c 'import ensurepip, sys; assert sys.version_info[:2] == (3, 13); print(sys.executable)' 2> /dev/null && return 0
    done
    return 1
}

# Downloads Python 3.13 for the current user with uv; no administrator rights, PATH unchanged.
# Messages go to stderr because the caller reads the path from stdout.
install_python313() {
    local uv installer
    uv=$(command -v uv || true)
    if [ -z "$uv" ]; then
        echo "[*] Downloading uv (Python installer) to .tools/..." >&2
        installer=$(mktemp)
        curl -fsSL https://github.com/astral-sh/uv/releases/latest/download/uv-installer.sh -o "$installer" || return 1
        UV_INSTALL_DIR="$PWD/.tools" UV_NO_MODIFY_PATH=1 sh "$installer" >&2 || return 1
        rm -f "$installer"
        uv="$PWD/.tools/uv"
    fi
    "$uv" python install 3.13 >&2 && "$uv" python find --no-project 3.13
}

require_python313() {
    PYTHON313=$(find_python313) && return 0
    echo "[*] No usable Python 3.13 found. Installing it for your user account..."
    if ! PYTHON313=$(install_python313); then
        echo "[!] Error: Python 3.13 could not be installed automatically. Install it from https://www.python.org/downloads/ and run this script again."
        exit 1
    fi
    echo "[+] Python 3.13 is ready: $PYTHON313"
}

echo "[*] Setting up Python dependencies with Poetry..."
if command -v poetry &> /dev/null; then
    echo "[+] Using system Poetry..."
    POETRY="poetry"
else
    POETRY="$VENV_BIN/poetry"
    if [ ! -x "$POETRY" ] && [ ! -x "$POETRY.exe" ]; then
        echo "[*] Poetry not found. Installing it into the project's virtual environment (venv)..."
        require_python313
        "$PYTHON313" -m venv venv
        "$VENV_BIN/python" -m pip install --upgrade pip "poetry>=2.0.0"
    fi
fi

# Poetry needs Python 3.13 for the project; point it there when its own choice does not fit
if ! "$POETRY" run python -c 'import sys; assert sys.version_info[:2] == (3, 13)' &> /dev/null; then
    [ -n "${PYTHON313:-}" ] || require_python313
    "$POETRY" env use "$PYTHON313"
fi
"$POETRY" install
RUN_CMD="$POETRY run"
PYTHON_CMD="$POETRY run python"

# 3. Data Directory
mkdir -p data

# Helper: set or append a key=value pair in .env
# Usage: set_env_key KEY VALUE
set_env_key() {
    local key="$1"
    local value="$2"
    if grep -q "^${key}=" .env; then
        # Key line exists – replace it (macOS needs empty string after -i)
        if [[ "$OSTYPE" == "darwin"* ]]; then
            sed -i '' "s|^${key}=.*|${key}=${value}|" .env
        else
            sed -i "s|^${key}=.*|${key}=${value}|" .env
        fi
    else
        # Key line missing entirely – append it
        echo "${key}=${value}" >> .env
    fi
}

# 4. Ports (asked once for a new .env; run.sh checks them before every start)
if [ "$ENV_CREATED" = true ]; then
    echo "[*] Configure ports (press Enter for the default). Use different ports per checkout."
    read -rp "Backend port [8000]: " BACKEND_PORT_INPUT || true
    read -rp "Frontend port [5173]: " FRONTEND_PORT_INPUT || true
    if [[ "$BACKEND_PORT_INPUT" =~ ^[0-9]+$ ]]; then set_env_key "BACKEND_PORT" "$BACKEND_PORT_INPUT"; fi
    if [[ "$FRONTEND_PORT_INPUT" =~ ^[0-9]+$ ]]; then set_env_key "FRONTEND_PORT" "$FRONTEND_PORT_INPUT"; fi
fi

# 5. Security Keys
# ENCRYPTION_KEY
if ! grep -qE "^ENCRYPTION_KEY=[a-zA-Z0-9+/=_-]{20,}" .env; then
    echo "[*] Generating ENCRYPTION_KEY..."
    KEY=$($PYTHON_CMD -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
    set_env_key "ENCRYPTION_KEY" "$KEY"
    echo "[+] ENCRYPTION_KEY written to .env"
fi

# SECRET_KEY
if ! grep -qE "^SECRET_KEY=[a-fA-F0-9]{64}" .env; then
    echo "[*] Generating SECRET_KEY..."
    SKEY=$($PYTHON_CMD -c "import secrets; print(secrets.token_hex(32))")
    set_env_key "SECRET_KEY" "$SKEY"
    echo "[+] SECRET_KEY written to .env"
fi

# 6. Database Setup (Migrations)
echo "[*] Running database migrations..."
$PYTHON_CMD -m alembic upgrade head

# 7. Frontend Setup
echo "[*] Installing frontend dependencies..."
if ! command -v npm &> /dev/null; then
    echo "[!] Error: 'npm' is not installed or not in PATH. Please install Node.js and npm first."
    exit 1
fi
if command -v node &> /dev/null; then
    echo "[+] Found Node.js version: $(node --version)"
fi
cd frontend
npm install --include=dev
cd ..
if [ ! -f "frontend/node_modules/.bin/vite" ]; then
    echo "[!] Error: Vite executable not found in frontend/node_modules/.bin/vite after npm install."
    exit 1
fi

# 8. Git Hooks Setup
if [ -d ".git" ]; then
    echo "[*] Configuring Git pre-commit hooks..."
    git config core.hooksPath .githooks
    echo "[+] Git hooks linked to .githooks"
fi

echo -e "\n--- Setup Complete! ---"
echo "Start the application with: ./run.sh"
echo "(Backend only: $RUN_CMD taleweaver | Frontend only: cd frontend && npm run dev)"

# 9. Start (Optional) - run.sh owns the start logic incl. port checks
if [ "$SKIP_START" = false ]; then
    echo
    read -p "Would you like to start the application now? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        exec bash ./run.sh --no-pull
    fi
fi
