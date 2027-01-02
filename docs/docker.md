# Running TaleWeaver with Docker

Deploy frontend and backend in a unified container with persistent data storage:

```bash
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
bash scripts/docker-setup.sh      # Windows PowerShell: .\scripts\docker-setup.ps1 (or scripts\docker-setup.bat)
```

The script creates `.env` if it is missing and generates the required `ENCRYPTION_KEY` and `SECRET_KEY`; keys that are already set stay as they are. Then open `https://localhost:5173`, accept the warning about the self-signed certificate and create the administrator account.

Create that account right after the first start. Behind the nginx proxy the backend cannot tell your computer from others, so the script sets `ALLOW_REMOTE_SETUP=true` for a new installation: until an administrator exists, anyone who can reach the server could create one. Afterwards the setup page is closed. If it answers *Setup is only allowed from the local host*, set `ALLOW_REMOTE_SETUP=true` in `.env` and run the setup script again.

To pull updates and rebuild the container later:

```bash
bash scripts/docker-update.sh     # Windows PowerShell: .\scripts\docker-update.ps1
```

Persistent data (`taleweaver.db`, logs, custom assets, and downloaded adventures) is stored in `DOCKER_DATA_DIR` (default `./data-docker`).

Docker ports are configured separately from local dev ports in `.env` via `DOCKER_HTTPS_PORT` (default `5173`) and `DOCKER_HTTP_PORT` (default `80`), so you can run a Docker container and a local dev instance (`FRONTEND_PORT` / `BACKEND_PORT`) side by side without port conflicts.

The nginx proxy accepts uploads (for example `.adz` imports with music and images) up to 512 MB (`client_max_body_size` in `nginx/nginx.conf`). After changing that file, reload nginx with `docker exec taleweaver-nginx nginx -s reload`.

## Installing TaleWeaver as an app

TaleWeaver ships a web app manifest (`frontend/public/manifest.webmanifest`) and app icons, so Chrome and Edge can install it as an app with its own window. There is no service worker: the app always loads from your server and does not work offline.

The browser only offers the installation on a **secure origin**:

| How you open TaleWeaver | Installable |
| --- | --- |
| `http://localhost:<port>` or `https://localhost:<port>` with a trusted certificate | Yes |
| `https://<server>` with a certificate the device trusts | Yes |
| `https://<server>` after clicking through a certificate warning | No |
| `http://<server or LAN address>` | No |

The setup scripts create a self-signed certificate for the name `localhost` only. Other devices in your network cannot trust it, so they show a warning and do not offer the installation. To change that, use a certificate from a public authority for your own domain, or create one that names your server:

```bash
# Replace the name and the address with those of your server
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout nginx/ssl/nginx.key -out nginx/ssl/nginx.crt -subj "/CN=TaleWeaver" \
  -addext "subjectAltName=DNS:my-server,IP:192.168.1.20"
docker exec taleweaver-nginx nginx -s reload
```

Then import `nginx/ssl/nginx.crt` (never the `.key` file) as a trusted authority on every device: on Android under *Settings → Security → Install a certificate → CA certificate* (the wording differs by device), on a computer in the certificate settings of the browser or the operating system. Keep `nginx.key` private: whoever has it can impersonate sites to the devices that trust this certificate.
