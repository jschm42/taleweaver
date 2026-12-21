import io

import pytest
from PIL import Image

from backend.engine.media.ai_provenance import (
    AI_SOURCE_TYPE,
    is_marked_as_ai,
    thumbnail_save_kwargs,
)
from backend.engine.media.asset_naming import encode_image
from backend.engine.sessions.session_assets import _render_thumbnail


def _png_bytes(mode: str = "RGB") -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, (16, 16)).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("fmt", ["webp", "jpeg", "png"])
@pytest.mark.parametrize("mode", ["RGB", "RGBA", "P"])
def test_generated_images_carry_the_ai_mark(fmt, mode):
    # Act
    encoded = encode_image(_png_bytes(mode), fmt)

    # Assert
    with Image.open(io.BytesIO(encoded)) as img:
        assert is_marked_as_ai(img)
        assert img.size == (16, 16)
    assert AI_SOURCE_TYPE.encode() in encoded


@pytest.mark.parametrize(("fmt", "ext"), [("webp", "webp"), ("jpeg", "jpg"), ("png", "png")])
def test_thumbnails_keep_the_mark(tmp_path, fmt, ext):
    # Arrange
    source = tmp_path / f"cover.{ext}"
    source.write_bytes(encode_image(_png_bytes(), fmt))
    thumb = tmp_path / f"cover_thumb.{ext}"

    # Act
    _render_thumbnail(str(source), str(thumb))

    # Assert
    with Image.open(thumb) as img:
        assert is_marked_as_ai(img)


def test_images_without_the_mark_do_not_get_one_on_the_thumbnail():
    # Act / Assert
    with Image.open(io.BytesIO(_png_bytes())) as img:
        assert not is_marked_as_ai(img)
        assert thumbnail_save_kwargs(img) == {}
