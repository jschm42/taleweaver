# Running TaleWeaver with Docker

Deploy frontend and backend in a unified container with persistent data storage:

```bash
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
bash scripts/docker-setup.sh      # Windows PowerShell: .\scripts\docker-setup.ps1 (or scripts\docker-setup.bat)
```

To pull updates and rebuild the container later:

```bash
bash scripts/docker-update.sh     # Windows PowerShell: .\scripts\docker-update.ps1
```

Persistent data (`taleweaver.db`, logs, custom assets, and downloaded adventures) is stored in `DOCKER_DATA_DIR` (default `./data-docker`).

Docker ports are configured separately from local dev ports in `.env` via `DOCKER_HTTPS_PORT` (default `5173`) and `DOCKER_HTTP_PORT` (default `80`), so you can run a Docker container and a local dev instance (`FRONTEND_PORT` / `BACKEND_PORT`) side by side without port conflicts.

The nginx proxy accepts uploads (for example `.adz` imports with music and images) up to 512 MB (`client_max_body_size` in `nginx/nginx.conf`). After changing that file, reload nginx with `docker exec taleweaver-nginx nginx -s reload`.
