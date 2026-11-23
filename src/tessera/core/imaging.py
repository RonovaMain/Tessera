from __future__ import annotations

_heif_ready = False


def ensure_heif() -> None:
    global _heif_ready
    if _heif_ready:
        return
    _heif_ready = True
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:
        pass


def open_gray(path, max_side: int = 512):
    """Open an image as an upright 'L' PIL image with long side <= max_side.

    Returns (image, original_pixel_count). Uses JPEG draft mode so large photos load fast.
    """
    from PIL import Image, ImageOps
    ensure_heif()
    with Image.open(path) as im:
        pixels = im.width * im.height
        try:
            im.draft("L", (max_side * 2, max_side * 2))
        except Exception:
            pass
        im = ImageOps.exif_transpose(im)
        im = im.convert("L")
        im.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)
        return im, pixels


def thumbnail_rgba(path, size: int = 120):
    """(rgba_bytes, width, height) for UI thumbnails, or None."""
    try:
        from PIL import Image, ImageOps
        ensure_heif()
        with Image.open(path) as im:
            try:
                im.draft("RGB", (size * 2, size * 2))
            except Exception:
                pass
            im = ImageOps.exif_transpose(im).convert("RGBA")
            im.thumbnail((size, size), Image.Resampling.BILINEAR)
            return im.tobytes(), im.width, im.height
    except Exception:
        return None
