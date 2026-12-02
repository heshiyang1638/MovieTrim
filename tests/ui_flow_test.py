"""Drive the real window end-to-end: import -> detect -> batch -> verify."""

from __future__ import annotations

import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image                                               # noqa: E402
from PySide6.QtCore import QTimer                                   # noqa: E402
from PySide6.QtWidgets import QApplication                          # noqa: E402

from app.ui.main_window import MainWindow                           # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "tests", "_samples")


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()

    out_dir = os.path.join(ROOT, "tests", "_ui_out")
    shutil.rmtree(out_dir, ignore_errors=True)

    names = ("m239.jpg", "pillar.jpg", "uhd.jpg", "full.jpg", "png_bar.png",
             "m239_gray.jpg", "prog.jpg", "dark_night.jpg", "black_frame.jpg")
    win.add_paths([os.path.join(SAMPLES, n) for n in names
                   if os.path.exists(os.path.join(SAMPLES, n))])

    win.same_dir.setChecked(False)
    win.out_edit.setText(out_dir)

    state = {"started": False, "ticks": 0}

    def tick():
        state["ticks"] += 1
        if not state["started"]:
            if all(e.result is not None for e in win.entries.values()):
                state["started"] = True
                win._start_batch()
            elif state["ticks"] > 60:
                print("检测超时")
                app.quit()
            return
        if win._batch is None and win.btn_start.isEnabled():
            app.quit()

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(100)
    QTimer.singleShot(30000, app.quit)
    app.exec()

    print(f"状态栏: {win.status_label.text()}")
    produced = sorted(os.listdir(out_dir)) if os.path.isdir(out_dir) else []
    print(f"输出 {len(produced)} 个文件:")
    for name in produced:
        with Image.open(os.path.join(out_dir, name)) as im:
            print(f"   {name:<26} {im.size[0]}×{im.size[1]}")
    for entry in win.entries.values():
        print(f"   {os.path.basename(entry.path):<18} {entry.state:<8} {entry.row.meta.text()[:44]}")
    win.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
