"""无边框主窗口：自绘标题栏、顶部周切换条、自绘课表网格。"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from datetime import datetime

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QCursor, QFont, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import paths
from exporter import read_recent_changes
from parser import ScheduleData

from .changes_drawer import ChangeDrawer
from .grid import TimetableGrid
from .theme import (
    SHADOW_MARGIN,
    WINDOW_RADIUS,
    Palette,
    build_qss,
    resolve_theme,
)
from .widgets import (
    Banner,
    GlyphButton,
    TitleBar,
    make_app_icon,
    prepare_rounded_menu,
)

WM_NCHITTEST = 0x0084
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17


class MainWindow(QWidget):
    refresh_requested = Signal()
    login_requested = Signal()
    settings_requested = Signal()
    week_changed = Signal(int)

    def __init__(
        self,
        data: ScheduleData | None = None,
        palette: Palette | None = None,
        week: int | None = None,
        now: datetime | None = None,
        close_to_tray: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette or resolve_theme("auto")
        self._data: ScheduleData | None = None
        self._week: int | None = None
        self._close_to_tray = close_to_tray
        self._fade_out: QPropertyAnimation | None = None
        self._fade_in: QPropertyAnimation | None = None

        self.setWindowTitle("课程表")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(860, 560)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowIcon(make_app_icon(self._palette))

        self._shell = QFrame(self)
        self._shell.setObjectName("Shell")
        self._shadow = QGraphicsDropShadowEffect(self._shell)
        self._shadow.setBlurRadius(30)
        self._shadow.setOffset(0, 5)
        self._shadow.setColor(QColor(31, 36, 48, 38))
        self._shell.setGraphicsEffect(self._shadow)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN)
        outer.setSpacing(0)
        outer.addWidget(self._shell)

        shell_layout = QVBoxLayout(self._shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        self._min_button = GlyphButton("min", self._palette, 30)
        self._min_button.setToolTip("最小化")
        self._min_button.clicked.connect(self.showMinimized)
        self._close_button = GlyphButton("close", self._palette, 30)
        self._close_button.setToolTip("关闭")
        self._close_button.clicked.connect(self.close)

        self._title_bar = TitleBar(
            self._palette, self._min_button, self._close_button, self._shell
        )
        shell_layout.addWidget(self._title_bar)
        shell_layout.addWidget(self._build_top_bar())

        self._progress = QProgressBar(self._shell)
        self._progress.setObjectName("RefreshProgress")
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(3)
        self._progress.hide()
        shell_layout.addWidget(self._progress)

        self._banner_wrap = QWidget(self._shell)
        banner_layout = QVBoxLayout(self._banner_wrap)
        banner_layout.setContentsMargins(28, 0, 28, 8)
        banner_layout.setSpacing(0)
        self._banner = Banner(self._banner_wrap)
        self._banner.clicked.connect(self._on_banner_clicked)
        banner_layout.addWidget(self._banner)
        self._banner_wrap.hide()
        shell_layout.addWidget(self._banner_wrap)
        self._banner_kind = ""

        shell_layout.addWidget(self._build_grid_area(), 1)

        self._drawer = ChangeDrawer(palette=self._palette, parent=self._shell)
        self._drawer.week_selected.connect(self._on_drawer_week)
        self._drawer.hide()

        self._week_menu = QMenu(self)
        prepare_rounded_menu(self._week_menu)
        self._week_menu.setStyleSheet(build_qss(self._palette))
        self._week_menu_hidden_at = 0.0
        self._week_menu.aboutToShow.connect(self._on_week_menu_shown)
        self._week_menu.aboutToHide.connect(self._on_week_menu_hidden)
        self._wheel_accumulator = 0
        self.setStyleSheet(build_qss(self._palette))

        self.grid.set_now(now)
        if data is not None:
            self.set_data(data, week=week)

    # ---- construction ----------------------------------------------------

    def _build_top_bar(self) -> QWidget:
        bar = QWidget(self._shell)
        bar.setObjectName("TopBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(28, 4, 28, 12)
        layout.setSpacing(12)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(0)
        self._week_title = QPushButton("第 -- 周", bar)
        self._week_title.setObjectName("WeekTitle")
        self._week_title.setCursor(Qt.CursorShape.PointingHandCursor)
        self._week_title.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._week_title.setToolTip("点击选择周次，滚轮切换")
        self._week_title.clicked.connect(self._show_week_menu)
        self._week_chevron = GlyphButton("down", self._palette, 26, bar)
        self._week_chevron.clicked.connect(self._show_week_menu)
        week_row = QHBoxLayout()
        week_row.setContentsMargins(0, 0, 0, 0)
        week_row.setSpacing(1)
        week_row.addWidget(self._week_title)
        week_row.addWidget(self._week_chevron)
        week_row.addStretch(1)
        self._week_range = QLabel("", bar)
        self._week_range.setObjectName("WeekRange")
        left.addLayout(week_row)
        left.addWidget(self._week_range)
        layout.addLayout(left)

        layout.addStretch(1)

        right = QHBoxLayout()
        right.setSpacing(8)
        self._changes_button = QPushButton("变动记录", bar)
        self._changes_button.setObjectName("ToolButton")
        self._changes_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._changes_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._changes_button.clicked.connect(lambda: self.open_changes())
        self._last_updated = QLabel("尚未刷新", bar)
        self._last_updated.setObjectName("LastUpdated")
        self._refresh_button = GlyphButton("refresh", self._palette, 34)
        self._refresh_button.setToolTip("立即刷新")
        self._refresh_button.clicked.connect(self.refresh_requested.emit)
        right.addWidget(self._changes_button)
        right.addWidget(self._last_updated)
        right.addWidget(self._refresh_button)
        layout.addLayout(right)

        return bar

    def _build_grid_area(self) -> QWidget:
        area = QWidget(self._shell)
        layout = QVBoxLayout(area)
        layout.setContentsMargins(18, 0, 18, 18)
        layout.setSpacing(0)
        self.grid = TimetableGrid(palette=self._palette, parent=area)
        layout.addWidget(self.grid)
        return area

    # ---- data / week -----------------------------------------------------

    @property
    def week(self) -> int | None:
        return self._week

    @property
    def palette(self) -> Palette:
        return self._palette

    def set_data(self, data: ScheduleData, week: int | None = None) -> None:
        self._data = data
        self._rebuild_week_menu()
        if week is None:
            week = data.week_info.current_week()
        if week is None and data.week_info.weeks:
            week = data.week_info.weeks[0].value
        self.grid.set_data(data)
        self.set_week(week, animate=False)

    def set_week(self, week: int | None, animate: bool = True) -> None:
        if week is None:
            return
        values = [item.value for item in self._data.week_info.weeks] if self._data else []
        if values:
            week = min(max(int(week), min(values)), max(values))
        if week == self._week:
            self._apply_week(week)
            return
        if not animate or not self.isVisible():
            self._apply_week(week)
            return
        self._animate_week(week)

    def _apply_week(self, week: int) -> None:
        self._week = week
        self.grid.set_week(week)
        self._update_week_labels()
        self._sync_week_actions()
        self.week_changed.emit(week)

    def _animate_week(self, week: int) -> None:
        if self._fade_out is not None:
            self._fade_out.stop()
        if self._fade_in is not None:
            self._fade_in.stop()
        self._pending_week = week

        self._fade_out = QPropertyAnimation(self.grid, b"paintOpacity", self)
        self._fade_out.setDuration(70)
        self._fade_out.setStartValue(self.grid.property("paintOpacity"))
        self._fade_out.setEndValue(0.25)
        self._fade_out.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_out.finished.connect(self._finish_week_fade_out)
        self._fade_out.start()

    def _finish_week_fade_out(self) -> None:
        self._apply_week(getattr(self, "_pending_week", self._week))
        self._fade_in = QPropertyAnimation(self.grid, b"paintOpacity", self)
        self._fade_in.setDuration(130)
        self._fade_in.setStartValue(0.25)
        self._fade_in.setEndValue(1.0)
        self._fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_in.start()

    def change_week(self, delta: int) -> None:
        if self._week is None:
            return
        self.set_week(self._week + delta)

    def go_current_week(self) -> None:
        if self._data is None:
            return
        week = self._data.week_info.current_week()
        if week is None:
            return
        self.set_week(week)

    def _rebuild_week_menu(self) -> None:
        self._week_menu.clear()
        self._week_actions = {}
        if self._data is None:
            return
        current = self._data.week_info.current_week()
        self._current_week_action = self._week_menu.addAction("回到本周")
        self._current_week_action.triggered.connect(self.go_current_week)
        self._week_menu.addSeparator()
        for item in self._data.week_info.weeks:
            label = f"第 {item.value} 周"
            if item.value == current:
                label += "　·　本周"
            action = self._week_menu.addAction(label)
            action.setCheckable(True)
            action.triggered.connect(
                lambda checked=False, value=item.value: self.set_week(value)
            )
            self._week_actions[item.value] = action

    def _sync_week_actions(self) -> None:
        for value, action in getattr(self, "_week_actions", {}).items():
            action.setChecked(value == self._week)
        current_action = getattr(self, "_current_week_action", None)
        if current_action is not None:
            current = (
                self._data.week_info.current_week() if self._data is not None else None
            )
            current_action.setEnabled(current is not None and self._week != current)

    def _show_week_menu(self) -> None:
        if self._data is None:
            return
        now = time.monotonic()
        if self._week_menu.isVisible():
            # 菜单已展开：再点一次只收起，避免 hide 后又被 clicked 重新弹出
            self._week_menu.hide()
            self._week_menu_hidden_at = now
            return
        # 点击外部收起菜单时，这次点击可能继续落到按钮上；短暂忽略以免闪烁重开
        if now - self._week_menu_hidden_at < 0.30:
            return
        self._sync_week_actions()
        point = self._week_title.mapToGlobal(
            QPoint(0, self._week_title.height() + 6)
        )
        self._week_menu.popup(point)

    def _on_week_menu_shown(self) -> None:
        self._week_chevron.set_expanded(True)

    def _on_week_menu_hidden(self) -> None:
        self._week_menu_hidden_at = time.monotonic()
        self._week_chevron.set_expanded(False)

    def _update_week_labels(self) -> None:
        if self._data is None or self._week is None:
            self._week_title.setText("第 -- 周")
            self._week_range.setText("")
            return
        self._week_title.setText(f"第 {self._week} 周")
        info = self._data.week_info.by_value().get(self._week)
        if info is not None:
            text = f"{info.start:%m-%d} ~ {info.end:%m-%d}"
            if self._data.term:
                text += f"　·　{self._data.term}"
            self._week_range.setText(text)
        else:
            self._week_range.setText("")

    # ---- state -----------------------------------------------------------

    def set_now(self, now: datetime | None) -> None:
        self.grid.set_now(now)

    def set_last_updated(self, when: datetime | None) -> None:
        if when is None:
            self._last_updated.setText("尚未刷新")
            return
        today = datetime.now().date()
        if when.date() == today:
            self._last_updated.setText(f"上次更新：{when:%H:%M}")
        else:
            self._last_updated.setText(f"上次更新：{when:%m-%d %H:%M}")

    def set_busy(self, busy: bool) -> None:
        self._refresh_button.set_busy(busy)
        self._refresh_button.setEnabled(not busy)
        self._progress.setVisible(busy)
        if busy:
            self._last_updated.setText("正在刷新…")

    # ---- banner / changes ------------------------------------------------

    def set_banner(self, kind: str, text: str | None = None) -> None:
        defaults = {
            "auth": "登录已失效，点击重新登录",
            "network": "网络异常，显示的是上次的数据",
        }
        self._banner_kind = kind
        self._banner.set_message(kind, text or defaults.get(kind, ""))
        self._banner_wrap.show()

    def clear_banner(self) -> None:
        self._banner_kind = ""
        self._banner.hide()
        self._banner_wrap.hide()

    def _on_banner_clicked(self) -> None:
        if self._banner_kind == "auth":
            self.login_requested.emit()
        else:
            self.refresh_requested.emit()

    def set_changes(self, changes: dict[str, str] | None) -> None:
        self.grid.set_changed(changes or {})

    def set_change_records(self, records: list[dict]) -> None:
        self._drawer.set_records(records)

    def open_changes(self, records: list[dict] | None = None) -> None:
        if records is None:
            records = read_recent_changes(paths.CHANGES_LOG_PATH, 50)
        self._drawer.set_records(records)
        self._drawer.open_drawer()

    def close_changes(self) -> None:
        self._drawer.close_drawer()

    def _on_drawer_week(self, week: int) -> None:
        self.set_week(week)

    def resizeEvent(self, event) -> None:  # noqa: ANN001
        super().resizeEvent(event)
        drawer = getattr(self, "_drawer", None)
        if drawer is not None:
            drawer.reposition()

    def set_theme(self, palette: Palette) -> None:
        self._palette = palette
        self.setStyleSheet(build_qss(palette))
        self._week_menu.setStyleSheet(build_qss(palette))
        self.setWindowIcon(make_app_icon(palette))
        for button in (
            self._min_button,
            self._close_button,
            self._refresh_button,
            self._week_chevron,
        ):
            button.set_palette(palette)
        self._title_bar.set_palette(palette)
        self.grid.set_palette(palette)
        self._drawer.set_palette(palette)
        self._shadow.setColor(
            QColor(0, 0, 0, 90) if palette.name == "dark" else QColor(31, 36, 48, 38)
        )
        self.update()

    # ---- window behavior -------------------------------------------------

    def wheelEvent(self, event) -> None:  # noqa: ANN001
        if self._data is None:
            super().wheelEvent(event)
            return
        delta = event.angleDelta().y()
        if delta == 0:
            super().wheelEvent(event)
            return
        if self._wheel_accumulator and (delta > 0) != (self._wheel_accumulator > 0):
            self._wheel_accumulator = 0
        self._wheel_accumulator += delta
        steps = int(self._wheel_accumulator / 120)
        if steps:
            self._wheel_accumulator -= steps * 120
            # 滚轮向上 = 上一周，向下 = 下一周
            self.change_week(-steps)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: ANN001
        if event.key() == Qt.Key.Key_Left:
            self.change_week(-1)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Right:
            self.change_week(1)
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: ANN001
        if self._close_to_tray:
            event.ignore()
            self.hide()
            return
        super().closeEvent(event)

    def show_and_raise(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def nativeEvent(self, event_type, message):  # noqa: ANN001, ANN201
        if sys.platform == "win32":
            try:
                if event_type == b"windows_generic_MSG":
                    msg = wintypes.MSG.from_address(int(message))
                    if msg.message == WM_NCHITTEST:
                        return self._resize_hit_test()
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    def _resize_hit_test(self) -> tuple[bool, int]:
        pos = self.mapFromGlobal(QCursor.pos())
        x, y = pos.x(), pos.y()
        width, height = self.width(), self.height()
        margin = 7
        left = x <= margin
        right = x >= width - margin
        top = y <= margin
        bottom = y >= height - margin
        if top and left:
            return True, HTTOPLEFT
        if top and right:
            return True, HTTOPRIGHT
        if bottom and left:
            return True, HTBOTTOMLEFT
        if bottom and right:
            return True, HTBOTTOMRIGHT
        if left:
            return True, HTLEFT
        if right:
            return True, HTRIGHT
        if top:
            return True, HTTOP
        if bottom:
            return True, HTBOTTOM
        return False, 0
