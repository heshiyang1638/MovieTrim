"""Shared value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Trim:
    """Pixels to remove from each side."""

    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0

    def is_zero(self) -> bool:
        return not (self.left or self.top or self.right or self.bottom)

    def clamped(self, width: int, height: int) -> "Trim":
        left = max(0, min(self.left, width - 1))
        top = max(0, min(self.top, height - 1))
        right = max(0, min(self.right, width - left - 1))
        bottom = max(0, min(self.bottom, height - top - 1))
        return Trim(left, top, right, bottom)

    def as_dict(self) -> dict:
        return {"left": self.left, "top": self.top, "right": self.right, "bottom": self.bottom}


@dataclass
class ImageInfo:
    path: str
    width: int
    height: int
    fmt: str                    # "JPEG" / "PNG" / "WEBP" ...
    mode: str                   # "RGB" / "RGBA" / "P" ...
    orientation: int = 1        # EXIF orientation, 1 = as stored
    mcux: int = 1               # cropping grid for lossless operations
    mcuy: int = 1
    progressive: bool = False
    sampling: str = "-"
    has_icc: bool = False
    has_exif: bool = False
    file_size: int = 0

    @property
    def supported_lossless(self) -> bool:
        return self.fmt == "JPEG" and self.orientation == 1

    @property
    def rotation_pending(self) -> bool:
        return self.orientation != 1


@dataclass
class DetectResult:
    trim: Trim = field(default_factory=Trim)
    threshold: int = 12
    auto_threshold: bool = True
    warnings: list[str] = field(default_factory=list)
    rejected: bool = False
    keep_ratio: float = 1.0

    @property
    def trimmed_pixels(self) -> int:
        t = self.trim
        return t.left + t.top + t.right + t.bottom


@dataclass
class CropRect:
    x: int
    y: int
    w: int
    h: int

    def as_box(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.x + self.w, self.y + self.h


@dataclass
class CropPlan:
    rect: CropRect
    mode: str                   # "lossless" | "exact" | "none"
    residual: Trim = field(default_factory=Trim)   # black left behind by MCU rounding
    note: str = ""

    @property
    def changed(self) -> bool:
        return self.mode != "none"


@dataclass
class ProcessResult:
    src: str
    out: Optional[str]
    status: str                 # "done" | "skipped" | "failed"
    message: str = ""
    width_before: int = 0
    height_before: int = 0
    width_after: int = 0
    height_after: int = 0
    mode: str = ""
