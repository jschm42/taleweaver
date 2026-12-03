#!/bin/bash

# TaleWeaver Docker Setup Script
# This script builds and starts the TaleWeaver container with Nginx Reverse Proxy.

# Navigate to project root
cd "$(dirname "$0")/.."

echo "--- TaleWeaver Docker Setup ---"

# Check for .env file
if [ ! -f .env ]; then
    echo "[!] .env file not found. Creating from .env.example..."
    cp .env.example .env
    echo "[i] Please edit the .env file and set your ENCRYPTION_KEY and API keys."
fi

# Reads KEY from .env (last occurrence, quotes and trailing comments stripped)
env_value() {
    local value=""
    if [ -f .env ]; then
        value=$(grep -E "^[[:space:]]*$1[[:space:]]*=" .env | tail -n 1 | cut -d '=' -f 2- | cut -d '#' -f 1 | tr -d "\"' \r\t")
    fi
    echo "${value:-$2}"
}

# Read Docker port and data directory from .env (falls back to legacy FRONTEND_PORT)
LEGACY_FRONTEND_PORT=$(env_value FRONTEND_PORT 5173)
DOCKER_HTTPS_PORT=$(env_value DOCKER_HTTPS_PORT "$LEGACY_FRONTEND_PORT")
DOCKER_DATA_DIR=$(env_value DOCKER_DATA_DIR ./data-docker)

# Create data directory if it doesn't exist
mkdir -p "$DOCKER_DATA_DIR"

# Ensure nginx directories exist
mkdir -p nginx/ssl

# Fix common Docker mount issue on Linux (where Docker creates a dir if file is missing)
if [ -d "nginx/nginx.conf" ]; then
    echo "[!] nginx/nginx.conf is a directory. Removing it to allow file mount..."
    rm -rf nginx/nginx.conf
fi

# Restore nginx.conf if missing. It is versioned in the repository; a second copy here would
# drift from it (HTTP/2, Host header, proxy timeouts, security headers).
if [ ! -f "nginx/nginx.conf" ]; then
    echo "[*] nginx/nginx.conf missing, restoring it from Git..."
    if ! git checkout -- nginx/nginx.conf; then
        echo "[!] Could not restore nginx/nginx.conf. Copy it from the TaleWeaver repository and run this script again."
        exit 1
    fi
fi

# Generate SSL certificate if it doesn't exist
if [ ! -f nginx/ssl/nginx.crt ]; then
    echo "[*] Generating self-signed SSL certificate..."
    docker run --rm -v "$(pwd)/nginx/ssl:/export" alpine sh -c "apk add --no-cache openssl && openssl req -x509 -nodes -days 365 -newkey rsa:2048 -keyout /export/nginx.key -out /export/nginx.crt -subj '/CN=localhost'"
fi

# Build and start
echo "[*] Building and starting container..."
docker compose up -d --build

if [ $? -ne 0 ]; then
    echo "[!] Docker build failed. Please check the error messages above."
    exit 1
fi

echo "--------------------------------"
echo "[+] TaleWeaver is now running with HTTPS!"
echo "[+] Access the UI at: https://localhost:$DOCKER_HTTPS_PORT"
echo "[+] Example adventures are available in the adventure library (portal)"
echo "[+] (Set TALEWEAVER_PREFETCH_ADVENTURES=1 to pre-download them on first boot)"
echo "[+] Logs: docker compose logs -f"
echo "--------------------------------"
