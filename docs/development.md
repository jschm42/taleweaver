# Development Setup

How to run TaleWeaver from source with hot reload. If you only want to play, the setup script in the [README](../README.md#-try-it-in-5-minutes) does all of this for you. The contribution process is described in [CONTRIBUTING.md](../CONTRIBUTING.md).

**Requirements:** Python 3.13, [Poetry](https://python-poetry.org/) 2.x, Node.js 20.19+ or 22.13+

```bash
# 1. Install backend dependencies
git clone https://github.com/jschm42/taleweaver.git
cd taleweaver
poetry install
git config core.hooksPath .githooks

# 2. Environment setup & encryption keys
cp .env.example .env
poetry run python scripts/generate_fernet_key.py

# 3. Database migrations
poetry run alembic upgrade head

# 4. Frontend build
cd frontend && npm ci && npm run build && cd ..

# 5. Start backend
poetry run taleweaver
```

For hot-reloading during development:
- Backend: `poetry run taleweaver-dev`
- Frontend: `cd frontend && npm run dev`

## Slow displays

On a slow display (for example a dev instance used over Remote Desktop), set `REDUCED_EFFECTS=true` in `.env` and restart the Vite dev server: the login and register pages then show a still background and no background music plays. Each player can also switch music off in their profile (**Account** → *Music*).
