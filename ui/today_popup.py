"""托盘左键弹出的“今日课程”浮窗。"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from PySide6.QtCore import QPoint, QRect, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from parser import WEEKDAY_CN, ScheduleData

from reminder import lesson_state, lessons_on, next_lesson, next_lesson_sentence
from .theme import Palette, build_qss, resolve_theme


class LessonRow(QFrame):
    def __init__(self, instance: Any, now: datetime, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("LessonRow")
        state = lesson_state(instance, now)
        self.setProperty("state", state)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 7, 2, 7)
        layout.setSpacing(10)

        time_box = QLabel(
            f"{getattr(instance, 'start_time', '')}\n{getattr(instance, 'end_time', '')}",
            self,
        )
        time_box.setObjectName("LessonTime")
        time_box.setFixedWidth(48)
        time_box.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(2)
        title = QLabel(str(getattr(instance, "title", "") or "未命名课程"), self)
        title.setObjectName("LessonTitle")
        content.addWidget(title)

        bits: list[str] = []
        room = str(getattr(instance, "room", "") or "").strip()
        teacher = str(getattr(instance, "teacher", "") or "").strip()
        if room:
            bits.append(room)
        if teacher:
            bits.append(teacher)
        meta_text = "　·　".join(bits) if bits else f"第 {getattr(instance, 'start_period', '')}-{getattr(instance, 'end_period', '')} 节"
        meta = QLabel(meta_text, self)
        meta.setObjectName("LessonMeta")
        content.addWidget(meta)

        layout.addWidget(time_box)
        layout.addLayout(content, 1)

        if state == "ongoing":
            badge = QLabel("进行中", self)
            badge.setObjectName("StatusOngoing")
        elif state == "done":
            badge = QLabel("已结束", self)
            badge.setObjectName("StatusDone")
        else:
            badge = None
        if badge is not None:
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)


class TodayPopup(QWidget):
    open_schedule = Signal()
    refresh_requested = Signal()
    open_settings = Signal()

    WIDTH = 372
    MARGIN = 14

    def __init__(
        self,
        data: ScheduleData | None = None,
        palette: Palette | None = None,
        now: datetime | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(self.WIDTH + self.MARGIN * 2)
        self._data = data
        self._palette = palette or resolve_theme("auto")
        self._fixed_now = now

        outer = QVBoxLayout(self)
        outer.setContentsMargins(self.MARGIN, self.MARGIN, self.MARGIN, self.MARGIN)
        outer.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("PopupCard")
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 5)
        shadow.setColor(_shadow_color(self._palette))
        self._card.setGraphicsEffect(shadow)
        self._shadow = shadow
        outer.addWidget(self._card)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        self._date_label = QLabel("", self._card)
        self._date_label.setObjectName("PopupDate")
        self._week_label = QLabel("", self._card)
        self._week_label.setObjectName("PopupWeek")
        header.addWidget(self._date_label)
        header.addStretch(1)
        header.addWidget(self._week_label)
        layout.addLayout(header)

        self._scroll = QScrollArea(self._card)
        self._scroll.setObjectName("PopupScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setMaximumHeight(340)
        self._list = QWidget(self._scroll)
        self._list_layout = QVBoxLayout(self._list)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(2)
        self._scroll.setWidget(self._list)
        self._scroll.viewport().setAutoFillBackground(False)
        self._list.setAutoFillBackground(False)
        layout.addWidget(self._scroll)

        self._next_label = QLabel("", self._card)
        self._next_label.setObjectName("NextLesson")
        self._next_label.setWordWrap(True)
        layout.addWidget(self._next_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        primary = QPushButton("打开课表", self._card)
        primary.setObjectName("PopupPrimary")
        primary.setCursor(Qt.CursorShape.PointingHandCursor)
        primary.clicked.connect(self._on_schedule)
        refresh = QPushButton("刷新", self._card)
        refresh.setObjectName("PopupGhost")
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.clicked.connect(self._on_refresh)
        settings = QPushButton("设置", self._card)
        settings.setObjectName("PopupGhost")
        settings.setCursor(Qt.CursorShape.PointingHandCursor)
        settings.clicked.connect(self._on_settings)
        buttons.addWidget(primary)
        buttons.addStretch(1)
        buttons.addWidget(refresh)
        buttons.addWidget(settings)
        layout.addLayout(buttons)

        self.setStyleSheet(build_qss(self._palette))
        self._timer = QTimer(self)
        self._timer.setInterval(30_000)
        self._timer.timeout.connect(self._on_tick)
        self._refresh_content()

    # ---- state -----------------------------------------------------------

    def _now(self) -> datetime:
        return self._fixed_now or datetime.now()

    def set_data(self, data: ScheduleData | None) -> None:
        self._data = data
        self._refresh_content()

    def set_now(self, now: datetime | None) -> None:
        self._fixed_now = now
        self._refresh_content()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.setStyleSheet(build_qss(palette))
        self._shadow.setColor(_shadow_color(palette))
        self._refresh_content()

    def _on_tick(self) -> None:
        if self._fixed_now is None and self.isVisible():
            self._refresh_content()

    def _current_week(self) -> int | None:
        if self._data is None:
            return None
        return self._data.week_info.current_week(self._now().date())

    def _today_lessons(self) -> list[Any]:
        if self._data is None:
            return []
        return lessons_on(self._data.instances, self._now().date())

    def _refresh_content(self) -> None:
        now = self._now()
        week = self._current_week()
        weekday = WEEKDAY_CN.get(now.isoweekday(), "")
        self._date_label.setText(f"{now.month} 月 {now.day} 日　{weekday}")
        lessons = self._today_lessons()
        if week is None:
            self._week_label.setText("")
        else:
            self._week_label.setText(f"第 {week} 周 · {len(lessons)} 节课")

        _clear_layout(self._list_layout)
        if not lessons:
            empty = QLabel("今天没课 🎉", self._list)
            empty.setObjectName("PopupEmpty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(0, 26, 0, 26)
            self._list_layout.addWidget(empty)
            self._scroll.setMaximumHeight(96)
        else:
            for index, item in enumerate(lessons):
                if index:
                    line = QFrame(self._list)
                    line.setFixedHeight(1)
                    line.setStyleSheet(
                        f"background: {self._palette.grid_line}; border: none;"
                    )
                    self._list_layout.addWidget(line)
                self._list_layout.addWidget(LessonRow(item, now, self._list))
            self._list_layout.addStretch(1)
            height = 54 * len(lessons) + 8 * max(0, len(lessons) - 1)
            self._scroll.setMaximumHeight(min(340, max(96, height)))

        upcoming = next_lesson(
            [
                item
                for item in (self._data.instances if self._data else [])
                if item.date == now.date()
            ],
            now,
        )
        if upcoming is not None:
            self._next_label.setText(next_lesson_sentence(upcoming, now))
            self._next_label.show()
        elif lessons:
            self._next_label.setText("今天的课都结束了，好好休息")
            self._next_label.show()
        else:
            self._next_label.hide()

        self.adjustSize()

    # ---- interaction -----------------------------------------------------

    def _on_schedule(self) -> None:
        self.hide()
        self.open_schedule.emit()

    def _on_refresh(self) -> None:
        self.hide()
        self.refresh_requested.emit()

    def _on_settings(self) -> None:
        self.hide()
        self.open_settings.emit()

    def showEvent(self, event) -> None:  # noqa: ANN001
        self._refresh_content()
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: ANN001
        self._timer.stop()
        super().hideEvent(event)

    def show_near(self, anchor: QRect | None) -> None:
        """把浮窗贴在托盘图标旁边，并避开任务栏和屏幕边缘。"""
        self._refresh_content()
        self.adjustSize()
        screen = None
        if anchor is not None and anchor.isValid():
            screen = QGuiApplication.screenAt(anchor.center())
        screen = screen or QGuiApplication.primaryScreen()
        if screen is None:
            self.show()
            return
        area = screen.availableGeometry()
        width, height = self.width(), self.height()
        gap = 10
        margin = 8

        if anchor is not None and anchor.isValid():
            x = anchor.center().x() - width // 2
            above = anchor.top() - height - gap
            below = anchor.bottom() + gap
            if above >= area.top() + margin:
                y = above
            elif below + height <= area.bottom() - margin:
                y = below
            else:
                y = area.bottom() - height - margin
        else:
            x = area.right() - width - margin
            y = area.bottom() - height - margin

        x = max(area.left() + margin, min(x, area.right() - width - margin + 1))
        y = max(area.top() + margin, min(y, area.bottom() - height - margin + 1))
        self.move(QPoint(x, y))
        self.show()
        self.raise_()


def _clear_layout(layout: QVBoxLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()


def _shadow_color(palette: Palette):  # noqa: ANN201
    from PySide6.QtGui import QColor

    if palette.name == "dark":
        return QColor(0, 0, 0, 150)
    return QColor(31, 36, 48, 46)