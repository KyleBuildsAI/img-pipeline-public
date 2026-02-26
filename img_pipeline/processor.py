"""Image processing engine for img-pipeline.

Each operation is a pure function: ``(PIL.Image, params) -> PIL.Image``.
The :func:`process_image` function applies a sequence of operations to an
image file and writes the result(s) to the output directory.
"""

from __future__ import annotations

import logging
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .config import Operation, Profile

logger = logging.getLogger("img_pipeline.processor")

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp", ".webp"}

FORMAT_MAP = {
    "webp": "WEBP",
    "jpeg": "JPEG",
    "jpg": "JPEG",
    "png": "PNG",
    "tiff": "TIFF",
    "bmp": "BMP",
}


# ---------------------------------------------------------------------------
# Individual operation functions
# ---------------------------------------------------------------------------


def op_resize(img: Image.Image, params: dict[str, Any]) -> Image.Image:
    """Resize an image according to *max_width*, *max_height*, and *strategy*.

    Strategies:
      - ``fit``  -- scale down to fit within the box, preserving aspect ratio.
      - ``fill`` -- scale so the shortest side matches, then center-crop.
      - ``crop`` -- center-crop without scaling.
    """
    max_w = int(params.get("max_width", img.width))
    max_h = int(params.get("max_height", img.height))
    strategy = params.get("strategy", "fit")

    if strategy == "fit":
        img.thumbnail((max_w, max_h), Image.LANCZOS)
        return img

    if strategy == "fill":
        ratio_w = max_w / img.width
        ratio_h = max_h / img.height
        scale = max(ratio_w, ratio_h)
        new_size = (int(img.width * scale), int(img.height * scale))
        img = img.resize(new_size, Image.LANCZOS)
        # center crop
        left = (img.width - max_w) // 2
        top = (img.height - max_h) // 2
        return img.crop((left, top, left + max_w, top + max_h))

    if strategy == "crop":
        left = (img.width - max_w) // 2
        top = (img.height - max_h) // 2
        return img.crop((left, top, left + max_w, top + max_h))

    raise ValueError(f"Unknown resize strategy: {strategy}")


def op_thumbnail(
    img: Image.Image, params: dict[str, Any]
) -> list[tuple[Image.Image, str]]:
    """Generate one or more thumbnails.

    Returns a **list** of ``(image, suffix)`` tuples so the caller can write
    multiple output files.
    """
    sizes: list[list[int]] = params.get("sizes", [[150, 150]])
    results: list[tuple[Image.Image, str]] = []
    for w, h in sizes:
        thumb = img.copy()
        thumb.thumbnail((w, h), Image.LANCZOS)
        results.append((thumb, f"_{w}x{h}"))
    return results


def op_convert(img: Image.Image, params: dict[str, Any]) -> Image.Image:
    """Convert to a target format (handled at save time).

    This operation is a no-op on the image data itself; the target format and
    quality are stored as ``img.info`` metadata consumed by :func:`_save`.
    """
    fmt = params.get("format", "webp")
    quality = int(params.get("quality", 85))
    img.info["_pipeline_format"] = fmt
    img.info["_pipeline_quality"] = quality
    return img


def op_strip_exif(img: Image.Image, _params: dict[str, Any]) -> Image.Image:
    """Remove EXIF / metadata by re-encoding in memory."""
    if img.mode in ("RGBA", "LA", "PA"):
        cleaned = Image.new(img.mode, img.size)
    else:
        cleaned = Image.new("RGB", img.size)
    cleaned.paste(img)
    return cleaned


def op_watermark(img: Image.Image, params: dict[str, Any]) -> Image.Image:
    """Overlay a text or image watermark."""
    opacity = float(params.get("opacity", 0.3))

    if "image" in params:
        return _watermark_image(img, Path(params["image"]), params.get("position", "bottom-right"), opacity)
    text = params.get("text", "")
    if not text:
        return img
    return _watermark_text(img, text, params.get("position", "bottom-right"), opacity)


def _watermark_text(
    img: Image.Image, text: str, position: str, opacity: float
) -> Image.Image:
    """Burn a text watermark onto *img*."""
    if img.mode != "RGBA":
        img = img.convert("RGBA")

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Attempt to pick a reasonable font size relative to image width
    font_size = max(16, img.width // 30)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    margin = 20
    coords = _position_coords(img.size, (tw, th), position, margin)
    alpha = int(255 * opacity)
    draw.text(coords, text, fill=(255, 255, 255, alpha), font=font)

    composite = Image.alpha_composite(img, overlay)
    return composite


def _watermark_image(
    img: Image.Image, wm_path: Path, position: str, opacity: float
) -> Image.Image:
    """Overlay an image watermark from *wm_path*."""
    if img.mode != "RGBA":
        img = img.convert("RGBA")

    wm = Image.open(wm_path).convert("RGBA")
    # Scale watermark to at most 1/4 of image width
    max_wm_w = img.width // 4
    if wm.width > max_wm_w:
        ratio = max_wm_w / wm.width
        wm = wm.resize((int(wm.width * ratio), int(wm.height * ratio)), Image.LANCZOS)

    # Apply opacity
    if opacity < 1.0:
        alpha = wm.getchannel("A")
        alpha = alpha.point(lambda p: int(p * opacity))
        wm.putalpha(alpha)

    margin = 20
    coords = _position_coords(img.size, wm.size, position, margin)
    img.paste(wm, (int(coords[0]), int(coords[1])), wm)
    return img


def _position_coords(
    img_size: tuple[int, int],
    obj_size: tuple[int, int],
    position: str,
    margin: int,
) -> tuple[int, int]:
    """Calculate top-left placement for *obj_size* inside *img_size*."""
    iw, ih = img_size
    ow, oh = obj_size
    positions = {
        "center": ((iw - ow) // 2, (ih - oh) // 2),
        "top-left": (margin, margin),
        "top-right": (iw - ow - margin, margin),
        "bottom-left": (margin, ih - oh - margin),
        "bottom-right": (iw - ow - margin, ih - oh - margin),
    }
    return positions.get(position, positions["bottom-right"])


# ---------------------------------------------------------------------------
# Dispatch table
# ---------------------------------------------------------------------------

OPERATIONS = {
    "resize": op_resize,
    "thumbnail": op_thumbnail,
    "convert": op_convert,
    "strip_exif": op_strip_exif,
    "watermark": op_watermark,
}


# ---------------------------------------------------------------------------
# Save helper
# ---------------------------------------------------------------------------


def _save(img: Image.Image, output_path: Path, suffix: str = "") -> Path:
    """Save *img* respecting any format/quality set by ``op_convert``."""
    fmt = img.info.get("_pipeline_format", None)
    quality = img.info.get("_pipeline_quality", 85)

    if fmt:
        ext = f".{fmt}" if not fmt.startswith(".") else fmt
        pil_fmt = FORMAT_MAP.get(fmt.lower().lstrip("."), "WEBP")
    else:
        ext = output_path.suffix or ".webp"
        pil_fmt = FORMAT_MAP.get(ext.lstrip(".").lower(), "WEBP")

    stem = output_path.stem + suffix
    dest = output_path.with_name(stem + ext)
    dest.parent.mkdir(parents=True, exist_ok=True)

    save_kwargs: dict[str, Any] = {}
    if pil_fmt in ("JPEG", "WEBP"):
        save_kwargs["quality"] = quality
    if pil_fmt == "WEBP":
        save_kwargs["method"] = 4

    # Ensure compatible mode
    if pil_fmt == "JPEG" and img.mode in ("RGBA", "LA", "PA"):
        img = img.convert("RGB")

    img.save(dest, format=pil_fmt, **save_kwargs)
    logger.info("Saved %s", dest)
    return dest


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def is_supported(path: Path) -> bool:
    """Return True if *path* has a supported image extension."""
    return path.suffix.lower() in SUPPORTED_EXTENSIONS


def process_image(
    src: Path,
    profile: Profile,
    output_dir: Path,
) -> list[Path]:
    """Process a single image through every operation in *profile*.

    Returns a list of output file paths (may be >1 if thumbnails are generated).
    """
    if not is_supported(src):
        logger.warning("Skipping unsupported file: %s", src)
        return []

    logger.info("Processing %s with profile '%s'", src, profile.name)
    img = Image.open(src)
    # Ensure we work in RGB(A) regardless of source mode
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")

    output_base = output_dir / src.stem
    written: list[Path] = []

    for op in profile.operations:
        func = OPERATIONS.get(op.name)
        if func is None:
            logger.warning("Unknown operation '%s', skipping", op.name)
            continue

        result = func(img, op.params)

        # Thumbnail returns a list of (image, suffix) pairs
        if op.name == "thumbnail" and isinstance(result, list):
            for thumb_img, thumb_suffix in result:
                written.append(_save(thumb_img, output_base, suffix=thumb_suffix))
            # After thumbnails we do not continue the chain on the original
            # image -- each thumbnail is a final output.
            return written

        img = result

    # Save final result
    written.append(_save(img, output_base))
    return written
