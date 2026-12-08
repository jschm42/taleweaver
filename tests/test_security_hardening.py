import os

import pytest

from backend.api.routes.adventures.agent_logic import _resolve_session_issue_log_path
from backend.api.routes.adventures.assets import _build_uploaded_visual_path
from backend.api.routes.adventures.editor import _clone_entity_image
from backend.api.routes.config_api import _build_catalog_upload_path, _route_error_response
from backend.core.config import settings
from backend.engine.audio.tts_engine import _build_audio_output_path, _strip_vocal_tags
from backend.engine.media.media_engine import _build_output_filepath
from backend.engine.sessions.adventure_logic import AdventureLogic
from backend.engine.sessions.session_importer import _ensure_within_base_dir


def test_strip_vocal_tags_removes_bracketed_segments():
    text = "[whispers] Hello there (softly) traveler."

    result = _strip_vocal_tags(text)

    assert result == "Hello there  traveler."


def test_build_audio_output_path_stays_inside_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    result = _build_audio_output_path("adv-1", "session-1", "mp3")

    assert result.startswith(str(tmp_path))
    assert result.endswith(".mp3")


def test_build_output_filepath_rejects_external_absolute_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    with pytest.raises(ValueError):
        _build_output_filepath(str(tmp_path.parent), "../evil.png", "png")


def test_build_catalog_upload_path_rejects_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    with pytest.raises(ValueError):
        _build_catalog_upload_path("../catalog", "tile", "image.png")


def test_build_uploaded_visual_path_sanitizes_target_and_extension(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    result = _build_uploaded_visual_path("template_1", "protagonist", "exe")

    assert result.startswith(str(tmp_path))
    assert "/protagonist/" in result.replace("\\", "/")
    assert result.endswith(".png")
    assert os.path.basename(result).startswith("protagonist_")


def test_route_error_response_hides_exception_details():
    response = _route_error_response(
        "Catalog upload", "Upload failed.", RuntimeError("secret token leaked")
    )

    assert response == {"status": "error", "message": "Upload failed."}


def test_resolve_session_issue_log_path_rejects_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    with pytest.raises(ValueError):
        _resolve_session_issue_log_path("../outside")


def test_ensure_within_base_dir_rejects_escape(tmp_path):
    base_dir = tmp_path / "adventures" / "sessions" / "session-1"
    base_dir.mkdir(parents=True, exist_ok=True)

    escaped = base_dir / ".." / ".." / "users" / "owned.txt"
    with pytest.raises(ValueError):
        _ensure_within_base_dir(str(escaped), str(base_dir))


@pytest.mark.asyncio
async def test_clone_entity_image_stays_inside_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    entity_dir = tmp_path / "adventures" / "library" / "tpl_1" / "visuals" / "object"
    entity_dir.mkdir(parents=True, exist_ok=True)
    source_file = entity_dir / "item_1.png"
    source_file.write_bytes(b"test image bytes")

    source_url = "/data/adventures/library/tpl_1/visuals/object/item_1.png"
    cloned_url = await _clone_entity_image(
        source_image_url=source_url,
        template_id="tpl_1",
        new_entity_id="../../malicious/path",
    )

    assert cloned_url is not None
    assert cloned_url.startswith("/data/adventures/library/tpl_1/visuals/object/")
    assert cloned_url.endswith(".png")
    assert "/malicious/" not in cloned_url
    assert ".." not in cloned_url

    # Check file exists on disk
    rel_path = cloned_url.removeprefix("/data/")
    cloned_file = tmp_path / rel_path
    assert cloned_file.is_file()
    assert cloned_file.read_bytes() == b"test image bytes"


def test_heal_template_avatar_profile_image_stays_inside_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATA_DIR", str(tmp_path))

    library_dir = tmp_path / "adventures" / "library" / "tpl_1"
    library_dir.mkdir(parents=True, exist_ok=True)
    protagonist_file = library_dir / "PROTAGONIST.png"
    protagonist_file.write_bytes(b"avatar bytes")

    # If pointing to missing session path, heal it to library PROTAGONIST image
    result = AdventureLogic.heal_template_avatar_profile_image(
        template_id="tpl_1",
        profile_image="/data/adventures/sessions/sess_999/avatar.png",
    )
    assert result == "/data/adventures/library/tpl_1/PROTAGONIST.png"

    # Traversal in template_id is safely rejected and unhealed
    traversal_result = AdventureLogic.heal_template_avatar_profile_image(
        template_id="../../etc",
        profile_image="/data/adventures/sessions/sess_999/avatar.png",
    )
    assert traversal_result == "/data/adventures/sessions/sess_999/avatar.png"


def test_diagnose_provider_error_does_not_expose_raw_exception_text():
    from backend.core.error_diagnostics import diagnose_provider_error

    # Test unknown exception containing sensitive internal database path or stack trace
    sensitive_exc = RuntimeError(
        "Secret DB connection failed at /var/run/secrets/key.pem with token abc123xyz"
    )
    diag = diagnose_provider_error(sensitive_exc, provider="custom_provider")

    assert "/var/run/secrets" not in diag
    assert "key.pem" not in diag
    assert "abc123xyz" not in diag
    assert "Connection test failed for Custom_provider." in diag

    # Test exception with custom .message attribute
    class CustomError(Exception):
        def __init__(self, msg):
            self.message = msg
            super().__init__(msg)

    custom_exc = CustomError("Internal SQL syntax error at table users_internal_secrets")
    diag_custom = diagnose_provider_error(custom_exc, provider="test_prov")
    assert "users_internal_secrets" not in diag_custom
    assert "Connection test failed for Test_prov." in diag_custom


def test_friendly_llm_error_message_does_not_expose_raw_exception_text():
    from backend.api.routes.adventures.gameplay_logic import _friendly_llm_error_message

    sensitive_exc = Exception(
        "Connection refused to internal proxy https://internal-vault.svc.cluster.local:8200/v1/token"
    )
    msg = _friendly_llm_error_message(sensitive_exc)
    assert msg is not None
    assert "internal-vault.svc" not in msg
    assert "Connection failed" in msg


def test_is_svg_image_file_rejects_paths_outside_data_dir(tmp_path, monkeypatch):
    from backend.engine.media.media_engine import _is_svg_image_file

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "DATA_DIR", str(data_dir))

    outside_svg = tmp_path / "outside.png"
    outside_svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>", encoding="utf-8")

    # Arrange / Act / Assert
    assert _is_svg_image_file(str(outside_svg), ".png") is False
