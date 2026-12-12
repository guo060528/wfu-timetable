"""应用入口：单实例、托盘、定时刷新、登录与通知。

关闭窗口只是隐藏到托盘；只有托盘菜单“退出”才真正结束进程。
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QTimer, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

import autostart
import logging_setup
import paths
import reminder
from config import Config, load_config
from controller import (
    LoginWorker,
    RefreshGate,
    RefreshOutcome,
    RefreshWorker,
    build_change_map,
    load_local_schedule,
)
from exporter import load_json, read_recent_changes
from fetcher import FetchStatus, LoginStatus, WfuClient
from notifier import Notifier
from ui.main_window import MainWindow
from ui.settings import SettingsDialog
from ui.theme import build_qss, pick_font_family, resolve_theme
from ui.today_popup import TodayPopup
from ui.tray import Tray
from ui.widgets import make_app_icon

LOG = logging.getLogger("wfu.main")

SERVER_NAME = "WfuTimetable-single-instance"
LOCK_NAME = "app.lock"


def _make_app(argv: list[str]) -> QApplication:
    from PySide6.QtGui import QFont

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication.instance() or QApplication(argv)
    app.setStyle("Fusion")
    app.setApplicationName("WfuTimetable")
    app.setApplicationDisplayName("课程表")
    app.setQuitOnLastWindowClosed(False)
    font = QFont(pick_font_family())
    font.setPointSize(10)
    app.setFont(font)
    return app


def acquire_single_instance() -> tuple[QLockFile, QLocalServer] | None:
    """第二个实例把激活消息发给第一个实例后退出。"""
    paths.ensure_data_dir()
    lock = QLockFile(str(paths.DATA_DIR / LOCK_NAME))
    lock.setStaleLockTime(30_000)
    if not lock.tryLock(100):
        socket = QLocalSocket()
        socket.connectToServer(SERVER_NAME)
        if socket.waitForConnected(600):
            socket.write(b"activate")
            socket.waitForBytesWritten(600)
            socket.disconnectFromServer()
        return None

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)
    return lock, server


def _records_change_map(records: list[dict]) -> dict[str, str]:
    latest_ts = records[0].get("ts") if records else None
    result: dict[str, str] = {}
    for record in records:
        if latest_ts is not None and record.get("ts") != latest_ts:
            continue
        kbid = str(record.get("kbid", "") or "")
        text = str(record.get("text", "") or "")
        if kbid and text:
            result[kbid] = text
    return result


class TimetableApp(QObject):
    def __init__(self, app: QApplication, config: Config) -> None:
        super().__init__()
        self.app = app
        self.config = config
        self.palette = resolve_theme(str(config.get("theme", "auto") or "auto"))
        self.data = load_local_schedule()
        self.client = WfuClient(config)
        self.gate = RefreshGate()
        self._refresh_worker: RefreshWorker | None = None
        self._login_worker: LoginWorker | None = None
        self._settings: SettingsDialog | None = None
        self._auth_prompted = False
        self._quit_pending = False
        self._notified_lessons: set[str] = set()
        self._pending_notify_week: int | None = None
        self._last_status = "正常" if self.data is not None else "尚未刷新"
        self._last_refresh_at = self._read_updated_at()

        self.window = MainWindow(
            data=self.data,
            palette=self.palette,
            close_to_tray=True,
        )
        self.window.setWindowIcon(make_app_icon(self.palette))
        self.tray = Tray(self.palette, config)
        self.notifier = Notifier(self.tray)
        self.popup = TodayPopup(self.data, self.palette)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(lambda: self.refresh(manual=False))
        self._apply_interval()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(30_000)
        self._clock_timer.timeout.connect(self._tick)
        self._clock_timer.start()

        self._wire()
        self._load_recent_changes()
        self._update_tray_tooltip()

    # ---- startup ---------------------------------------------------------

    def start(self) -> None:
        if autostart.autostart_supported() and bool(self.config.get("autostart", False)):
            autostart.set_enabled(True)
        self.tray.show()
        self.window.show_and_raise()
        self.window.set_last_updated(self._last_refresh_at)
        self.window.set_changes(self._initial_changes)
        if not self.client.store.exists():
            self.window.set_banner("auth")
            self.tray.set_auth_required(True)
            self._last_status = "需登录"
            self._update_tray_tooltip()
            QTimer.singleShot(800, self.start_login)
        else:
            QTimer.singleShot(350, lambda: self.refresh(manual=False))
        self._refresh_timer.start()

    def _wire(self) -> None:
        self.window.refresh_requested.connect(self.refresh)
        self.window.login_requested.connect(self.start_login)
        self.window.settings_requested.connect(self.open_settings)
        self.tray.show_requested.connect(self.show_popup)
        self.tray.window_requested.connect(self.show_window)
        self.tray.refresh_requested.connect(self.refresh)
        self.tray.settings_requested.connect(self.open_settings)
        self.tray.login_requested.connect(self.start_login)
        self.tray.open_data_requested.connect(self.open_data_dir)
        self.tray.quit_requested.connect(self.quit)
        self.tray.interval_changed.connect(self._set_interval)
        self.tray.theme_changed.connect(self._set_theme)
        self.tray.autostart_toggled.connect(self._set_autostart)
        self.tray.messageClicked.connect(self._on_message_clicked)
        self.popup.open_schedule.connect(self.show_window)
        self.popup.refresh_requested.connect(self.refresh)
        self.popup.open_settings.connect(self.open_settings)

    # ---- refresh ---------------------------------------------------------

    def refresh(self, manual: bool = True):  # noqa: ANN201
        del manual
        if not self.gate.acquire():
            return False
        try:
            worker = RefreshWorker(self.client.refresh, parent=self)
        except Exception:
            self.gate.release()
            raise
        self._refresh_worker = worker
        worker.completed.connect(self._on_refresh_done)
        worker.finished.connect(worker.deleteLater)
        self.window.set_busy(True)
        self.tray.set_refreshing(True)
        worker.start()
        return True

    def _on_refresh_done(self, outcome: RefreshOutcome) -> None:
        self._refresh_worker = None
        self.gate.release()
        self.window.set_busy(False)
        self.tray.set_refreshing(False)

        if outcome.ok and outcome.data is not None:
            self._last_status = "正常"
            self._last_refresh_at = outcome.fetched_at or datetime.now()
            self.tray.set_auth_required(False)
            self._auth_prompted = False
            self.data = outcome.data
            week = self.window.week
            self.window.set_data(outcome.data, week=week)
            self.window.set_last_updated(outcome.fetched_at or datetime.now())
            self.window.clear_banner()
            self.popup.set_data(outcome.data)
            changes = build_change_map(outcome.changes)
            self.window.set_changes(changes)
            if outcome.changes:
                self._pending_notify_week = self.notifier.notify_changes(outcome.changes)
            for warning in outcome.warnings:
                LOG.warning("刷新警告：%s", warning)
            for meta in outcome.meta_logs:
                LOG.info(meta)
        elif outcome.status is FetchStatus.AUTH_REQUIRED:
            self._last_status = "需登录"
            self.tray.set_auth_required(True)
            self.window.set_banner("auth")
            if bool(self.config.get("auto_open_login", True)) and not self._auth_prompted:
                self._auth_prompted = True
                self.start_login()
        elif outcome.status is FetchStatus.NETWORK_ERROR:
            self._last_status = "网络异常"
            self.window.set_banner("network")
        else:
            self._last_status = "刷新失败"
            self.window.set_banner("network", "刷新失败，显示的是上次的数据")
            LOG.warning("刷新失败：%s", outcome.message)

        if not outcome.ok:
            self.window.set_last_updated(self._last_refresh_at)
        self._update_tray_tooltip()
        self._check_reminders()

    # ---- login -----------------------------------------------------------

    def start_login(self, visible: bool = True) -> None:
        if self._login_worker is not None:
            return
        self._auth_prompted = True
        self.window.set_banner("auth", "请在打开的浏览器中完成登录…")
        timeout = float(self.config.get("login_timeout_seconds", 300) or 300)
        worker = LoginWorker(
            lambda: self.client.login(visible=visible, timeout_seconds=timeout),
            parent=self,
        )
        self._login_worker = worker
        worker.completed.connect(self._on_login_done)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_login_done(self, result) -> None:  # noqa: ANN001
        self._login_worker = None
        if result.status is LoginStatus.SUCCESS:
            self.tray.set_auth_required(False)
            self.window.clear_banner()
            self.notifier.notify("登录成功", "正在刷新课表…")
            self.refresh()
        else:
            self.window.set_banner("auth", f"登录未完成：{result.message}")
            self.tray.set_auth_required(True)
            self._last_status = "需登录"
            self._update_tray_tooltip()

    # ---- settings / theme ------------------------------------------------

    def open_settings(self) -> None:
        if self._settings is not None and self._settings.isVisible():
            self._settings.raise_()
            self._settings.activateWindow()
            return
        dialog = SettingsDialog(self.config, self.palette, self.window)
        dialog.changed.connect(self._on_setting_changed)
        dialog.finished.connect(self._on_settings_closed)
        self._settings = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_settings_closed(self, _result: int) -> None:
        self._settings = None

    def _on_setting_changed(self, key: str) -> None:
        if key == "interval":
            self._apply_interval()
        elif key == "theme":
            self._set_theme(str(self.config.get("theme", "auto") or "auto"))
        elif key == "autostart":
            self._set_autostart(bool(self.config.get("autostart", False)))
        elif key == "proxy":
            LOG.info("代理设置已更新，下次刷新生效")
        elif key == "reminder":
            self._notified_lessons.clear()

    def _set_theme(self, mode: str) -> None:
        self.config.set("theme", mode)
        try:
            self.config.save()
        except OSError:
            LOG.warning("主题设置保存失败")
        self.palette = resolve_theme(mode)
        self.window.set_theme(self.palette)
        self.tray.set_palette(self.palette)
        self.tray.set_theme(mode)
        self.popup.set_palette(self.palette)
        self.app.setWindowIcon(make_app_icon(self.palette))
        if self._settings is not None:
            self._settings.set_palette(self.palette)

    def _set_interval(self, minutes: int) -> None:
        self.config.set("refresh_interval_minutes", int(minutes))
        try:
            self.config.save()
        except OSError:
            LOG.warning("刷新间隔保存失败")
        self._apply_interval()
        self.tray.set_interval(int(minutes))

    def _apply_interval(self) -> None:
        minutes = int(self.config.get("refresh_interval_minutes", 60) or 60)
        self._refresh_timer.setInterval(max(1, minutes) * 60_000)
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def _set_autostart(self, enabled: bool) -> None:
        ok = autostart.set_enabled(enabled)
        if not ok and enabled:
            self.notifier.notify("开机自启设置失败", "无法写入注册表，请检查权限")
            enabled = False
        self.config.set("autostart", enabled)
        try:
            self.config.save()
        except OSError:
            LOG.warning("开机自启配置保存失败")
        self.tray.set_autostart(enabled)

    # ---- clock / tooltip / reminders -------------------------------------

    def _tick(self) -> None:
        self._update_tray_tooltip()
        self._check_reminders()
        self._prune_notified_lessons()

    def _update_tray_tooltip(self) -> None:
        now = datetime.now()
        today_items = (
            reminder.lessons_on(self.data.instances, now.date())
            if self.data is not None
            else []
        )
        next_item = reminder.next_lesson(today_items, now)
        next_text = reminder.next_lesson_short(next_item, now) if next_item else None
        if self._last_refresh_at is not None:
            last_text = f"{self._last_refresh_at:%H:%M}"
        else:
            last_text = "尚未刷新"
        self.tray.setToolTip(
            reminder.build_tray_tooltip(next_text, last_text, self._last_status)
        )

    def _check_reminders(self) -> None:
        if not bool(self.config.get("reminder_enabled", False)):
            return
        if self.data is None:
            return
        now = datetime.now()
        lead = int(self.config.get("reminder_minutes", 10) or 10)
        for instance in reminder.lessons_on(self.data.instances, now.date()):
            minutes = reminder.reminder_due(instance, now, lead)
            if minutes is None:
                continue
            key = reminder.lesson_key(instance)
            if key in self._notified_lessons:
                continue
            self._notified_lessons.add(key)
            self.notifier.notify_reminder(reminder.format_reminder(instance, minutes))

    def _prune_notified_lessons(self) -> None:
        if len(self._notified_lessons) < 200:
            return
        today = datetime.now().date().isoformat()
        self._notified_lessons = {
            key for key in self._notified_lessons if today in key
        }

    # ---- windows / tray --------------------------------------------------

    def show_window(self) -> None:
        if self.popup.isVisible():
            self.popup.hide()
        self.window.show_and_raise()

    def show_popup(self) -> None:
        self.popup.set_data(self.data)
        self.popup.set_now(None)
        rect = self.tray.geometry()
        self.popup.show_near(rect if not rect.isNull() else None)

    def _on_message_clicked(self) -> None:
        self.show_window()
        if self._pending_notify_week is not None:
            self.window.set_week(self._pending_notify_week, animate=False)
            self._pending_notify_week = None

    def open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(paths.DATA_DIR))))

    # ---- lifecycle -------------------------------------------------------

    def _load_recent_changes(self) -> None:
        records = read_recent_changes(paths.CHANGES_LOG_PATH, 50)
        self._initial_changes: dict[str, str] = _records_change_map(records)
        self.window.set_change_records(records)

    def _read_updated_at(self) -> datetime | None:
        document = load_json(paths.SCHEDULE_PATH)
        if not document:
            return None
        try:
            return datetime.fromisoformat(str(document.get("updated_at", "")))
        except ValueError:
            return None

    def quit(self) -> None:
        self._quit_pending = True
        self._refresh_timer.stop()
        self._clock_timer.stop()
        self.tray.hide()
        self.window.close()
        if self._busy_workers():
            if self._refresh_worker is not None:
                self._refresh_worker.finished.connect(self._finish_quit)
            if self._login_worker is not None:
                self._login_worker.finished.connect(self._finish_quit)
            QTimer.singleShot(8000, self._finish_quit)
            return
        self._finish_quit()

    def _busy_workers(self) -> bool:
        if self._refresh_worker is not None and self._refresh_worker.isRunning():
            return True
        if self._login_worker is not None and self._login_worker.isRunning():
            return True
        return False

    def _finish_quit(self) -> None:
        if not self._quit_pending:
            return
        self._quit_pending = False
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    paths.ensure_data_dir()
    logging_setup.setup_logging(console=False)
    LOG.info("应用启动")

    instance = acquire_single_instance()
    if instance is None:
        LOG.info("已有实例在运行，已请求激活")
        return 0
    lock, server = instance

    app = _make_app(argv)
    config = load_config()
    for warning in config.warnings:
        LOG.warning("配置警告：%s", warning)

    controller = TimetableApp(app, config)
    app.setWindowIcon(make_app_icon(controller.palette))

    def on_connection() -> None:
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            if connection is not None:
                connection.readAll()
                connection.disconnectFromServer()
                connection.deleteLater()
        controller.show_window()

    server.newConnection.connect(on_connection)
    app.aboutToQuit.connect(server.close)
    app.aboutToQuit.connect(lock.unlock)

    controller.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())