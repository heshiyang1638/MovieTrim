"""Render the window to PNGs using a real event loop.

``QTest.qWait`` keeps the GIL for its whole duration, which starves the
detection thread and makes screenshots look half-finished. A normal event
loop (QTimer.singleShot + app.exec) behaves like the real application.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer                                  # noqa: E402
from PySide6.QtGui import QFont                                   # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

from app.ui import theme                                          # noqa: E402
from app.ui.main_window import MainWindow                          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setStyleSheet(theme.QSS)

    win = MainWindow()
    win.resize(1420, 880)
    win.show()

    # Screenshots go into the repo: make sure no local path from a previous
    # session (settings.json) ends up visible in the output-directory field.
    win.same_dir.setChecked(True)
    win.out_edit.clear()
    win.suffix_edit.setText("_trimmed")

    samples = os.path.join(ROOT, "tests", "_samples")
    names = ("m239.jpg", "pillar.jpg", "uhd.jpg", "full.jpg", "png_bar.png")
    win.add_paths([os.path.join(samples, n) for n in names
                   if os.path.exists(os.path.join(samples, n))])

    def step1():
        win.list.setCurrentRow(0)
        win.grab().save(os.path.join(ROOT, "tests", "ui_main.png"))
        win.btn_compare.setChecked(True)

    def step2():
        win.grab().save(os.path.join(ROOT, "tests", "ui_result.png"))
        win.btn_compare.setChecked(False)
        win.close()
        app.quit()

    QTimer.singleShot(2500, step1)
    QTimer.singleShot(3300, step2)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
