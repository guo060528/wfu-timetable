"""主窗口右侧滑入的变动抽屉。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRect,
    Qt,
    Signal,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .theme import Palette
from .widgets import GlyphButton

TYPE_LABELS = {
    "added": ("新增", "TagAdded"),
    "removed": ("删除", "TagRemoved"),
    "modified": ("修改", "TagModified"),
}

WEEKDAY_CN = ("一", "二", "三", "四", "五", "六", "日")


class ChangeItem(QFrame):
    clicked = Signal(int)

    def __init__(
        self,
        record: dict[str, Any],
        palette: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ChangeItem")
        self._week: int | None = _as_int(record.get("week"))
        if self._week is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 9)
        layout.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(7)
        kind = str(record.get("type", "") or "")
        label, object_name = TYPE_LABELS.get(kind, ("变动", "TagModified"))
        tag = QLabel(label, self)
        tag.setObjectName(object_name)
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(tag, 0, Qt.AlignmentFlag.AlignTop)

        title = QLabel(str(record.get("title", "") or ""), self)
        title.setObjectName("ChangeText")
        title.setWordWrap(True)
        top.addWidget(title, 1)

        stamp = QLabel(_pretty_time(record.get("ts")), self)
        stamp.setObjectName("ChangeTime")
        stamp.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        top.addWidget(stamp, 0)

        text = QLabel(str(record.get("text", "") or ""), self)
        text.setObjectName("ChangeText")
        text.setWordWrap(True)
        text.setContentsMargins(0, 0, 0, 0)

        layout.addLayout(top)
        layout.addWidget(text)

        if self._week is not None:
            hint = QLabel(f"第 {self._week} 周 · 点击定位", self)
            hint.setObjectName("ChangeTime")
            layout.addWidget(hint)

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton and self._week is not None:
            self.clicked.emit(self._week)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class ChangeDrawer(QFrame):
    week_selected = Signal(int)

    def __init__(
        self,
        records: Iterable[dict[str, Any]] | None = None,
        palette: Palette | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Drawer")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedWidth(356)
        self._palette = palette
        self._records: list[dict[str, Any]] = []
        self._open = False
        self._animation: QPropertyAnimation | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(6)
        title = QLabel("变动记录", self)
        title.setObjectName("DrawerTitle")
        self._count = QLabel("", self)
        self._count.setObjectName("ChangeTime")
        close_button = GlyphButton("close", palette or _default_palette(), 28)
        close_button.set_backdrop("surface")
        close_button.setToolTip("关闭")
        close_button.clicked.connect(self.close_drawer)
        self._close_button = close_button
        header.addWidget(title)
        header.addWidget(self._count)
        header.addStretch(1)
        header.addWidget(close_button)
        layout.addLayout(header)

        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("DrawerScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list = QWidget(self._scroll)
        self._list_layout = QVBoxLayout(self._list)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(7)
        self._scroll.setWidget(self._list)
        self._scroll.viewport().setAutoFillBackground(False)
        self._list.setAutoFillBackground(False)
        layout.addWidget(self._scroll, 1)

        self.set_records(records or [])
        self.hide()

    # ---- data ------------------------------------------------------------

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._close_button.set_palette(palette)
        for index in range(self._list_layout.count()):
            widget = self._list_layout.itemAt(index).widget()
            if widget is not None:
                widget.style().unpolish(widget)
                widget.style().polish(widget)
        self.update()

    def set_records(self, records: Iterable[dict[str, Any]]) -> None:
        self._records = list(records)
        _clear_layout(self._list_layout)
        self._count.setText(f"最近 {len(self._records)} 条" if self._records else "")

        if not self._records:
            empty = QLabel("还没有变动记录", self._list)
            empty.setObjectName("DrawerEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(0, 40, 0, 40)
            self._list_layout.addWidget(empty)
            self._list_layout.addStretch(1)
            return

        for record in self._records[:50]:
            item = ChangeItem(record, self._palette or _default_palette(), self._list)
            item.clicked.connect(self._on_item_clicked)
            self._list_layout.addWidget(item)
        self._list_layout.addStretch(1)

    def _on_item_clicked(self, week: int) -> None:
        self.week_selected.emit(week)
        self.close_drawer()

    # ---- animation -------------------------------------------------------

    @property
    def is_open(self) -> bool:
        return self._open

    def _target_pos(self, opened: bool) -> QPoint:
        parent = self.parentWidget()
        if parent is None:
            return QPoint(0, 0)
        top = 10
        height = max(200, parent.height() - 20)
        self.resize(self.width(), height)
        if opened:
            return QPoint(parent.width() - self.width() - 10, top)
        return QPoint(parent.width() + 4, top)

    def open_drawer(self) -> None:
        self._open = True
        self.show()
        self.raise_()
        self._animate(self._target_pos(True))

    def close_drawer(self) -> None:
        self._open = False
        self._animate(self._target_pos(False))

    def _animate(self, target: QPoint) -> None:
        if self._animation is not None:
            self._animation.stop()
        self._animation = QPropertyAnimation(self, b"pos", self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.setStartValue(self.pos())
        self._animation.setEndValue(target)
        if not self._open:
            self._animation.finished.connect(self._hide_if_closed)
        self._animation.start()

    def _hide_if_closed(self) -> None:
        if not self._open:
            self.hide()

    def reposition(self) -> None:
        if self._open:
            self.resize(self.width(), max(200, (self.parentWidget().height() if self.parentWidget() else 300) - 20))
            self.move(self._target_pos(True))


def _pretty_time(value: Any) -> str:
    text = str(value or "")
    if not text:
        return ""
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return text[5:16].replace("T", " ")
    now = datetime.now(stamp.tzinfo) if stamp.tzinfo else datetime.now()
    if stamp.date() == now.date():
        return f"今天 {stamp:%H:%M}"
    return f"{stamp:%m-%d %H:%M}"


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _clear_layout(layout: QVBoxLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()


def _default_palette() -> Palette:
    from .theme import LIGHT

    return LIGHT