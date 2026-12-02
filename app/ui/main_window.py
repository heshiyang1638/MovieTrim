"""Main window."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFontMetrics, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox,
                               QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPushButton, QSlider, QSpinBox, QSplitter, QVBoxLayout,
                               QWidget)

from ..core.cutter import CutOptions, plan_crop
from ..core.detector import DetectOptions
from ..core.models import DetectResult, ImageInfo, Trim
from ..core.paths import app_dir
from ..core.probe import is_supported, probe
from . import theme
from .preview import PreviewWidget
from .widgets import ProgressLine
from .workers import BatchWorker, DetectWorker

SETTINGS_FILE = os.path.join(app_dir(), "settings.json")


@dataclass
class Entry:
    path: str
    info: ImageInfo
    result: DetectResult | None = None
    trim: Trim = field(default_factory=Trim)
    manual: bool = False
    state: str = "pending"          # pending | ready | done | skipped | failed
    message: str = ""
    row: "FileRow | None" = None
    item: QListWidgetItem | None = None


class FileRow(QWidget):
    """One line in the queue: thumbnail, name, size and detected trim."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("background: transparent;")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 10, 6)
        lay.setSpacing(10)

        self.thumb = QLabel()
        self.thumb.setFixedSize(84, 48)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb.setStyleSheet(
            f"background: {theme.CANVAS}; border: 1px solid {theme.BORDER}; border-radius: 6px;"
        )
        lay.addWidget(self.thumb)

        text = QVBoxLayout()
        text.setSpacing(3)
        text.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.title = QLabel()
        self.title.setStyleSheet(f"color: {theme.TEXT}; font-size: 12px;")
        self.badge = QLabel()
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setFixedHeight(16)
        top.addWidget(self.title, 1)
        top.addWidget(self.badge, 0)

        self.meta = QLabel()
        self.meta.setStyleSheet(f"color: {theme.TEXT_FAINT}; font-size: 11px;")

        text.addLayout(top)
        text.addWidget(self.meta)
        lay.addLayout(text, 1)

        self.set_name(name)
        self.set_state("pending", "等待检测")

    def set_name(self, name: str):
        metrics = QFontMetrics(self.title.font())
        self.title.setText(metrics.elidedText(name, Qt.TextElideMode.ElideMiddle, 190))
        self.title.setToolTip(name)

    def set_thumb(self, image: QImage | None):
        if image is None:
            return
        pix = QPixmap.fromImage(image.scaled(
            84, 48, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        self.thumb.setPixmap(pix)
        self.thumb.setText("")

    def set_meta(self, text: str):
        self.meta.setText(text)

    def set_state(self, state: str, text: str):
        colors = {
            "pending": (theme.TEXT_FAINT, "rgba(140,149,169,0.12)"),
            "ready": (theme.ACCENT, "rgba(91,140,255,0.16)"),
            "accent": (theme.ACCENT, "rgba(91,140,255,0.16)"),
            "ok": (theme.OK, "rgba(61,214,140,0.16)"),
            "muted": (theme.TEXT_DIM, "rgba(140,149,169,0.14)"),
            "done": (theme.OK, "rgba(61,214,140,0.16)"),
            "skipped": (theme.TEXT_DIM, "rgba(140,149,169,0.14)"),
            "failed": (theme.BAD, "rgba(255,107,107,0.16)"),
        }
        fg, bg = colors.get(state, colors["pending"])
        self.badge.setText(text)
        self.badge.setStyleSheet(
            f"color: {fg}; background: {bg}; border-radius: 4px;"
            f"padding: 0 6px; font-size: 10px; font-weight: 600;"
        )


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("电影截图去黑边 · Movie Trim")
        self.resize(1420, 880)
        self.setMinimumSize(1120, 720)
        self.setAcceptDrops(True)

        self.entries: dict[str, Entry] = {}
        self._generation = 0
        self._current: str | None = None
        self._options_dirty = False
        self._batch: BatchWorker | None = None
        self._retired: list[BatchWorker] = []
        self._last_out_dir = ""

        self.detect_opts = DetectOptions()
        self.detector = DetectWorker(DetectOptions())
        self.detector.start()
        self.detector.result.connect(self._on_detected)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(180)
        self._debounce.timeout.connect(self._redetect_all)

        self._build_ui()
        self._load_settings()
        self._update_stats()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(12)

        root.addWidget(self._build_header())

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)
        splitter.addWidget(self._build_queue_panel())
        splitter.addWidget(self._build_preview_panel())
        splitter.addWidget(self._build_settings_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([330, 760, 330])
        root.addWidget(splitter, 1)

        root.addWidget(self._build_footer())

        self._shortcuts = [
            QShortcut(QKeySequence.StandardKey.Open, self),
            QShortcut(QKeySequence("Ctrl+Shift+O"), self),
            QShortcut(QKeySequence("Space"), self),
            QShortcut(QKeySequence.StandardKey.Delete, self.list),
        ]
        self._shortcuts[0].activated.connect(self._pick_files)
        self._shortcuts[1].activated.connect(self._pick_folder)
        self._shortcuts[2].activated.connect(self._toggle_preview_mode)
        self._shortcuts[3].activated.connect(self._delete_selection)

    def _build_header(self) -> QWidget:
        head = QWidget()
        lay = QHBoxLayout(head)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("电影截图去黑边")
        title.setObjectName("Title")
        subtitle = QLabel("自动识别上下 / 左右黑边 · 批量裁剪 · 画质零损失")
        subtitle.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        lay.addLayout(title_box)
        lay.addStretch(1)

        self.btn_add = QPushButton("添加图片")
        self.btn_add.clicked.connect(self._pick_files)
        self.btn_folder = QPushButton("添加文件夹")
        self.btn_folder.clicked.connect(self._pick_folder)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.setObjectName("Ghost")
        self.btn_clear.clicked.connect(self._clear_all)
        lay.addWidget(self.btn_add)
        lay.addWidget(self.btn_folder)
        lay.addWidget(self.btn_clear)
        return head

    def _build_queue_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(430)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(10, 12, 10, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        label = QLabel("图片队列")
        label.setObjectName("SectionLabel")
        self.count_label = QLabel("0 张")
        self.count_label.setObjectName("Hint")
        head.addWidget(label)
        head.addStretch(1)
        head.addWidget(self.count_label)
        lay.addLayout(head)

        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setUniformItemSizes(True)
        self.list.setSpacing(1)
        self.list.itemSelectionChanged.connect(self._on_selection)
        lay.addWidget(self.list, 1)

        self.stats_label = QLabel("")
        self.stats_label.setObjectName("Hint")
        self.stats_label.setWordWrap(True)
        lay.addWidget(self.stats_label)
        return panel

    def _build_preview_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Panel")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        self.file_label = QLabel("未选择图片")
        self.file_label.setStyleSheet(f"color: {theme.TEXT}; font-size: 13px; font-weight: 600;")
        self.mode_badge = QLabel("")
        self.mode_badge.setObjectName("Hint")
        self.btn_compare = QPushButton("裁剪后预览")
        self.btn_compare.setObjectName("Ghost")
        self.btn_compare.setCheckable(True)
        self.btn_compare.setEnabled(False)
        self.btn_compare.toggled.connect(self._toggle_result)
        head.addWidget(self.file_label, 1)
        head.addWidget(self.mode_badge)
        head.addWidget(self.btn_compare)
        lay.addLayout(head)

        self.preview = PreviewWidget()
        self.preview.trimChanged.connect(self._on_trim_dragged)
        lay.addWidget(self.preview, 1)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.size_label = QLabel("—")
        self.size_label.setObjectName("Mono")
        foot.addWidget(self.size_label)
        foot.addStretch(1)

        self.spins: dict[str, QSpinBox] = {}
        for key, text in (("top", "上"), ("bottom", "下"), ("left", "左"), ("right", "右")):
            box_label = QLabel(text)
            box_label.setObjectName("Hint")
            spin = QSpinBox()
            spin.setRange(0, 20000)
            spin.setSuffix(" px")
            spin.setFixedWidth(84)
            spin.setEnabled(False)
            spin.valueChanged.connect(lambda v, k=key: self._on_spin_changed(k, v))
            foot.addWidget(box_label)
            foot.addWidget(spin)
            self.spins[key] = spin
        lay.addLayout(foot)
        return panel

    def _build_settings_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumWidth(310)
        panel.setMaximumWidth(360)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        lay.addWidget(self._section("检测设置"))

        row1 = QHBoxLayout()
        row1.addWidget(self._hint("检测范围"))
        row1.addStretch(1)
        self.edges_combo = QComboBox()
        self.edges_combo.addItem("上下 + 左右", "all")
        self.edges_combo.addItem("仅上下", "tb")
        self.edges_combo.addItem("仅左右", "lr")
        self.edges_combo.setFixedWidth(120)
        self.edges_combo.currentIndexChanged.connect(self._on_options_changed)
        row1.addWidget(self.edges_combo)
        lay.addLayout(row1)

        self.auto_threshold = QCheckBox("自动判断黑边阈值")
        self.auto_threshold.blockSignals(True)
        self.auto_threshold.setChecked(True)
        self.auto_threshold.blockSignals(False)
        self.auto_threshold.toggled.connect(self._on_auto_toggled)
        lay.addWidget(self.auto_threshold)

        slider_row = QHBoxLayout()
        self.threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self.threshold_slider.setRange(0, 64)
        self.threshold_slider.setValue(12)
        self.threshold_slider.setEnabled(False)
        self.threshold_slider.valueChanged.connect(self._on_threshold_changed)
        self.threshold_value = QLabel("自动")
        self.threshold_value.setObjectName("Mono")
        self.threshold_value.setFixedWidth(34)
        self.threshold_value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        slider_row.addWidget(self.threshold_slider, 1)
        slider_row.addWidget(self.threshold_value)
        lay.addLayout(slider_row)

        tip = QLabel("黑边发灰时调高；把画面当黑边裁掉了就调低。")
        tip.setObjectName("Hint")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        lay.addWidget(self._divider())
        lay.addWidget(self._section("裁剪模式"))

        self.mode_auto = self._mode_option("智能（推荐）")
        self.mode_lossless = self._mode_option("严格无损（MCU 对齐）")
        self.mode_exact = self._mode_option("精确重编码（零残留）")
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        for button in (self.mode_auto, self.mode_lossless, self.mode_exact):
            self.mode_group.addButton(button)
            lay.addWidget(button)
        self.mode_auto.setChecked(True)
        self.mode_group.buttonClicked.connect(self._on_mode_changed)

        self.mode_hint = QLabel()
        self.mode_hint.setObjectName("Hint")
        self.mode_hint.setWordWrap(True)
        lay.addWidget(self.mode_hint)

        lay.addWidget(self._divider())
        lay.addWidget(self._section("输出"))

        self.same_dir = QCheckBox("输出到原图所在目录")
        self.same_dir.setChecked(True)
        self.same_dir.toggled.connect(self._on_same_dir_toggled)
        lay.addWidget(self.same_dir)

        dir_row = QHBoxLayout()
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("选择输出目录")
        self.out_edit.setEnabled(False)
        self.btn_browse = QPushButton("…")
        self.btn_browse.setFixedWidth(34)
        self.btn_browse.setEnabled(False)
        self.btn_browse.clicked.connect(self._pick_out_dir)
        dir_row.addWidget(self.out_edit, 1)
        dir_row.addWidget(self.btn_browse)
        lay.addLayout(dir_row)

        suffix_row = QHBoxLayout()
        suffix_row.addWidget(self._hint("文件名后缀"))
        suffix_row.addStretch(1)
        self.suffix_edit = QLineEdit("_trimmed")
        self.suffix_edit.setFixedWidth(120)
        suffix_row.addWidget(self.suffix_edit)
        lay.addLayout(suffix_row)

        lay.addStretch(1)

        self.btn_start = QPushButton("开始处理")
        self.btn_start.setObjectName("Primary")
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self._start_batch)
        lay.addWidget(self.btn_start)

        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setObjectName("Danger")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self._cancel_batch)
        lay.addWidget(self.btn_cancel)

        self._update_mode_hint()
        return panel

    def _build_footer(self) -> QWidget:
        foot = QWidget()
        lay = QHBoxLayout(foot)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(12)

        self.progress = ProgressLine()
        self.progress.setMaximum(1)
        self.progress.setValue(0)
        self.progress.setMaximumWidth(320)

        self.status_label = QLabel("把图片拖进窗口，或点右上角添加")
        self.status_label.setObjectName("Hint")

        self.btn_open_out = QPushButton("打开输出目录")
        self.btn_open_out.setObjectName("Ghost")
        self.btn_open_out.setVisible(False)
        self.btn_open_out.clicked.connect(self._open_out_dir)

        lay.addWidget(self.progress)
        lay.addWidget(self.status_label, 1)
        lay.addWidget(self.btn_open_out)
        return foot

    def _section(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("SectionLabel")
        return label

    def _hint(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 12px;")
        return label

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("Divider")
        line.setFixedHeight(1)
        return line

    def _mode_option(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("ModeOption")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _set_badge(self, text: str, kind: str, tip: str = ""):
        palette = {
            "accent": (theme.ACCENT, "rgba(91,140,255,0.14)"),
            "ok": (theme.OK, "rgba(61,214,140,0.14)"),
            "muted": (theme.TEXT_DIM, "rgba(140,149,169,0.12)"),
        }
        fg, bg = palette.get(kind, palette["muted"])
        self.mode_badge.setText(text)
        self.mode_badge.setStyleSheet(
            f"QLabel#Pill {{ color: {fg}; background: {bg}; border-radius: 9px;"
            f" padding: 2px 9px; font-size: 11px; font-weight: 600; }}"
        )
        self.mode_badge.setToolTip(tip)

    # ------------------------------------------------------- import / probe
    def add_paths(self, paths: list[str]):
        collected: list[str] = []
        for path in paths:
            if os.path.isdir(path):
                for root, _dirs, files in os.walk(path):
                    for name in files:
                        full = os.path.join(root, name)
                        if is_supported(full):
                            collected.append(full)
            elif is_supported(path):
                collected.append(path)

        added = 0
        errors = 0
        for path in collected:
            key = os.path.normcase(os.path.abspath(path))
            if key in self.entries:
                continue
            try:
                info = probe(path)
            except Exception:
                errors += 1
                continue
            entry = Entry(path=path, info=info)
            self.entries[key] = entry
            self._add_row(entry)
            self.detector.submit(path, self._generation)
            added += 1

        if added:
            self._update_stats()
            self.btn_start.setEnabled(True)
            if self._current is None:
                self.list.setCurrentRow(0)
            if self.same_dir.isChecked():
                base = os.path.dirname(self.entries[list(self.entries)[0]].path)
                self._last_out_dir = base
        if errors:
            self.status_label.setText(f"有 {errors} 个文件无法识别，已跳过")

    def _add_row(self, entry: Entry):
        item = QListWidgetItem()
        item.setSizeHint(QSize(0, 62))
        self.list.addItem(item)
        row = FileRow(os.path.basename(entry.path))
        row.set_meta(f"{entry.info.width} × {entry.info.height} · {entry.info.fmt}")
        self.list.setItemWidget(item, row)
        entry.item = item
        entry.row = row
        item.setData(Qt.ItemDataRole.UserRole, os.path.normcase(os.path.abspath(entry.path)))

    def _entry_for_item(self, item: QListWidgetItem) -> Entry | None:
        key = item.data(Qt.ItemDataRole.UserRole)
        return self.entries.get(key)

    # ------------------------------------------------------------- detection
    def _on_detected(self, path: str, result, thumb, generation: int):
        if generation != self._generation:
            return
        key = os.path.normcase(os.path.abspath(path))
        entry = self.entries.get(key)
        if entry is None:
            return
        if thumb is not None and entry.row is not None:
            entry.row.set_thumb(thumb)
        if result is None:
            if entry.row is not None:
                entry.row.set_state("failed", "无法读取")
                entry.row.set_meta("文件损坏或格式不支持")
            entry.state = "failed"
            return

        entry.result = result
        if not entry.manual:
            entry.trim = result.trim
        self._refresh_entry_row(entry)

        if self._current == key:
            self._show_entry(entry)
        self._update_stats()

    def _refresh_entry_row(self, entry: Entry):
        if entry.row is None:
            return
        t = entry.trim
        info = entry.info
        if entry.state in ("done", "skipped", "failed"):
            return
        if entry.result is not None and entry.result.rejected:
            entry.row.set_state("skipped", "跳过")
            entry.row.set_meta("· ".join(entry.result.warnings)[:46] or "疑似黑场帧")
            entry.state = "skipped"
            return

        after_w = info.width - t.left - t.right
        after_h = info.height - t.top - t.bottom
        if t.is_zero():
            entry.row.set_state("skipped", "原图")
            entry.row.set_meta(f"{info.width} × {info.height} · 未检测到黑边")
            entry.state = "ready"
        else:
            plan = plan_crop(info, t, self._mode())
            text, kind = self._plan_tag(info, plan, t)
            entry.row.set_state(kind, text)
            entry.row.set_meta(f"{info.width}×{info.height} → {after_w}×{after_h}")
            entry.state = "ready"

    def _schedule_redetect(self):
        self._debounce.start()

    def _redetect_all(self):
        if not self._options_dirty:
            return
        self._options_dirty = False
        if not self.entries:
            return
        self.detector.drain()
        self._generation += 1
        # Re-detect everything, including frames already processed: otherwise a
        # threshold change would silently keep using the results of the old one.
        for entry in self.entries.values():
            if not entry.manual:
                entry.state = "pending"
            self.detector.submit(entry.path, self._generation)
        self.status_label.setText("正在重新检测…")

    # ------------------------------------------------------------ selection
    def _on_selection(self):
        items = self.list.selectedItems()
        if not items:
            return
        entry = self._entry_for_item(items[0])
        if entry is None:
            return
        self._current = os.path.normcase(os.path.abspath(entry.path))
        self._show_entry(entry)

    def _show_entry(self, entry: Entry):
        self.preview.set_image(entry.path)
        self.preview.set_trim(entry.trim)
        self.preview.set_ideal(None)
        self.file_label.setText(os.path.basename(entry.path))
        self.btn_compare.setEnabled(True)
        self._sync_spins(entry.trim)
        self._update_plan_labels(entry)

    def _update_plan_labels(self, entry: Entry):
        info, t = entry.info, entry.trim
        after_w = info.width - t.left - t.right
        after_h = info.height - t.top - t.bottom
        plan = plan_crop(info, t, self._mode())
        detail = (f"{info.sampling}, iMCU {info.mcux}×{info.mcuy}"
                  if info.fmt == "JPEG" else info.fmt)
        self.size_label.setText(
            f"{info.width}×{info.height}  →  {after_w}×{after_h}   ({detail})"
        )
        text, kind = self._plan_tag(info, plan, t)
        self._set_badge(text, kind, plan.note)

        if plan.mode == "lossless" and plan.residual.is_zero():
            self.preview.set_ideal(None)
        else:
            self.preview.set_ideal(plan.rect)

    def _plan_tag(self, info: ImageInfo, plan, trim: Trim) -> tuple[str, str]:
        """Badge text + colour. PNG/BMP/TIFF crops are pixel-lossless by nature,
        so calling them "精确裁剪" would wrongly suggest a quality loss."""
        if plan.mode == "none":
            return ("无需裁剪" if trim.is_zero() else "跳过", "muted")
        if plan.mode == "lossless":
            return "严格无损", "ok"
        if info.fmt in ("PNG", "BMP", "TIFF", "TIF"):
            return "像素无损", "ok"
        return "精确裁剪", "accent"

    def _sync_spins(self, trim: Trim):
        values = {"top": trim.top, "bottom": trim.bottom,
                  "left": trim.left, "right": trim.right}
        for key, spin in self.spins.items():
            spin.blockSignals(True)
            spin.setValue(values[key])
            spin.setEnabled(True)
            spin.blockSignals(False)

    def _on_trim_dragged(self, left: int, top: int, right: int, bottom: int):
        entry = self._current_entry()
        if entry is None:
            return
        entry.trim = Trim(left, top, right, bottom)
        entry.manual = True
        self._sync_spins(entry.trim)
        self._update_plan_labels(entry)
        self._refresh_entry_row(entry)

    def _on_spin_changed(self, key: str, value: int):
        entry = self._current_entry()
        if entry is None:
            return
        t = entry.trim
        entry.trim = Trim(
            value if key == "left" else t.left,
            value if key == "top" else t.top,
            value if key == "right" else t.right,
            value if key == "bottom" else t.bottom,
        ).clamped(entry.info.width, entry.info.height)
        entry.manual = True
        self.preview.set_trim(entry.trim)
        self._update_plan_labels(entry)
        self._refresh_entry_row(entry)

    def _current_entry(self) -> Entry | None:
        if self._current is None:
            return None
        return self.entries.get(self._current)

    def _toggle_result(self):
        on = self.btn_compare.isChecked()
        self.preview.set_result_mode(on)
        self.btn_compare.setText("对比原图" if on else "裁剪后预览")

    def _typing(self) -> bool:
        return isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox))

    def _toggle_preview_mode(self):
        if self._typing() or not self.btn_compare.isEnabled():
            return
        self.btn_compare.toggle()

    def _delete_selection(self):
        items = list(self.list.selectedItems())
        if not items or self._batch is not None or self._typing():
            return
        for item in items:
            entry = self._entry_for_item(item)
            if entry is not None:
                self.entries.pop(os.path.normcase(os.path.abspath(entry.path)), None)
            self.list.takeItem(self.list.row(item))
        self._current = None
        self.preview.clear()
        self.file_label.setText("未选择图片")
        self.size_label.setText("—")
        self.mode_badge.setText("")
        self.btn_compare.setChecked(False)
        self.btn_compare.setEnabled(False)
        self.btn_start.setEnabled(bool(self.entries))
        self._update_stats()

    # -------------------------------------------------------------- settings
    def _mode(self) -> str:
        if self.mode_lossless.isChecked():
            return "lossless"
        if self.mode_exact.isChecked():
            return "exact"
        return "auto"

    def _on_mode_changed(self):
        self._update_mode_hint()
        entry = self._current_entry()
        if entry is not None:
            self._update_plan_labels(entry)
        for entry in self.entries.values():
            self._refresh_entry_row(entry)

    def _update_mode_hint(self):
        mode = self._mode()
        if mode == "auto":
            text = ("能真无损就真无损；几何对不上时自动改用精确裁剪，"
                    "避免边缘留一条细黑边。日常用这个。")
        elif mode == "lossless":
            text = ("强制 jpegtran 无损裁剪，画质绝对零损失。"
                    "但只有裁切线正好落在 8/16 像素网格上才零残留，否则边缘会留 ≤15px 黑边。")
        else:
            text = ("按检测坐标精确裁剪，零残留。JPEG 会用原量化表重新编码，"
                    "亮度 PSNR 约 49dB，肉眼无差别。")
        self.mode_hint.setText(text)

    def threshold_slider_state(self, auto: bool):
        self.threshold_slider.setEnabled(not auto)
        self.threshold_value.setText("自动" if auto else str(self.threshold_slider.value()))

    def _on_auto_toggled(self, checked: bool):
        self.threshold_slider_state(checked)
        self._on_options_changed()

    def _on_threshold_changed(self, value: int):
        self.threshold_value.setText(str(value))
        if not self.auto_threshold.isChecked():
            self._on_options_changed()

    def _on_options_changed(self):
        self.detect_opts = DetectOptions(
            threshold=None if self.auto_threshold.isChecked() else self.threshold_slider.value(),
            edges=self.edges_combo.currentData() or "all",
        )
        self.detector.opts = self.detect_opts
        self._options_dirty = True
        self._debounce.start()

    def _on_same_dir_toggled(self, checked: bool):
        self.out_edit.setEnabled(not checked)
        self.btn_browse.setEnabled(not checked)

    def _pick_out_dir(self):
        start = self.out_edit.text() or self._default_out_dir()
        chosen = QFileDialog.getExistingDirectory(self, "选择输出目录", start)
        if chosen:
            self.out_edit.setText(chosen)

    def _default_out_dir(self) -> str:
        if self.entries:
            first = next(iter(self.entries.values()))
            return os.path.join(os.path.dirname(first.path), "trimmed")
        return app_dir()

    def _resolve_out_dir(self) -> str:
        if self.same_dir.isChecked():
            return ""      # per-file: handled by the worker via same folder
        return self.out_edit.text().strip() or self._default_out_dir()

    def _open_out_dir(self):
        target = self._last_out_dir
        if target and os.path.isdir(target):
            try:
                os.startfile(target)      # noqa: S606 - Windows shell open
            except Exception:
                pass

    # ---------------------------------------------------------------- batch
    def _start_batch(self):
        if self._batch is not None:
            return
        entries = [e for e in self.entries.values()
                   if e.manual or (e.result is not None and not e.result.rejected)]
        if not entries:
            QMessageBox.information(self, "没有可处理的图片", "先添加图片，等检测完成再开始。")
            return

        waiting = sum(1 for e in self.entries.values() if e.result is None and not e.manual)
        if waiting:
            self.status_label.setText(
                f"还有 {waiting} 张在检测，本次先处理已就绪的 {len(entries)} 张")

        whole_dir = self._resolve_out_dir()
        opts = CutOptions(mode=self._mode(), suffix=self.suffix_edit.text() or "_trimmed")

        # one worker per output directory so "same folder" keeps the layout
        if whole_dir:
            jobs = [(e.path, e.trim, e.info) for e in entries]
            targets = {whole_dir: jobs}
        else:
            targets = {}
            for entry in entries:
                targets.setdefault(os.path.dirname(entry.path), []).append(
                    (entry.path, entry.trim, entry.info))
        self._run_targets(targets, opts)

    def _run_targets(self, targets: dict[str, list], opts: CutOptions):
        self._pending_targets = list(targets.items())
        self._cut_opts = opts
        self._batch_total = sum(len(j) for j in targets.values())
        self._batch_done = 0
        self._batch_ok = self._batch_skipped = self._batch_failed = 0
        self.progress.setRange(0, max(1, self._batch_total))
        self.progress.setValue(0)
        self.btn_start.setEnabled(False)
        self.btn_cancel.setVisible(True)
        self.btn_cancel.setEnabled(True)
        self.btn_open_out.setVisible(False)
        self._set_busy(True)
        self._run_next_target()

    def _run_next_target(self):
        if not self._pending_targets:
            self._finish_batch()
            return
        out_dir, jobs = self._pending_targets.pop(0)
        self._last_out_dir = out_dir
        self._batch = BatchWorker(jobs, out_dir, self._cut_opts, self)
        self._batch.progress.connect(self._on_batch_progress)
        self._batch.item_done.connect(self._on_item_done)
        self._batch.done.connect(self._on_target_done)
        self._retired.append(self._batch)
        self._batch.finished.connect(lambda w=self._batch: self._release_worker(w))
        self._batch.start()

    def _release_worker(self, worker):
        # keep the QThread alive until it has really finished, then let go
        if worker in self._retired:
            self._retired.remove(worker)
        worker.deleteLater()

    def _on_target_done(self, ok: int, skipped: int, failed: int):
        self._batch_ok += ok
        self._batch_skipped += skipped
        self._batch_failed += failed
        self._batch = None
        self._run_next_target()

    def _on_batch_progress(self, done: int, total: int, name: str):
        self._batch_done += 1
        self.progress.setValue(min(self.progress.maximum(), self._batch_done))
        self.status_label.setText(f"正在处理 {name}")

    def _on_item_done(self, path: str, result):
        key = os.path.normcase(os.path.abspath(path))
        entry = self.entries.get(key)
        if entry is None:
            return
        if result.status == "done":
            entry.state = "done"
            if entry.row is not None:
                entry.row.set_state("done", "完成")
                entry.row.set_meta(f"{result.width_after}×{result.height_after} · 已输出")
        elif result.status == "skipped":
            entry.state = "skipped"
            if entry.row is not None:
                entry.row.set_state("skipped", "跳过")
                entry.row.set_meta(result.message or "无黑边")
        else:
            entry.state = "failed"
            if entry.row is not None:
                entry.row.set_state("failed", "失败")
                entry.row.set_meta(result.message[:60])

    def _finish_batch(self):
        self._batch = None
        self._set_busy(False)
        self.btn_cancel.setVisible(False)
        self.btn_start.setEnabled(True)
        # On cancel the bar must stop where it really stopped, not jump to 100 %.
        self.progress.setValue(min(self.progress.maximum(), self._batch_done))
        self.btn_open_out.setVisible(bool(self._last_out_dir))
        summary = (f"完成 {self._batch_ok} 张 · 跳过 {self._batch_skipped} 张"
                   f" · 失败 {self._batch_failed} 张")
        if self._batch_done < self._batch_total:
            summary = f"已取消（{self._batch_done}/{self._batch_total}）· " + summary
        self.status_label.setText(summary)
        self._update_stats()

    def _cancel_batch(self):
        if self._batch is not None:
            self._batch.cancel()
            self.btn_cancel.setEnabled(False)
            self.status_label.setText("正在取消，等待当前图片处理完…")

    def _set_busy(self, busy: bool):
        for widget in (self.btn_add, self.btn_folder, self.btn_clear, self.list):
            widget.setEnabled(not busy)

    # -------------------------------------------------------------- helpers
    def _pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择电影截图", self._last_out_dir or "",
            "图片 (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;所有文件 (*.*)")
        if files:
            self.add_paths(files)

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹", self._last_out_dir or "")
        if folder:
            self.add_paths([folder])

    def _clear_all(self):
        if self._batch is not None:
            return
        self.detector.drain()
        self._generation += 1
        self.entries.clear()
        self.list.clear()
        self._current = None
        self.preview.clear()
        self.file_label.setText("未选择图片")
        self.size_label.setText("—")
        self.mode_badge.setText("")
        self.btn_start.setEnabled(False)
        self.btn_compare.setEnabled(False)
        for spin in self.spins.values():
            spin.setEnabled(False)
            spin.blockSignals(True)
            spin.setValue(0)
            spin.blockSignals(False)
        self._update_stats()

    def _update_stats(self):
        total = len(self.entries)
        self.count_label.setText(f"{total} 张" if total else "0 张")
        trimmed = [e for e in self.entries.values() if not e.trim.is_zero()]
        if total and trimmed:
            saved = sum(
                (e.info.width * e.info.height) -
                ((e.info.width - e.trim.left - e.trim.right) *
                 (e.info.height - e.trim.top - e.trim.bottom))
                for e in trimmed
            )
            area = sum(e.info.width * e.info.height for e in self.entries.values())
            pct = saved / area * 100 if area else 0
            self.stats_label.setText(
                f"{len(trimmed)} 张需要裁剪 · 合计少掉 {pct:.0f}% 的像素")
        else:
            self.stats_label.setText("")

    # ------------------------------------------------------------- drag/drop
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.add_paths(paths)

    def closeEvent(self, event):
        self._save_settings()
        self.detector.stop()
        self.detector.wait(2000)
        if self._batch is not None:
            self._batch.cancel()
            # jpegtran can be mid-run; give it time, then stop waiting hard so
            # Qt never destroys a QThread that is still alive.
            if not self._batch.wait(5000):
                self._batch.terminate()
                self._batch.wait(1000)
        super().closeEvent(event)

    # -------------------------------------------------------------- settings
    def _load_settings(self):
        self.suffix_edit.setText("_trimmed")
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as fp:
                data = json.load(fp)
        except Exception:
            return
        mode = data.get("mode", "auto")
        {"lossless": self.mode_lossless, "exact": self.mode_exact}.get(
            mode, self.mode_auto).setChecked(True)
        self.same_dir.setChecked(bool(data.get("same_dir", True)))
        if data.get("out_dir"):
            self.out_edit.setText(data["out_dir"])
        self.suffix_edit.setText(data.get("suffix", "_trimmed"))
        self.out_edit.setEnabled(not self.same_dir.isChecked())
        self.btn_browse.setEnabled(not self.same_dir.isChecked())

    def _save_settings(self):
        data = {
            "mode": self._mode(),
            "same_dir": self.same_dir.isChecked(),
            "out_dir": self.out_edit.text(),
            "suffix": self.suffix_edit.text(),
        }
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False, indent=2)
        except Exception:
            pass
