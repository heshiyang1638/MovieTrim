"""Application entry point."""

from __future__ import annotations

import os
import sys
import traceback

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from .core.paths import app_dir, resource_root
from .ui import theme
from .ui.main_window import MainWindow


def _excepthook(exc_type, exc, tb):
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    print(text, file=sys.stderr)
    app = QApplication.instance()
    if app is not None:
        QMessageBox.critical(None, "出错了", text[-1500:])


def _selftest() -> int:
    """Headless sanity check used to verify a frozen build."""
    import tempfile

    from PIL import Image, ImageDraw

    from .core.cutter import CutOptions, process_file
    from .core.detector import detect
    from .core.paths import jpegtran_path
    from .core.probe import probe

    lines: list[str] = []
    ok = True
    work = tempfile.mkdtemp(prefix="movietrim_selftest_")
    src = os.path.join(work, "sample.jpg")

    img = Image.new("RGB", (1280, 720), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    for y in range(100, 620):
        draw.line([(0, y), (1279, y)], fill=((y * 7) % 200 + 40, (y * 3) % 180 + 50, (y * 5) % 160 + 60))
    img.save(src, quality=92, subsampling=2)

    lines.append(f"jpegtran = {jpegtran_path()}")
    lines.append(f"frozen   = {bool(getattr(sys, 'frozen', False))}")

    info = probe(src)
    lines.append(f"probe    = {info.width}x{info.height} {info.fmt} iMCU={info.mcux}x{info.mcuy}")

    result = detect(src)
    lines.append(f"detect   = {result.trim} threshold={result.threshold}")
    if (result.trim.top, result.trim.bottom) != (100, 100):
        ok = False
        lines.append("!! 检测结果不符预期 (100, 100)")

    cut = process_file(src, result.trim, info, os.path.join(work, "auto"),
                       CutOptions(mode="auto"))
    lines.append(f"auto     = {cut.status} {cut.width_after}x{cut.height_after} {cut.message}")
    if cut.status != "done" or (cut.width_after, cut.height_after) != (1280, 520):
        ok = False
        lines.append("!! 智能模式结果不符预期 1280x520")

    lossless = process_file(src, result.trim, info, os.path.join(work, "lossless"),
                            CutOptions(mode="lossless"))
    lines.append(f"lossless = {lossless.status} {lossless.width_after}x{lossless.height_after}"
                 f" {lossless.message}")
    # 100 -> snapped outwards to the 16 px grid: 96..624 = 528 rows, 4 px bar left
    if lossless.status != "done" or (lossless.width_after, lossless.height_after) != (1280, 528):
        ok = False
        lines.append("!! 严格无损结果不符预期 1280x528")

    lines.append("RESULT   = " + ("PASS" if ok else "FAIL"))

    # Qt side: prove the frozen bundle can build and paint the real window.
    try:
        from PySide6.QtWidgets import QApplication as _QA

        _app = _QA.instance() or _QA([])
        _app.setStyleSheet(theme.QSS)
        window = MainWindow()
        window.resize(1100, 700)
        window.show()
        shot = window.grab()
        shot.save(os.path.join(app_dir(), "selftest_ui.png"))
        window.close()
        lines.insert(-1, f"qt       = OK {shot.width()}x{shot.height()}")
    except Exception as exc:  # pragma: no cover - diagnostic path
        ok = False
        lines.insert(-1, f"!! Qt 启动失败: {type(exc).__name__}: {exc}")
        lines[-1] = "RESULT   = FAIL"

    report = os.path.join(app_dir(), "selftest.txt")
    try:
        with open(report, "w", encoding="utf-8") as fp:
            fp.write("\n".join(lines) + "\n")
    except OSError:
        pass
    print("\n".join(lines))
    return 0 if ok else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return _selftest()

    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)

    if sys.platform == "win32":
        try:  # let the taskbar use our icon instead of pythonw.exe
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MovieTrim.App")
        except Exception:  # noqa: BLE001 - cosmetic only
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("MovieTrim")
    app.setApplicationDisplayName("电影截图去黑边")
    app.setOrganizationName("MovieTrim")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setStyleSheet(theme.QSS)

    # assets live in _internal/ when frozen, hence resource_root() not app_dir()
    icon_path = os.path.join(resource_root(), "app", "assets", "app.ico")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    sys.excepthook = _excepthook

    window = MainWindow()
    window.show()

    args = [a for a in sys.argv[1:] if os.path.exists(a)]
    if args:
        window.add_paths(args)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
