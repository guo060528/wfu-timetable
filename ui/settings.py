"""设置对话框：修改即写 config.json 并通知外层即时生效。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import paths
from config import Config

from .theme import Palette, SHADOW_MARGIN, build_qss, resolve_theme
from .widgets import DragArea, GlyphButton

INTERVALS = (
    (30, "30 分钟"),
    (60, "1 小时"),
    (180, "3 小时"),
    (360, "6 小时"),
)
THEMES = (("auto", "跟随系统"), ("light", "亮色"), ("dark", "暗色"))


class ThemedComboBox(QComboBox):
    """自绘下拉箭头，避免 QSS 去掉原生箭头后没有提示。"""

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def paintEvent(self, event) -> None:  # noqa: ANN001
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(self._palette.text_muted), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        cx = self.width() - 14
        cy = self.height() / 2
        p.drawLine(QPointF(cx - 3.5, cy - 1.8), QPointF(cx, cy + 1.8))
        p.drawLine(QPointF(cx, cy + 1.8), QPointF(cx + 3.5, cy - 1.8))
        p.end()


class SettingsDialog(QDialog):
    changed = Signal(str)

    def __init__(
        self,
        config: Config,
        palette: Palette | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._palette = palette or resolve_theme("auto")
        self._loading = True

        self.setWindowTitle("设置")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedWidth(500 + SHADOW_MARGIN * 2)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN)
        outer.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("SettingsCard")
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 90 if self._palette.name == "dark" else 46))
        self._card.setGraphicsEffect(shadow)
        self._shadow = shadow
        outer.addWidget(self._card)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(22, 16, 22, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("设置", self._card)
        title.setObjectName("DialogTitle")
        drag = DragArea(self._card)
        drag_layout = QHBoxLayout(drag)
        drag_layout.setContentsMargins(0, 0, 0, 0)
        drag_layout.addWidget(title)
        close_button = GlyphButton("close", self._palette, 28, self._card)
        close_button.set_backdrop("surface")
        close_button.setToolTip("关闭")
        close_button.clicked.connect(self.accept)
        self._close_button = close_button
        header.addWidget(drag, 1)
        header.addWidget(close_button)
        layout.addLayout(header)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(1, 1)

        # 刷新间隔
        self._interval = ThemedComboBox(self._palette, self._card)
        for minutes, label in INTERVALS:
            self._interval.addItem(label, minutes)
        current_interval = int(config.get("refresh_interval_minutes", 60) or 60)
        if self._interval.findData(current_interval) < 0:
            self._interval.addItem(f"{current_interval} 分钟", current_interval)
        self._interval.setCurrentIndex(self._interval.findData(current_interval))
        grid.addWidget(_label("刷新间隔"), 0, 0)
        grid.addWidget(self._interval, 0, 1)

        # 主题
        self._theme = ThemedComboBox(self._palette, self._card)
        for value, label in THEMES:
            self._theme.addItem(label, value)
        theme_value = str(config.get("theme", "auto") or "auto")
        self._theme.setCurrentIndex(max(0, self._theme.findData(theme_value)))
        grid.addWidget(_label("主题"), 1, 0)
        grid.addWidget(self._theme, 1, 1)

        # 开机自启
        self._autostart = QCheckBox("登录 Windows 后自动启动", self._card)
        self._autostart.setChecked(bool(config.get("autostart", False)))
        grid.addWidget(_label("开机自启"), 2, 0)
        grid.addWidget(self._autostart, 2, 1)

        # 上课提醒
        reminder_row = QHBoxLayout()
        reminder_row.setSpacing(8)
        self._reminder = QCheckBox("上课前提醒", self._card)
        self._reminder.setChecked(bool(config.get("reminder_enabled", False)))
        self._reminder_minutes = QSpinBox(self._card)
        self._reminder_minutes.setRange(1, 120)
        self._reminder_minutes.setSuffix(" 分钟")
        self._reminder_minutes.setValue(int(config.get("reminder_minutes", 10) or 10))
        self._reminder_minutes.setEnabled(self._reminder.isChecked())
        reminder_row.addWidget(self._reminder)
        reminder_row.addWidget(self._reminder_minutes)
        reminder_row.addStretch(1)
        grid.addWidget(_label("上课提醒"), 3, 0)
        grid.addLayout(reminder_row, 3, 1)

        # 代理
        proxy_row = QHBoxLayout()
        proxy_row.setSpacing(8)
        self._proxy = QCheckBox("使用代理", self._card)
        self._proxy.setChecked(bool(config.get("use_proxy", False)))
        self._proxy_url = QLineEdit(str(config.get("proxy_url", "") or ""), self._card)
        self._proxy_url.setPlaceholderText("http://127.0.0.1:10808")
        self._proxy_url.setEnabled(self._proxy.isChecked())
        proxy_row.addWidget(self._proxy)
        proxy_row.addWidget(self._proxy_url, 1)
        grid.addWidget(_label("代理"), 4, 0)
        grid.addLayout(proxy_row, 4, 1)

        # 数据目录
        data_row = QHBoxLayout()
        data_row.setSpacing(8)
        data_dir = QLabel(str(paths.DATA_DIR), self._card)
        data_dir.setObjectName("SectionLabel")
        metrics = QFontMetrics(data_dir.font())
        data_dir.setText(
            metrics.elidedText(str(paths.DATA_DIR), Qt.TextElideMode.ElideMiddle, 260)
        )
        data_dir.setToolTip(str(paths.DATA_DIR))
        open_button = QPushButton("打开数据目录", self._card)
        open_button.setObjectName("LinkButton")
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(self._open_data_dir)
        data_row.addWidget(data_dir, 1)
        data_row.addWidget(open_button)
        grid.addWidget(_label("数据"), 5, 0)
        grid.addLayout(data_row, 5, 1)

        layout.addLayout(grid)

        footer = QHBoxLayout()
        self._status = QLabel("修改会立即保存并生效", self._card)
        self._status.setObjectName("SectionLabel")
        done = QPushButton("完成", self._card)
        done.setObjectName("PopupPrimary")
        done.setCursor(Qt.CursorShape.PointingHandCursor)
        done.clicked.connect(self.accept)
        footer.addWidget(self._status)
        footer.addStretch(1)
        footer.addWidget(done)
        layout.addLayout(footer)

        self.setStyleSheet(build_qss(self._palette))
        self._loading = False

        self._interval.currentIndexChanged.connect(lambda _: self._save("interval"))
        self._theme.currentIndexChanged.connect(lambda _: self._save("theme"))
        self._autostart.toggled.connect(lambda _: self._save("autostart"))
        self._reminder.toggled.connect(self._on_reminder_toggled)
        self._reminder_minutes.valueChanged.connect(lambda _: self._save("reminder"))
        self._proxy.toggled.connect(self._on_proxy_toggled)
        self._proxy_url.editingFinished.connect(lambda: self._save("proxy"))
        self.adjustSize()

    # ---- behavior --------------------------------------------------------

    def _on_reminder_toggled(self, checked: bool) -> None:
        self._reminder_minutes.setEnabled(checked)
        self._save("reminder")

    def _on_proxy_toggled(self, checked: bool) -> None:
        self._proxy_url.setEnabled(checked)
        self._save("proxy")

    def _save(self, key: str) -> None:
        if self._loading:
            return
        self._config.set("refresh_interval_minutes", int(self._interval.currentData()))
        self._config.set("theme", str(self._theme.currentData()))
        self._config.set("autostart", self._autostart.isChecked())
        self._config.set("reminder_enabled", self._reminder.isChecked())
        self._config.set("reminder_minutes", int(self._reminder_minutes.value()))
        self._config.set("use_proxy", self._proxy.isChecked())
        self._config.set("proxy_url", self._proxy_url.text().strip())
        try:
            self._config.save()
        except OSError:
            self._status.setText("保存失败，请检查 config.json 是否可写")
            return
        self._status.setText("已保存")
        self.changed.emit(key)

    def _open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(paths.DATA_DIR))))

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.setStyleSheet(build_qss(palette))
        self._close_button.set_palette(palette)
        self._interval.set_palette(palette)
        self._theme.set_palette(palette)
        self._shadow.setColor(
            QColor(0, 0, 0, 90 if palette.name == "dark" else 46)
        )
        self.update()


def _label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("SectionLabel")
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return label