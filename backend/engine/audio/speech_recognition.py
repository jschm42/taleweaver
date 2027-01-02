"""Local speech recognition with whisper.cpp (pywhispercpp).

The models are fetched once from Hugging Face into ``DATA_DIR/whisper_models``. We download them
ourselves because pywhispercpp would store an HTTP error page or a half-finished file as a model.
"""

import ctypes
import logging
import os
import platform
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from backend.core.config import settings
from backend.utils.path_security import ensure_within_data_dir

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000
# whisper.cpp rejects very short input; a brief push-to-talk press is padded with silence.
_MIN_SAMPLES = SAMPLE_RATE + SAMPLE_RATE // 10

_MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/{file}"
_VAD_FILE = "ggml-silero-v5.1.2.bin"
_VAD_URL = f"https://huggingface.co/ggml-org/whisper-vad/resolve/main/{_VAD_FILE}"
# Admin setting -> whisper.cpp model file
_MODEL_FILES = {
    "tiny": "ggml-tiny.bin",
    "base": "ggml-base.bin",
    "small": "ggml-small.bin",
    "medium": "ggml-medium.bin",
    "large": "ggml-large-v3.bin",
}
_PF_AVX2_INSTRUCTIONS_AVAILABLE = 40


def cpu_is_supported() -> bool:
    """False on x86 CPUs without AVX2: the prebuilt whisper.cpp would crash the whole server."""
    if platform.machine().lower() not in ("x86_64", "amd64"):
        return True
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        return bool(kernel32.IsProcessorFeaturePresent(_PF_AVX2_INSTRUCTIONS_AVAILABLE))
    try:
        cpu_info = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    except OSError:
        return True
    return "avx2" in cpu_info.split()


def _download(url: str, target: Path) -> None:
    """Stream ``url`` into ``target``; the file only appears under its name when complete."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=target.parent, suffix=".part")
    try:
        with (
            os.fdopen(handle, "wb") as file,
            httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as response,
        ):
            response.raise_for_status()
            for chunk in response.iter_bytes():
                file.write(chunk)
        os.replace(temp_name, target)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def _ensure_model_file(file_name: str, url: str) -> str:
    target = Path(
        ensure_within_data_dir(os.path.join(settings.DATA_DIR, "whisper_models", file_name))
    )
    if not target.is_file():
        logger.info("Downloading speech recognition model %s", file_name)
        _download(url, target)
    return str(target)


class SpeechRecognizer:
    """One loaded Whisper model. A whisper.cpp context handles one recording at a time."""

    def __init__(self, model: Any, vad_model_path: str):
        self._model = model
        self._vad_model_path = vad_model_path
        self._lock = threading.Lock()

    def transcribe(self, audio: np.ndarray) -> str:
        """Return the spoken text of a 16 kHz mono recording ("" when nobody speaks)."""
        if len(audio) < _MIN_SAMPLES:
            audio = np.pad(audio, (0, _MIN_SAMPLES - len(audio)))
        # The voice detection strips silence (the mic is still warming up at the start of a
        # push-to-talk recording). Without it, language detection runs on near-silence and
        # silent recordings come back as "[BLANK_AUDIO]". An empty language means auto-detect.
        with self._lock:
            segments = self._model.transcribe(
                audio, language="", vad=True, vad_model_path=self._vad_model_path
            )
        return " ".join(segment.text.strip() for segment in segments).strip()


def load_speech_recognizer(model_name: str) -> SpeechRecognizer:
    """Load a Whisper model by its admin setting name; downloads it on first use."""
    if not cpu_is_supported():
        raise RuntimeError("Local speech recognition needs a CPU with AVX2 support.")
    file_name = _MODEL_FILES.get(model_name)
    if file_name is None:
        raise ValueError(f"Unknown Whisper model: {model_name}")

    from pywhispercpp.model import Model

    model_path = _ensure_model_file(file_name, _MODEL_URL.format(file=file_name))
    vad_path = _ensure_model_file(_VAD_FILE, _VAD_URL)
    model = Model(model_path, print_progress=False, print_realtime=False)
    return SpeechRecognizer(model, vad_path)
