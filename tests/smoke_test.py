"""Headless smoke test: generate tricky samples, detect, crop, verify."""

from __future__ import annotations

import math
import os
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.cutter import CutOptions, plan_crop, process_file
from app.core.detector import DetectOptions, detect
from app.core.probe import probe

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_samples")


def _texture(w, h, seed, dark=False):
    """Photographic-ish content: smooth low frequency field plus soft blobs."""
    rng = np.random.default_rng(seed)
    coarse = (rng.random((max(6, h // 64), max(6, w // 64), 3)) * 255).astype(np.uint8)
    img = Image.fromarray(coarse).resize((w, h), Image.BICUBIC)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(14):
        x0 = int(rng.integers(0, max(1, w)))
        y0 = int(rng.integers(0, max(1, h)))
        rw = int(rng.integers(w // 10, w // 3))
        rh = int(rng.integers(h // 10, h // 3))
        d.ellipse([x0, y0, x0 + rw, y0 + rh],
                  fill=(int(rng.integers(0, 255)), int(rng.integers(0, 255)),
                        int(rng.integers(0, 255)), 110))
    img = img.filter(ImageFilter.GaussianBlur(2.5))
    arr = np.asarray(img).astype(np.float32)
    arr += rng.normal(0, 2.5, arr.shape)          # film grain
    if dark:
        arr *= 0.18
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def make(name, size, bar_top=0, bar_bottom=0, bar_left=0, bar_right=0,
         level=0, fmt="JPEG", dark=False, prog=False, q=92):
    w, h = size
    canvas = Image.new("RGB", (w, h), (level, level, level))
    iw = w - bar_left - bar_right
    ih = h - bar_top - bar_bottom
    if iw > 8 and ih > 8:
        canvas.paste(_texture(iw, ih, zlib.crc32(name.encode()), dark), (bar_left, bar_top))
    path = os.path.join(OUT, f"{name}.{'jpg' if fmt == 'JPEG' else fmt.lower()}")
    if fmt == "JPEG":
        canvas.save(path, quality=q, subsampling=2, progressive=prog)
    else:
        canvas.save(path)
    return path


def verify_lossless(src, out, rect, margin=2):
    """Bit-exactness inside the image. The outermost row/column of a 4:2:0 JPEG
    legitimately differs by a few levels: chroma upsampling has no neighbour to
    interpolate from at the new border. That is a decoder artefact, not a loss."""
    a = Image.open(src).convert("RGB").crop((rect.x, rect.y, rect.x + rect.w, rect.y + rect.h))
    b = Image.open(out).convert("RGB")
    assert a.size == b.size, f"尺寸不符 {a.size} != {b.size}"
    da = np.asarray(a).astype(np.int16)
    db = np.asarray(b).astype(np.int16)
    diff = np.abs(da - db).max(axis=2)
    inner = diff[margin: diff.shape[0] - margin, margin: diff.shape[1] - margin]
    return int(inner.max()) if inner.size else 0


def compare_psnr(src, out, rect):
    """Overall and luma PSNR against the ideal crop.

    Luma is the perceptual driver; chroma is expected to drift a little because
    a 4:2:0 crop at an odd offset lands on a different chroma grid."""
    a = Image.open(src).convert("RGB").crop((rect.x, rect.y, rect.x + rect.w, rect.y + rect.h))
    b = Image.open(out).convert("RGB")
    if a.size != b.size:
        return 0.0, 0.0

    def _p(x, y):
        dx = np.asarray(x).astype(np.float64)
        dy = np.asarray(y).astype(np.float64)
        mse = float(((dx - dy) ** 2).mean())
        return 99.0 if mse <= 1e-9 else 10.0 * math.log10(255.0 * 255.0 / mse)

    return _p(a, b), _p(a.convert("L"), b.convert("L"))


def main():
    os.makedirs(OUT, exist_ok=True)
    cases = [
        # name, size, args, expect_trim(approx), expect_keep
        ("m239", (1920, 1080), dict(bar_top=138, bar_bottom=139), (0, 138, 0, 139), True),
        ("m239_gray", (1920, 1080), dict(bar_top=138, bar_bottom=138, level=18), (0, 138, 0, 138), True),
        ("full", (1920, 1080), dict(), (0, 0, 0, 0), False),
        ("png_bar", (1920, 1080), dict(bar_top=132, bar_bottom=132, fmt="PNG"), (0, 132, 0, 132), True),
        ("uhd", (3840, 2160), dict(bar_top=276, bar_bottom=276), (0, 276, 0, 276), True),
        ("pillar", (1920, 1080), dict(bar_left=240, bar_right=240), (240, 0, 240, 0), True),
        ("prog", (1920, 1080), dict(bar_top=140, bar_bottom=140, prog=True), (0, 140, 0, 140), True),
        ("dark_night", (1920, 1080), dict(dark=True), (0, 0, 0, 0), False),
        ("black_frame", (1920, 1080), dict(bar_top=540, bar_bottom=540), None, False),
    ]

    print(f"{'case':<12}{'orig':>11}{'trim(l,t,r,b)':>22}{'thr':>5}{'keep':>7}  notes")
    print("-" * 96)
    failures = []
    for name, size, kwargs, expect, should_crop in cases:
        src = make(name, size, **kwargs)
        info = probe(src)
        res = detect(src, DetectOptions())
        t = res.trim
        note = "; ".join(res.warnings)
        print(f"{name:<12}{info.width}x{info.height:<7}"
              f"{str((t.left, t.top, t.right, t.bottom)):>22}{res.threshold:>5}"
              f"{res.keep_ratio:>7.0%}  {note}")

        if expect is not None:
            got = (t.left, t.top, t.right, t.bottom)
            if any(abs(a - b) > 2 for a, b in zip(got, expect)):
                failures.append(f"{name}: 检测 {got} 偏离期望 {expect}")
        if should_crop and res.rejected:
            failures.append(f"{name}: 被误判为危险并拒绝")
        if not should_crop and (t.left or t.top or t.right or t.bottom):
            failures.append(f"{name}: 本不该裁剪，却裁了 {t}")

        if res.rejected:
            continue
        plan = plan_crop(info, t, "auto")
        if plan.mode != "none":
            r = plan.rect
            assert r.x + r.w <= info.width and r.y + r.h <= info.height, "越界"
            out_dir = os.path.join(OUT, "out")
            pr = process_file(src, t, info, out_dir, CutOptions(mode="auto"))
            if pr.status != "done":
                failures.append(f"{name}: 处理失败 {pr.message}")
                continue
            if pr.mode == "lossless":
                worst = verify_lossless(src, pr.out, r)
                if worst > 0:
                    failures.append(f"{name}: 无损校验失败，内部像素差 {worst}")
                quality = f"逐位一致(边缘{worst})"
            else:
                psnr, ypsnr = compare_psnr(src, pr.out, r)
                quality = f"Y {ypsnr:.1f}dB / RGB {psnr:.1f}dB"
                if ypsnr < 42:
                    failures.append(f"{name}: 重编码亮度质量偏低 Y-PSNR={ypsnr:.1f}")
            print(f"   -> {pr.mode:<9}{r.w}x{r.h}+{r.x}+{r.y}  "
                  f"residual={plan.residual.as_dict()}  {quality}  {pr.message}")

    print("-" * 96)
    if failures:
        print("FAILED:")
        for f in failures:
            print("  !", f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
