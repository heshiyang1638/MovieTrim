"""Read lightweight metadata for a candidate image."""

from __future__ import annotations

import os

from PIL import Image

from .jpeg_info import read_jpeg_info
from .models import ImageInfo

SUPPORTED_EXTS = {
    ".jpg", ".jpeg", ".jpe", ".jfif",
    ".png", ".webp", ".bmp", ".tif", ".tiff",
}

# EXIF orientations 5..8 swap width and height once applied.
_SWAPPED = {5, 6, 7, 8}


def is_supported(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTS


def probe(path: str) -> ImageInfo:
    """Return metadata for *path*. Raises on unreadable files."""
    with Image.open(path) as im:
        fmt = (im.format or "").upper()
        width, height = im.size
        mode = im.mode
        orientation = 1
        try:
            exif = im.getexif()
            if exif:
                orientation = int(exif.get(0x0112, 1) or 1)
        except Exception:
            orientation = 1

    if orientation in _SWAPPED:
        width, height = height, width

    mcux = mcuy = 1
    progressive = False
    sampling = "-"
    has_icc = False
    has_exif = False

    if fmt in {"JPEG", "MPO"}:
        meta = read_jpeg_info(path)
        if meta is not None:
            mcux, mcuy = max(1, meta.mcux), max(1, meta.mcuy)
            progressive = meta.progressive
            sampling = meta.sampling
            has_icc = meta.has_icc
            has_exif = meta.has_exif
        else:  # extremely defensive: assume the most common subsampling
            mcux = mcuy = 16
            sampling = "4:2:0"
    else:
        with Image.open(path) as im:
            has_icc = bool(im.info.get("icc_profile"))

    try:
        file_size = os.path.getsize(path)
    except OSError:
        file_size = 0

    return ImageInfo(
        path=path,
        width=width,
        height=height,
        fmt=fmt,
        mode=mode,
        orientation=orientation,
        mcux=mcux,
        mcuy=mcuy,
        progressive=progressive,
        sampling=sampling,
        has_icc=has_icc,
        has_exif=has_exif,
        file_size=file_size,
    )
