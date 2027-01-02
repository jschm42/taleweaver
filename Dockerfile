# Stage 1: Build frontend
FROM node:20-slim AS frontend-builder
WORKDIR /app/frontend

# Copy package files and install dependencies
COPY frontend/package*.json ./
RUN npm install

# Copy frontend source and build
COPY frontend/ ./
RUN npm run build

# Stage 2: Python packages (compiler and Poetry stay out of the final image)
FROM python:3.13-slim AS backend-builder
WORKDIR /app

RUN apt-get update && apt-get install -y build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "poetry>=2.0.0"

# Poetry installs into the active virtual environment
ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    POETRY_NO_INTERACTION=1
RUN python -m venv /opt/venv
COPY pyproject.toml poetry.lock README.md ./
RUN poetry install --no-root --without dev --no-cache

# Stage 3: Final image
FROM python:3.13-slim
WORKDIR /app

COPY --from=backend-builder /opt/venv /opt/venv
# PYTHONPATH makes the backend importable for scripts run with docker exec
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app

COPY pyproject.toml poetry.lock README.md ./

# Copy backend code
COPY backend/ ./backend/
COPY alembic/ ./alembic/
COPY alembic.ini .
COPY version.json .
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

# Copy adventures (for automatic import)
COPY adventures/ ./adventures/

# License texts that must accompany the image
COPY LICENSE LICENSE-CC-BY-NC-4.0 ASSETS.md ./
COPY licenses/ ./licenses/
COPY scripts/third_party_notices.py ./scripts/

# Copy documentation for MCP resources (taleweaver://docs/*)
COPY docs/ ./docs/

# Copy built frontend from stage 1
COPY --from=frontend-builder /app/frontend/dist ./frontend_dist

# Add the Python packages to the license file of the web app (About dialog)
RUN python scripts/third_party_notices.py --append frontend_dist/third-party-licenses.txt

# Expose backend port
EXPOSE 8000

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV DATA_DIR=data

# Run migrations then start the application
ENTRYPOINT ["./entrypoint.sh"]
