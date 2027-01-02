---
description: Mandatory rule for marking AI-generated image assets (frontend, library adventures, and backend media paths) with IPTC XMP provenance metadata.
trigger: model_decision
---

# AI Image Provenance Metadata

Every AI-generated raster image (`.jpg`, `.jpeg`, `.png`, `.webp`) added to TaleWeaver—or saved by TaleWeaver—must carry the machine-readable IPTC XMP mark:

* `Iptc4xmpExt:DigitalSourceType="http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"`
* `xmp:CreatorTool="TaleWeaver"`

## Where This Applies

1. **Static repository assets**
   * `frontend/public/assets/**` and `frontend/src/assets/**` (backgrounds, menu cards, animated `.webp`, etc.).
   * Images of library adventures live in the sibling `taleweaver-adventures` repository and need the mark there.
2. **Backend image generation and thumbnails**
   * Any code path that saves a generated image or creates a thumbnail from one (`backend/engine/media/`, `backend/engine/sessions/`).
   * Always use `backend.engine.media.ai_provenance`:
     * `ai_mark_save_kwargs(pil_format)` when saving a newly generated image.
     * `thumbnail_save_kwargs(source)` when saving a thumbnail (preserves the mark only if the source carries it).
     * `is_marked_as_ai(img)` to check whether an image is already marked.

## Rules When Adding New Assets

* **Use lossless metadata insertion** for pre-existing AI-generated files so pixels, ICC profiles, Exif data, and animation frames/durations (animated WEBP) are preserved unchanged. Do not re-encode just to add the tag. (In the sibling `taleweaver-adventures` repository, `scripts/mark_ai_images.py` implements this lossless insertion and `--check` mode.)
* **Never mark human-authored or user-uploaded images** with `trainedAlgorithmicMedia`.
* **Leave vector assets (`.svg`, webfonts) untouched.**
* **Never strip existing XMP or C2PA provenance data** from an image. If a static file already carries foreign XMP or C2PA credentials, leave it intact and report it instead of overwriting.

## Verification

* For newly added static images (including images inside `.adz` archives and animated WEBPs), verify with Pillow that:
  * pixels, mode, size, ICC profile, Exif, and (if animated) `n_frames`, `loop`, and per-frame `duration` are unchanged, and
  * `is_marked_as_ai(Image.open(...))` returns `True`.
* For backend media changes, run:
  ```bash
  poetry run pytest tests/test_ai_provenance.py
  ```
