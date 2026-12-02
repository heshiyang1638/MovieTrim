"""Minimal JPEG header parser.

We need three facts that Pillow does not expose reliably across versions:

* the iMCU size (8 x max sampling factor) -- ``jpegtran`` can only crop
  losslessly on this grid,
* whether the stream is progressive (``jpegtran`` should keep it that way),
* whether EXIF / ICC payloads are present (``-copy all`` must be used).
"""

from __future__ import annotations

from dataclasses import dataclass

# SOF markers that carry frame geometry (C4 = DHT, C8 = JPG, CC = DAC).
SOF_MARKERS = {
    0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
}
SOF_PROGRESSIVE = {0xC2, 0xC6, 0xCA, 0xCE}


@dataclass
class JpegInfo:
    width: int = 0
    height: int = 0
    components: int = 0
    mcux: int = 8
    mcuy: int = 8
    progressive: bool = False
    has_exif: bool = False
    has_icc: bool = False
    has_adobe: bool = False
    sampling: str = "?"


def _iter_segments(fp):
    """Yield ``(marker, payload)`` for every marker segment, stopping at SOS."""
    if fp.read(2) != b"\xff\xd8":
        return
    while True:
        byte = fp.read(1)
        if not byte:
            return
        # Resynchronise on 0xFF: tolerate padding and stray bytes.
        if byte != b"\xff":
            continue
        marker = fp.read(1)
        while marker == b"\xff":  # fill bytes
            marker = fp.read(1)
        if not marker:
            return
        code = marker[0]
        if code == 0x00 or 0xD0 <= code <= 0xD9 or code == 0x01:
            continue  # standalone markers carry no length
        if code == 0xDA:  # start of scan: header section is done
            return
        raw_len = fp.read(2)
        if len(raw_len) < 2:
            return
        seg_len = int.from_bytes(raw_len, "big")
        if seg_len < 2:
            return
        payload = fp.read(seg_len - 2)
        yield code, payload


def read_jpeg_info(path: str) -> JpegInfo | None:
    """Parse the marker headers of *path*; returns ``None`` when it is not JPEG."""
    info = JpegInfo()
    try:
        with open(path, "rb") as fp:
            for code, payload in _iter_segments(fp):
                if code == 0xE1 and payload[:6] == b"Exif\x00\x00":
                    info.has_exif = True
                elif code == 0xE2 and payload[:12] == b"ICC_PROFILE\x00":
                    info.has_icc = True
                elif code == 0xEE and payload[:5] == b"Adobe":
                    info.has_adobe = True
                elif code in SOF_MARKERS:
                    if len(payload) < 6:
                        continue
                    info.height = int.from_bytes(payload[1:3], "big")
                    info.width = int.from_bytes(payload[3:5], "big")
                    info.components = payload[5]
                    info.progressive = code in SOF_PROGRESSIVE
                    max_h = max_v = 1
                    for i in range(info.components):
                        off = 6 + i * 3
                        if off + 1 >= len(payload):
                            break
                        samp = payload[off + 1]
                        h, v = samp >> 4, samp & 0x0F
                        max_h = max(max_h, h or 1)
                        max_v = max(max_v, v or 1)
                    info.mcux = 8 * max_h
                    info.mcuy = 8 * max_v
                    info.sampling = {
                        (2, 2): "4:2:0",
                        (2, 1): "4:2:2",
                        (1, 1): "4:4:4",
                        (4, 1): "4:1:1",
                    }.get((max_h, max_v), f"{max_h}x{max_v}")
                    return info
    except OSError:
        return None
    return info if info.width else None
