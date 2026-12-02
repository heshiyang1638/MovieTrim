"""Black-bar detection.

Design notes (why not simply "average row brightness"):

* A burned-in subtitle, a burned-in timecode or a stray bright pixel raises the
  *mean* of a whole row, so a mean-based test silently **misses** real bars.
* A dark night scene has a low mean too, so a mean-based test happily **cuts
  into the picture**.

Both failure modes disappear once we require a bar row to be *uniform and
dark*: every pixel below the threshold **and** almost no variance. A real bar
is a flat band; picture content always carries some texture, grain or noise.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from PIL import Image, ImageOps

from .models import DetectResult, ImageInfo, Trim

MIN_THRESHOLD = 12
MAX_THRESHOLD = 48
STD_TOLERANCE = 3.0
GAP_TOLERANCE = 1
MIN_KEEP_RATIO = 0.18       # refuse to leave less than 18 % of the area
MIN_KEEP_SIDE_RATIO = 0.20  # ... or less than 20 % of either dimension


@dataclass
class DetectOptions:
    threshold: Optional[int] = None   # None -> auto
    edges: str = "all"                # "all" | "tb" | "lr"
    std_tolerance: float = STD_TOLERANCE
    gap_tolerance: int = GAP_TOLERANCE
    min_keep_ratio: float = MIN_KEEP_RATIO
    min_keep_side_ratio: float = MIN_KEEP_SIDE_RATIO


def load_gray_ex(path: str) -> tuple[np.ndarray, Image.Image]:
    """Decode *path* once; return (8-bit luminance map, EXIF-upright image)."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode.startswith("I;16") or im.mode in ("I;16B", "I;16L", "I;16N"):
            data = np.asarray(im).astype(np.uint32)
            if data.size and int(data.max()) > 255:
                arr = np.clip(data >> 8, 0, 255).astype(np.uint8)      # real 16-bit
            else:
                arr = np.clip(data, 0, 255).astype(np.uint8)           # 8-bit values
            return arr, im.convert("L")
        if im.mode == "I":
            data = np.asarray(im).astype(np.float64)
            peak = float(data.max()) if data.size else 0.0
            scale = 255.0 / peak if peak > 255 else 1.0
            arr = np.clip(data * scale, 0, 255).astype(np.uint8)
            return arr, im.convert("L")
        if im.mode in ("RGBA", "LA", "PA", "P", "CMYK", "YCbCr"):
            im = im.convert("RGB")
        arr = np.asarray(im.convert("L"), dtype=np.uint8)
        return arr, im


def load_gray(path: str) -> np.ndarray:
    """Decode *path*, honour EXIF rotation and return an 8-bit luminance map."""
    return load_gray_ex(path)[0]


def auto_threshold(arr: np.ndarray) -> int:
    """Guess a threshold from the outermost pixels of all four sides.

    Only sides that *look like a bar* are allowed to vote: a bar is a flat band
    (near zero variance) of low luminance. A plain "the edge is dark" test is
    not enough -- a night scene is dark too, yet full of texture. When no side
    looks like a bar we stay conservative and assume there is nothing to trim.
    """
    if arr.size == 0:
        return MIN_THRESHOLD
    h, w = arr.shape[:2]
    k = max(2, min(8, min(h, w) // 8))
    strips = (arr[:k, :], arr[h - k:, :], arr[:, :k], arr[:, w - k:])

    votes: list[float] = []
    for strip in strips:
        if strip.size == 0:
            continue
        level = float(np.percentile(strip, 99))
        flatness = float(strip.std())
        if level <= 45 and flatness <= 4.0:
            votes.append(level)

    if not votes:
        return MIN_THRESHOLD
    guess = round(min(votes) + 10)

    # A bar has to be clearly darker than the picture itself. Without this a
    # uniformly dim frame (night scene, fade-in) looks exactly like a bar.
    centre = arr[h // 4: (3 * h) // 4, w // 4: (3 * w) // 4]
    picture_level = float(np.median(centre)) if centre.size else 0.0
    cap = max(float(MIN_THRESHOLD), picture_level * 0.45)

    return int(max(MIN_THRESHOLD, min(MAX_THRESHOLD, guess, cap)))


def _bar_flags(arr: np.ndarray, threshold: int, std_tolerance: float, axis: int) -> np.ndarray:
    """Boolean mask: is this row (axis=1) / column (axis=0) part of a bar?"""
    if axis == 1:
        mx = arr.max(axis=1)
        step = max(1, arr.shape[1] // 512)   # variance on a subsample is plenty
        sub = arr[:, ::step]
    else:
        # Reduce along axis 0 directly: transposing first yields a strided view
        # that is several times slower on 4K frames.
        mx = arr.max(axis=0)
        step = max(1, arr.shape[0] // 512)
        sub = arr[::step, :]
    sd = sub.std(axis=0 if axis == 0 else 1, dtype=np.float32)
    return (mx <= threshold) & (sd <= std_tolerance)


def _leading_run(flags: np.ndarray, gap_tolerance: int) -> int:
    """Length of the bar starting at index 0, tolerating tiny speckles."""
    last = -1
    gap = 0
    for i in range(int(flags.size)):
        if flags[i]:
            last = i
            gap = 0
        else:
            gap += 1
            if gap > gap_tolerance:
                break
    return last + 1 if last >= 0 else 0


def detect_array(arr: np.ndarray, opts: DetectOptions | None = None) -> DetectResult:
    opts = opts or DetectOptions()
    h, w = arr.shape[:2]
    result = DetectResult()

    if h < 8 or w < 8:
        result.warnings.append("图像过小，已跳过")
        result.rejected = True
        return result

    threshold = opts.threshold
    result.auto_threshold = threshold is None
    if threshold is None:
        threshold = auto_threshold(arr)
    threshold = int(max(0, min(255, threshold)))
    result.threshold = threshold

    top = bottom = left = right = 0

    if opts.edges in ("all", "tb"):
        rows = _bar_flags(arr, threshold, opts.std_tolerance, axis=1)
        top = _leading_run(rows, opts.gap_tolerance)
        bottom = _leading_run(rows[::-1], opts.gap_tolerance)

    # Look for pillar bars only inside the already-trimmed vertical band, so
    # that a black corner can never be mistaken for a full-height bar.
    y0, y1 = top, h - bottom
    if y1 - y0 < 4:
        y0, y1 = 0, h
    band = arr[y0:y1, :]

    if opts.edges in ("all", "lr"):
        cols = _bar_flags(band, threshold, opts.std_tolerance, axis=0)
        left = _leading_run(cols, opts.gap_tolerance)
        right = _leading_run(cols[::-1], opts.gap_tolerance)

    keep_w = w - left - right
    keep_h = h - top - bottom

    # --- fail-safe: never destroy an image because of a black frame --------
    if keep_w <= 0 or keep_h <= 0:
        result.rejected = True
        result.trim = Trim()
        result.warnings.append("检测结果为空，已放弃裁剪")
        return result

    keep_ratio = (keep_w * keep_h) / float(w * h)
    result.keep_ratio = keep_ratio
    if keep_ratio < opts.min_keep_ratio or keep_w < w * opts.min_keep_side_ratio \
            or keep_h < h * opts.min_keep_side_ratio:
        result.rejected = True
        result.trim = Trim()
        result.warnings.append(
            f"保留区域仅 {keep_w}×{keep_h}（{keep_ratio:.0%}），疑似黑场帧，已跳过"
        )
        return result

    result.trim = Trim(left, top, right, bottom)

    # --- soft sanity checks ------------------------------------------------
    if opts.edges == "all":
        if abs(top - bottom) > max(8, int(h * 0.04)) and min(top, bottom) > 0:
            result.warnings.append(f"上下黑边不等高（{top} / {bottom} px），建议核对")
        if abs(left - right) > max(8, int(w * 0.04)) and min(left, right) > 0:
            result.warnings.append(f"左右黑边不等宽（{left} / {right} px），建议核对")
    if result.auto_threshold and threshold >= 40:
        result.warnings.append("边缘亮度较高，自动阈值偏松，建议手动下调")
    return result


def detect(path: str, opts: DetectOptions | None = None,
           info: ImageInfo | None = None) -> DetectResult:
    arr = load_gray(path)
    return detect_array(arr, opts)
