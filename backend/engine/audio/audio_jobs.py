"""Registry of background audio renders that a UI polls by id.

A render can take minutes (model loading on the first ComfyUI run, Suno queues), far longer than
an HTTP request may stay open, so routes start a job and the UI polls its status. The render
runs as an asyncio task in the process that started it, but every job record is also written to
``data/scratch/audio_jobs/<registry>/<id>.json``: the Docker image runs several Gunicorn workers,
and a poll that reaches another worker (or a reloaded dev server) must still find the job. Only
the newest finished jobs are remembered. ``meta`` carries what a route needs to check ownership
and is never shown to clients.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any, Optional

import httpx

from backend.utils.path_security import assert_within_data_dir, safe_data_path

logger = logging.getLogger(__name__)

JobWork = Callable[[], Awaitable[dict[str, Any]]]
JOB_ID_PATTERN = re.compile(r"^[a-f0-9]{16}$")
# A record still "running" after this long lost its process (restart, crashed worker).
ORPHANED_AFTER_SECONDS = 2 * 60 * 60
ORPHANED_ERROR = "The server restarted while the track was rendering. Start it again."


class AudioJobs:
    """Starts renders as asyncio tasks and keeps their status where every worker can read it."""

    def __init__(self, max_remembered: int = 20, registry: str = "default"):
        self._max = max_remembered
        self._registry = registry
        self.tasks: dict[str, asyncio.Task] = {}

    def _folder(self) -> str:
        return safe_data_path("scratch", "audio_jobs", self._registry)

    def _path(self, job_id: str) -> Optional[str]:
        if not JOB_ID_PATTERN.match(job_id or ""):
            return None
        return assert_within_data_dir(os.path.join(self._folder(), f"{job_id}.json"))

    def _write(self, job: dict[str, Any]) -> None:
        path = self._path(job["id"])
        if path is None:
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp = f"{path}.{secrets.token_hex(4)}.tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(job, handle)
        os.replace(temp, path)

    def _stored_path(self, job_id: str) -> Optional[str]:
        """Path of a stored record, taken from the folder listing, never built from ``job_id``."""
        folder = self._folder()
        if not JOB_ID_PATTERN.match(job_id or "") or not os.path.isdir(folder):
            return None
        wanted = f"{job_id}.json"
        name = next((entry for entry in os.listdir(folder) if entry == wanted), None)
        return assert_within_data_dir(os.path.join(folder, name)) if name else None

    def _read(self, job_id: str) -> Optional[dict[str, Any]]:
        path = self._stored_path(job_id)
        if path is None:
            return None
        try:
            with open(path, encoding="utf-8") as handle:
                job = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.warning("Unreadable audio job record %s: %s", job_id, exc)
            return None
        return job if isinstance(job, dict) else None

    def _all(self) -> list[dict[str, Any]]:
        folder = self._folder()
        if not os.path.isdir(folder):
            return []
        jobs = [self._read(name[:-5]) for name in os.listdir(folder) if name.endswith(".json")]
        return sorted((j for j in jobs if j), key=lambda j: j.get("started_at") or 0)

    def _finish(self, job: dict[str, Any], **values: Any) -> None:
        job.update(values, finished_at=time.time())
        self._write(job)

    async def _run(self, job: dict[str, Any], work: JobWork) -> None:
        try:
            self._finish(job, status="done", **(await work()))
        except (ValueError, TimeoutError, OSError) as exc:
            self._finish(job, status="failed", error=str(exc))
        except httpx.HTTPError as exc:
            self._finish(job, status="failed", error=f"Audio provider is not reachable: {exc}")
        except Exception as exc:  # keep any provider error visible in the UI
            logger.exception("Audio job %s failed.", job["id"])
            self._finish(job, status="failed", error=f"Audio generation failed: {exc}")
        finally:
            self.tasks.pop(job["id"], None)

    def _forget_old(self) -> None:
        finished = [job for job in self._all() if job.get("status") != "running"]
        for job in finished[: max(0, len(finished) - self._max + 1)]:
            path = self._stored_path(str(job.get("id")))
            if path:
                os.remove(path)

    def start(self, work: JobWork, meta: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        self._forget_old()
        job = {
            "id": secrets.token_hex(8),
            "status": "running",
            "started_at": time.time(),
            "meta": dict(meta or {}),
        }
        self._write(job)
        self.tasks[job["id"]] = asyncio.create_task(self._run(job, work))
        return self._public(job)

    def matching(self, **filters: Any) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """``(meta, status)`` of every remembered job whose meta matches ``filters``."""
        found = []
        for job in self._all():
            meta = job.get("meta") or {}
            if all(meta.get(key) == value for key, value in filters.items()):
                found.append((meta, self._public(job)))
        return found

    def meta(self, job_id: str) -> Optional[dict[str, Any]]:
        job = self._read(job_id)
        return (job.get("meta") or {}) if job else None

    def status(self, job_id: str) -> Optional[dict[str, Any]]:
        """``running`` / ``done`` (result fields) / ``failed`` (error), plus elapsed seconds."""
        job = self._read(job_id)
        return self._public(job) if job else None

    def _public(self, job: dict[str, Any]) -> dict[str, Any]:
        started = float(job.get("started_at") or time.time())
        orphaned = (
            job.get("status") == "running"
            and job.get("id") not in self.tasks
            and time.time() - started > ORPHANED_AFTER_SECONDS
        )
        if orphaned:
            job = {**job, "status": "failed", "error": ORPHANED_ERROR}
        end = job.get("finished_at") or time.time()
        hidden = {"started_at", "finished_at", "meta"}
        public = {k: v for k, v in job.items() if k not in hidden}
        public["elapsed"] = round(end - started)
        return public
