"""系统托盘图标与右键菜单。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from config import Config

from .theme import Palette, build_qss
from .widgets import make_tray_icon, prepare_rounded_menu

INTERVAL_OPTIONS = ((30, "30 分钟"), (60, "1 小时"), (180, "3 小时"), (360, "6 小时"))
THEME_OPTIONS = (("auto", "跟随系统"), ("light", "亮色"), ("dark", "暗色"))


class Tray(QSystemTrayIcon):
    show_requested = Signal()
    window_requested = Signal()
    refresh_requested = Signal()
    settings_requested = Signal()
    login_requested = Signal()
    open_data_requested = Signal()
    quit_requested = Signal()
    interval_changed = Signal(int)
    theme_changed = Signal(str)
    autostart_toggled = Signal(bool)

    def __init__(
        self,
        palette: Palette,
        config: Config,
        parent=None,
    ) -> None:
        super().__init__(make_tray_icon(palette), parent)
        self._palette = palette
        self._state = "normal"
        self._auth_required = False
        self.setToolTip("课程表")
        self._config = config

        self._menu = QMenu()
        prepare_rounded_menu(self._menu)
        self._menu.setStyleSheet(build_qss(palette))

        self._open_action = QAction("打开课表", self._menu)
        self._open_action.triggered.connect(self.window_requested.emit)
        self._menu.addAction(self._open_action)

        self._refresh_action = QAction("立即刷新", self._menu)
        self._refresh_action.triggered.connect(self.refresh_requested.emit)
        self._menu.addAction(self._refresh_action)
        self._menu.addSeparator()

        self._interval_menu = self._menu.addMenu("刷新间隔")
        prepare_rounded_menu(self._interval_menu)
        self._interval_menu.setStyleSheet(build_qss(palette))
        interval_group = QActionGroup(self._interval_menu)
        interval_group.setExclusive(True)
        self._interval_actions: dict[int, QAction] = {}
        current_interval = int(config.get("refresh_interval_minutes", 60) or 60)
        for minutes, label in INTERVAL_OPTIONS:
            action = self._interval_menu.addAction(label)
            action.setCheckable(True)
            action.setData(minutes)
            action.setChecked(minutes == current_interval)
            action.triggered.connect(
                lambda checked=False, value=minutes: self._on_interval(value)
            )
            interval_group.addAction(action)
            self._interval_actions[minutes] = action

        self._theme_menu = self._menu.addMenu("主题")
        prepare_rounded_menu(self._theme_menu)
        self._theme_menu.setStyleSheet(build_qss(palette))
        theme_group = QActionGroup(self._theme_menu)
        theme_group.setExclusive(True)
        self._theme_actions: dict[str, QAction] = {}
        current_theme = str(config.get("theme", "auto") or "auto")
        for value, label in THEME_OPTIONS:
            action = self._theme_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(value == current_theme)
            action.triggered.connect(
                lambda checked=False, mode=value: self._on_theme(mode)
            )
            theme_group.addAction(action)
            self._theme_actions[value] = action

        self._autostart_action = self._menu.addAction("开机自启")
        self._autostart_action.setCheckable(True)
        self._autostart_action.setChecked(bool(config.get("autostart", False)))
        self._autostart_action.toggled.connect(self.autostart_toggled.emit)

        self._menu.addSeparator()
        self._login_action = self._menu.addAction("重新登录")
        self._login_action.triggered.connect(self.login_requested.emit)
        self._data_action = self._menu.addAction("打开数据文件夹")
        self._data_action.triggered.connect(self.open_data_requested.emit)
        self._settings_action = self._menu.addAction("设置…")
        self._settings_action.triggered.connect(self.settings_requested.emit)
        self._menu.addSeparator()
        self._quit_action = self._menu.addAction("退出")
        self._quit_action.triggered.connect(self.quit_requested.emit)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    # ---- state -----------------------------------------------------------

    def set_state(self, state: str) -> None:
        if state not in {"normal", "busy", "auth"}:
            state = "normal"
        if state == self._state:
            return
        self._state = state
        self.setIcon(make_tray_icon(self._palette, state))

    @property
    def state(self) -> str:
        return self._state

    def set_auth_required(self, required: bool) -> None:
        self._auth_required = required
        if self._state != "busy":
            self.set_state("auth" if required else "normal")

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.setIcon(make_tray_icon(palette, self._state))
        for menu in (self._menu, self._interval_menu, self._theme_menu):
            menu.setStyleSheet(build_qss(palette))

    def set_interval(self, minutes: int) -> None:
        for value, action in self._interval_actions.items():
            action.blockSignals(True)
            action.setChecked(value == minutes)
            action.blockSignals(False)

    def set_theme(self, mode: str) -> None:
        for value, action in self._theme_actions.items():
            action.blockSignals(True)
            action.setChecked(value == mode)
            action.blockSignals(False)

    def set_autostart(self, enabled: bool) -> None:
        self._autostart_action.blockSignals(True)
        self._autostart_action.setChecked(enabled)
        self._autostart_action.blockSignals(False)

    def set_refreshing(self, busy: bool) -> None:
        self._refresh_action.setEnabled(not busy)
        self.set_state(
            "busy" if busy else ("auth" if self._auth_required else "normal")
        )

    # ---- slots -----------------------------------------------------------

    def _on_activated(self, reason) -> None:  # noqa: ANN001
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_requested.emit()

    def _on_interval(self, minutes: int) -> None:
        self.interval_changed.emit(minutes)

    def _on_theme(self, mode: str) -> None:
        self.theme_changed.emit(mode)