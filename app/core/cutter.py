"""Crop execution: lossless ``jpegtran`` path or exact Pillow re-encode."""

from __future__ import annotations

import io
import math
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from .models import CropPlan, CropRect, ImageInfo, ProcessResult, Trim
from .paths import jpegtran_path

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class CutOptions:
    mode: str = "auto"          # "auto" | "lossless" | "exact"
    suffix: str = "_trimmed"
    overwrite: bool = True
    quality: int = 95           # only used when the original tables are unknown


def _ceil_to(value: int, grid: int) -> int:
    return int(math.ceil(value / grid) * grid)


def _floor_to(value: int, grid: int) -> int:
    return int(value // grid) * grid


def plan_crop(info: ImageInfo, trim: Trim, mode: str) -> CropPlan:
    """Turn a trim request into a concrete crop rectangle.

    In lossless mode the rectangle is snapped *outwards* to the JPEG iMCU grid:
    the start moves back and the end moves forward, so a thin sliver of bar can
    survive but **picture content is never lost**. Snapping inwards (what
    ``jpegtran`` does on its own when given a misaligned offset) would eat up to
    15 px of real image.
    """
    w, h = info.width, info.height
    trim = trim.clamped(w, h)
    box = (trim.left, trim.top, w - trim.right, h - trim.bottom)
    if box[2] <= box[0] or box[3] <= box[1]:
        return CropPlan(CropRect(0, 0, w, h), "none", Trim(), "裁剪区域为空")

    if trim.is_zero():
        return CropPlan(CropRect(0, 0, w, h), "none", Trim(), "无黑边")

    if mode in ("lossless", "auto") and info.supported_lossless and jpegtran_path():
        gx, gy = max(1, info.mcux), max(1, info.mcuy)
        x0 = _floor_to(box[0], gx)
        y0 = _floor_to(box[1], gy)
        x1 = min(w, _ceil_to(box[2], gx))
        y1 = min(h, _ceil_to(box[3], gy))
        if x1 <= x0 or y1 <= y0:
            return CropPlan(CropRect(0, 0, w, h), "none", Trim(), "对齐后区域为空")
        # How much bar survives because of the outward snap (never negative).
        residual = Trim(
            left=max(0, trim.left - x0),
            top=max(0, trim.top - y0),
            right=max(0, x1 - (w - trim.right)),
            bottom=max(0, y1 - (h - trim.bottom)),
        )
        if residual.is_zero():
            note = "严格无损（对齐后零残留）"
        else:
            parts = []
            for side, val in (("左", residual.left), ("上", residual.top),
                              ("右", residual.right), ("下", residual.bottom)):
                if val:
                    parts.append(f"{side}{val}px")
            note = "严格无损，边缘残留 " + "/".join(parts) + " 黑边"
        if mode == "lossless" or residual.is_zero():
            return CropPlan(CropRect(x0, y0, x1 - x0, y1 - y0), "lossless", residual, note)
        # auto: geometry does not allow a clean lossless crop -> prefer the
        # pixel-exact rectangle and pay one re-encode generation instead.
        note = "智能模式：无损对齐会残留 " + "/".join(parts) + "，已改用精确裁剪"
    else:
        note = ""

    if not note:
        if info.rotation_pending:
            note = "图片带 EXIF 旋转，已自动改为精确裁剪"
        elif info.fmt in ("PNG", "BMP", "TIFF", "TIF"):
            note = f"{info.fmt} 为像素级无损格式，直接裁剪即可"
        elif info.fmt == "WEBP":
            note = "WebP 需重新编码（质量 98），画质几乎无变化"
        elif mode != "exact":
            note = "未找到 jpegtran，已回退到精确裁剪"
    return CropPlan(CropRect(box[0], box[1], box[2] - box[0], box[3] - box[1]),
                    "exact", Trim(), note)


def _unique_target(src: str, out_dir: str, suffix: str, ext: str, overwrite: bool) -> str:
    src_path = Path(src).resolve()
    stem = Path(src).stem
    target = Path(out_dir) / f"{stem}{suffix}{ext}"
    if target.resolve() == src_path:            # never overwrite the source
        target = Path(out_dir) / f"{stem}{suffix}_1{ext}"
    if overwrite:
        return str(target)
    index = 1
    base = target
    while target.exists():
        target = base.with_name(f"{base.stem}_{index}{base.suffix}")
        index += 1
    return str(target)


def _run_jpegtran(src: str, dst: str, plan: CropPlan, info: ImageInfo) -> tuple[bool, str]:
    exe = jpegtran_path()
    if not exe:
        return False, "jpegtran 不可用"
    rect = plan.rect
    cmd = [
        exe,
        "-copy", "all",                       # keep EXIF + ICC, otherwise colours drift
        "-crop", f"{rect.w}x{rect.h}+{rect.x}+{rect.y}",
    ]
    if info.progressive:
        cmd.append("-progressive")            # keep the original scan order
    cmd += ["-outfile", dst, src]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=120,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"jpegtran 调用失败：{exc}"
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "").strip().splitlines()
        return False, msg[-1] if msg else f"jpegtran 退出码 {proc.returncode}"
    try:
        with Image.open(dst) as check:
            if check.size != (rect.w, rect.h):
                return False, f"输出尺寸异常 {check.size}"
    except Exception as exc:
        return False, f"输出文件无法读取：{exc}"
    return True, ""


def _subsampling_code(layer) -> int | None:
    if not layer:
        return None
    try:
        h = max(int(item[1]) for item in layer)
        v = max(int(item[2]) for item in layer)
    except Exception:
        return None
    if h == 2 and v == 2:
        return 2      # 4:2:0
    if h == 2 and v == 1:
        return 1      # 4:2:2
    return 0          # 4:4:4


def _encode_png_smallest(image: Image.Image, kwargs: dict) -> bytes:
    """PNG has no quality knob, only compressor settings.

    Which setting wins depends on the picture (measured: ``optimize`` gave
    5.56 MB where the default gave 5.45 MB, and the opposite on a 6 MP frame),
    so small images get both encodings and we keep the smaller one. On large
    frames the second pass costs more than the few percent it saves, so those
    take the single best-on-average setting.
    """
    megapixels = image.width * image.height / 1_000_000
    attempts = ({}, {"optimize": True}) if megapixels <= 4.0 else ({"optimize": True},)
    best: bytes | None = None
    for extra in attempts:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", **{**kwargs, **extra})
        data = buffer.getvalue()
        if best is None or len(data) < len(best):
            best = data
    return best or b""


def _run_pillow(src: str, dst: str, plan: CropPlan, opts: CutOptions) -> tuple[bool, str]:
    with Image.open(src) as im:
        fmt = (im.format or "").upper()
        quant = getattr(im, "quantization", None)
        layer = getattr(im, "layer", None)
        icc = im.info.get("icc_profile")
        dpi = im.info.get("dpi")
        progressive = bool(im.info.get("progressive"))
        exif = None
        try:
            raw_exif = im.getexif()
            if raw_exif:
                raw_exif[0x0112] = 1      # pixels are upright after transpose
                exif = raw_exif.tobytes()
        except Exception:
            exif = None

        work = ImageOps.exif_transpose(im) if im.getexif() else im
        out = work.crop(plan.rect.as_box())

        save_kwargs: dict = {}
        note = ""
        if fmt == "JPEG":
            if quant:
                keys = sorted(quant)
                save_kwargs["qtables"] = [list(quant[k]) for k in keys]
            else:
                save_kwargs["quality"] = opts.quality
            ss = _subsampling_code(layer)
            if ss is not None:
                save_kwargs["subsampling"] = ss
            save_kwargs["progressive"] = progressive
            if icc:
                save_kwargs["icc_profile"] = icc
            if exif:
                save_kwargs["exif"] = exif
            out.save(dst, format="JPEG", **save_kwargs)
        elif fmt == "PNG":
            if icc:
                save_kwargs["icc_profile"] = icc
            if dpi:
                save_kwargs["dpi"] = dpi
            # A screenshot saved as RGBA almost always carries an alpha channel
            # that is 255 everywhere: 25 % of the raw data for nothing. Dropping
            # it is lossless - every visible pixel keeps its exact value.
            if out.mode in ("RGBA", "LA"):
                try:
                    if out.getchannel("A").getextrema() == (255, 255):
                        before = out.mode
                        out = out.convert("RGB" if out.mode == "RGBA" else "L")
                        note = f"{before} 全不透明，已丢弃无用 Alpha 通道"
                except Exception:
                    pass
            data = _encode_png_smallest(out, save_kwargs)
            with open(dst, "wb") as fp:
                fp.write(data)
        elif fmt == "WEBP":
            if icc:
                save_kwargs["icc_profile"] = icc
            out.save(dst, format="WEBP", quality=98, method=6, **save_kwargs)
        elif fmt in ("BMP", "TIFF", "TIF"):
            out.save(dst, format=fmt)
        else:
            out.save(dst)
    return True, note


def process_file(src: str, trim: Trim, info: ImageInfo, out_dir: str,
                 opts: CutOptions) -> ProcessResult:
    result = ProcessResult(
        src=src, out=None, status="skipped",
        width_before=info.width, height_before=info.height,
    )
    plan = plan_crop(info, trim, opts.mode)
    result.mode = plan.mode
    if plan.mode == "none":
        result.message = plan.note or "无黑边"
        return result

    os.makedirs(out_dir, exist_ok=True)
    ext = os.path.splitext(src)[1]
    dst = _unique_target(src, out_dir, opts.suffix, ext, opts.overwrite)

    ok = False
    message = ""
    if plan.mode == "lossless":
        ok, message = _run_jpegtran(src, dst, plan, info)
        if not ok:                       # graceful degradation, never leave junk
            try:
                os.remove(dst)
            except OSError:
                pass
            failed_reason = message
            plan = plan_crop(info, trim, "exact")   # retry with the ideal rectangle
            ok, message2 = _run_pillow(src, dst, plan, opts)
            result.mode = "exact"
            plan = CropPlan(plan.rect, "exact", Trim(),
                            (failed_reason + "；已回退精确模式") if failed_reason else plan.note)
            message = message2 if ok else (message2 or failed_reason)
    else:
        ok, message = _run_pillow(src, dst, plan, opts)

    if not ok:
        try:                       # never leave a half-written file behind
            if os.path.isfile(dst):
                os.remove(dst)
        except OSError:
            pass
        result.status = "failed"
        result.message = message or "处理失败"
        return result

    result.out = dst
    result.status = "done"
    result.width_after = plan.rect.w
    result.height_after = plan.rect.h
    result.message = "；".join(part for part in (plan.note, message) if part)
    return result
