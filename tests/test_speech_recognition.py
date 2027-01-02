"""Local speech recognition: model download, input padding and the CPU check."""

from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from backend.engine.audio import speech_recognition as stt


class FakeModel:
    def __init__(self, *texts: str):
        self._texts = texts
        self.calls: list[tuple[np.ndarray, dict]] = []

    def transcribe(self, audio, **params):
        self.calls.append((audio, params))
        return [SimpleNamespace(text=text) for text in self._texts]


def test_transcribe_joins_segments_and_detects_voice_and_language():
    model = FakeModel(" Open the chest. ", "Take the key.")

    text = stt.SpeechRecognizer(model, "vad.bin").transcribe(np.zeros(32000, dtype=np.float32))

    assert text == "Open the chest. Take the key."
    audio, params = model.calls[0]
    assert len(audio) == 32000
    assert params == {"language": "", "vad": True, "vad_model_path": "vad.bin"}


def test_short_recording_is_padded():
    model = FakeModel()

    assert stt.SpeechRecognizer(model, "vad.bin").transcribe(np.ones(800, dtype=np.float32)) == ""

    audio = model.calls[0][0]
    assert len(audio) > stt.SAMPLE_RATE
    assert audio[:800].all() and not audio[800:].any()


def _stub_stream(monkeypatch, status: int) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(status, content=b"model"))
    client = httpx.Client(transport=transport)
    monkeypatch.setattr(stt.httpx, "stream", client.stream)


def test_download_stores_the_complete_file(monkeypatch, tmp_path):
    _stub_stream(monkeypatch, 200)
    target = tmp_path / "models" / "ggml-tiny.bin"

    stt._download("https://example.com/model", target)

    assert target.read_bytes() == b"model"
    assert list(target.parent.iterdir()) == [target]


def test_failed_download_leaves_no_file(monkeypatch, tmp_path):
    _stub_stream(monkeypatch, 404)
    target = tmp_path / "ggml-tiny.bin"

    with pytest.raises(httpx.HTTPStatusError):
        stt._download("https://example.com/model", target)

    assert not list(tmp_path.iterdir())


def test_unsupported_cpu_is_refused_before_loading(monkeypatch):
    monkeypatch.setattr(stt, "cpu_is_supported", lambda: False)

    with pytest.raises(RuntimeError, match="AVX2"):
        stt.load_speech_recognizer("tiny")


def test_unknown_model_name_is_refused(monkeypatch):
    monkeypatch.setattr(stt, "cpu_is_supported", lambda: True)

    with pytest.raises(ValueError, match="Unknown Whisper model"):
        stt.load_speech_recognizer("../evil")
