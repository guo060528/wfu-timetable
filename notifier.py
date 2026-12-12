"""通知文案与托盘气泡。

文案构造是纯函数；Notifier 只负责调用 QSystemTrayIcon.showMessage。
"""

from __future__ import annotations

from typing import Any, Iterable

from PySide6.QtWidgets import QSystemTrayIcon

MAX_NOTIFICATION_ITEMS = 3


def build_change_notification(
    changes: Iterable[Any],
) -> tuple[str, str]:
    items = list(changes)
    if not items:
        return "", ""
    lines = [str(getattr(change, "text", "") or "") for change in items[:MAX_NOTIFICATION_ITEMS]]
    lines = [line for line in lines if line]
    body = "\n".join(lines)
    if len(items) > MAX_NOTIFICATION_ITEMS:
        body += f"\n等共 {len(items)} 条"
    return "课程表有变动", body


def earliest_change_week(changes: Iterable[Any]) -> int | None:
    weeks: list[int] = []
    for change in changes:
        week = getattr(change, "week", None)
        if week is None:
            continue
        try:
            weeks.append(int(week))
        except (TypeError, ValueError):
            continue
    return min(weeks) if weeks else None


class Notifier:
    def __init__(self, tray: QSystemTrayIcon) -> None:
        self._tray = tray

    def notify_changes(self, changes: Iterable[Any]) -> int | None:
        items = list(changes)
        title, body = build_change_notification(items)
        if not title:
            return None
        self._tray.showMessage(
            title,
            body,
            QSystemTrayIcon.MessageIcon.Information,
            8000,
        )
        return earliest_change_week(items)

    def notify_reminder(self, text: str) -> None:
        self._tray.showMessage(
            "上课提醒",
            text,
            QSystemTrayIcon.MessageIcon.Information,
            8000,
        )

    def notify(self, title: str, text: str) -> None:
        self._tray.showMessage(
            title,
            text,
            QSystemTrayIcon.MessageIcon.Information,
            6000,
        )