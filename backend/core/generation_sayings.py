import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_DATA_PATH = Path(__file__).resolve().parent / "generation_sayings.json"


def _load_sayings() -> list[str]:
    if _DATA_PATH.is_file():
        try:
            with open(_DATA_PATH, encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return [str(s) for s in data]
        except (OSError, ValueError):
            logger.warning("Could not load generation sayings from %s", _DATA_PATH, exc_info=True)
    return []


class GenerationSayings:
    SAYINGS: list[str] = _load_sayings()
