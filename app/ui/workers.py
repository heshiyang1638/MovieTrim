"""Background workers: metadata probing, detection and batch cropping."""

from __future__ import annotations

import os
import queue
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from ..core.cutter import CutOptions, process_file
from ..core.detector import DetectOptions, detect_array, load_gray_ex
from ..core.models import ImageInfo, ProcessResult, Trim


def make_thumb(image: Image.Image, box: tuple[int, int] = (192, 108)) -> QImage:
    thumb = image.copy()
    thumb.thumbnail(box, Image.Resampling.LANCZOS)
    rgb = thumb.convert("RGB")
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3,
                  QImage.Format.Format_RGB888)
    return qimg.copy()


class DetectWorker(QThread):
    """Serial detection queue; keeps the UI responsive while importing."""

    result = Signal(str, object, object, int)   # path, DetectResult | None, QImage | None, gen

    def __init__(self, opts: DetectOptions, parent=None):
        super().__init__(parent)
        self.opts = opts
        self._queue: queue.Queue = queue.Queue()

    def submit(self, path: str, generation: int):
        self._queue.put((path, generation))

    def drain(self):
        """Drop everything that has not started yet (options changed)."""
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass

    def stop(self):
        self._queue.put(None)

    def run(self):
        while True:
            item = self._queue.get()
            if item is None:
                return
            path, generation = item
            try:
                arr, pil = load_gray_ex(path)
                res = detect_array(arr, self.opts)
                thumb = make_thumb(pil)
            except Exception:
                traceback.print_exc()
                res, thumb = None, None
            self.result.emit(path, res, thumb, generation)


class BatchWorker(QThread):
    """Processes a list of (path, trim, info) with a small thread pool."""

    progress = Signal(int, int, str)
    item_done = Signal(str, object)
    done = Signal(int, int, int)          # ok, skipped, failed

    def __init__(self, jobs: list[tuple[str, Trim, ImageInfo]], out_dir: str,
                 opts: CutOptions, parent=None):
        super().__init__(parent)
        self._jobs = jobs
        self._out_dir = out_dir
        self._opts = opts
        self._cancel = False
        self._workers = max(2, min(8, (os.cpu_count() or 4)))

    def cancel(self):
        self._cancel = True

    def run(self):
        total = len(self._jobs)
        ok = skipped = failed = 0
        finished = 0
        if total == 0:
            self.done.emit(0, 0, 0)
            return

        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            futures = {}
            for path, trim, info in self._jobs:
                if self._cancel:
                    break
                futures[pool.submit(self._safe, path, trim, info)] = path

            for future in as_completed(futures):
                result: ProcessResult = future.result()
                if result.message == "已取消":      # never started, not a result
                    continue
                finished += 1
                if result.status == "done":
                    ok += 1
                elif result.status == "skipped":
                    skipped += 1
                else:
                    failed += 1
                self.item_done.emit(result.src, result)
                self.progress.emit(finished, total, os.path.basename(result.src))
        self.done.emit(ok, skipped, failed)

    def _safe(self, path: str, trim: Trim, info: ImageInfo) -> ProcessResult:
        if self._cancel:      # drop work that has not started yet
            return ProcessResult(src=path, out=None, status="skipped", message="已取消")
        try:
            return process_file(path, trim, info, self._out_dir, self._opts)
        except Exception as exc:
            traceback.print_exc()
            return ProcessResult(src=path, out=None, status="failed",
                                 message=f"{type(exc).__name__}: {exc}")
