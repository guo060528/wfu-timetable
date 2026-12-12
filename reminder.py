"""上课提醒与“下一节课”文案的纯函数。

只依赖 parser 的课程实例字段（date / start_time / end_time / title / room），
不依赖 Qt，方便单元测试。
"""

from __future__ import annotations

import math
from datetime import date, datetime, time
from typing import Any, Iterable, Sequence

from ui.layout import to_minutes


def _day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _datetime(day: date, hhmm: str) -> datetime | None:
    minute = to_minutes(hhmm)
    if minute is None:
        return None
    return datetime.combine(day, time(hour=minute // 60, minute=minute % 60))


def lesson_start(instance: Any) -> datetime | None:
    day = _day(getattr(instance, "date", None))
    if day is None:
        return None
    return _datetime(day, getattr(instance, "start_time", ""))


def lesson_end(instance: Any) -> datetime | None:
    day = _day(getattr(instance, "date", None))
    if day is None:
        return None
    return _datetime(day, getattr(instance, "end_time", ""))


def lesson_key(instance: Any) -> str:
    parts = (
        getattr(instance, "kbid", ""),
        getattr(instance, "date", ""),
        getattr(instance, "start_period", ""),
        getattr(instance, "title", ""),
    )
    return "|".join(str(part) for part in parts)


def sort_key(instance: Any) -> tuple[str, str, str, str]:
    return (
        str(getattr(instance, "date", "")),
        str(getattr(instance, "start_time", "")),
        str(getattr(instance, "title", "")),
        str(getattr(instance, "kbid", "")),
    )


def lessons_on(instances: Iterable[Any], day: date) -> list[Any]:
    items = [
        item
        for item in instances
        if _day(getattr(item, "date", None)) == day
    ]
    return sorted(items, key=sort_key)


def lesson_state(instance: Any, now: datetime) -> str:
    """返回 done / ongoing / upcoming。"""
    start = lesson_start(instance)
    end = lesson_end(instance)
    if start is None or end is None:
        return "upcoming"
    if now >= end:
        return "done"
    if now >= start:
        return "ongoing"
    return "upcoming"


def upcoming_lessons(instances: Iterable[Any], now: datetime) -> list[Any]:
    """还没结束的课，按开始时间排序。"""
    items: list[Any] = []
    for item in instances:
        end = lesson_end(item)
        if end is None or end <= now:
            continue
        items.append(item)
    return sorted(items, key=sort_key)


def next_lesson(instances: Iterable[Any], now: datetime) -> Any | None:
    items = upcoming_lessons(instances, now)
    return items[0] if items else None


def minutes_until(instance: Any, now: datetime) -> int:
    start = lesson_start(instance)
    if start is None:
        return 0
    seconds = (start - now).total_seconds()
    if seconds <= 0:
        return 0
    return max(0, math.ceil(seconds / 60.0))


def reminder_due(instance: Any, now: datetime, lead_minutes: int) -> int | None:
    """距离上课 0~lead 分钟时返回剩余整数分钟，否则 None。"""
    if lead_minutes <= 0:
        return None
    start = lesson_start(instance)
    end = lesson_end(instance)
    if start is None or end is None or end <= now:
        return None
    minutes = minutes_until(instance, now)
    if 0 <= minutes <= lead_minutes:
        return minutes
    return None


def _room_suffix(instance: Any) -> str:
    room = str(getattr(instance, "room", "") or "").strip()
    return f" @{room}" if room else ""


def format_reminder(instance: Any, minutes: int) -> str:
    title = str(getattr(instance, "title", "") or "课程")
    return f"{minutes} 分钟后：{title}{_room_suffix(instance)}"


def next_lesson_short(instance: Any, now: datetime) -> str:
    """托盘 tooltip 用：下一节：通信原理 @7110 · 距现在 45 分钟。"""
    title = str(getattr(instance, "title", "") or "课程")
    room = str(getattr(instance, "room", "") or "").strip()
    head = f"下一节：{title}"
    if room:
        head += f" @{room}"
    if lesson_state(instance, now) == "ongoing":
        return f"{head} · 正在进行"
    return f"{head} · 距现在 {minutes_until(instance, now)} 分钟"


def next_lesson_sentence(instance: Any, now: datetime) -> str:
    """今日弹窗底部：下一节：高等数学，45 分钟后，3302。"""
    title = str(getattr(instance, "title", "") or "课程")
    room = str(getattr(instance, "room", "") or "").strip()
    if lesson_state(instance, now) == "ongoing":
        text = f"下一节：{title}，正在进行"
    else:
        text = f"下一节：{title}，{minutes_until(instance, now)} 分钟后"
    if room:
        text += f"，{room}"
    return text


def build_tray_tooltip(
    next_text: str | None,
    last_refresh: str,
    status: str,
) -> str:
    head = next_text or "今天没有课了"
    tail_parts = [part for part in (last_refresh, status) if part]
    if tail_parts:
        return f"{head}｜上次刷新 {' '.join(tail_parts)}"
    return head


def todays_instances(instances: Sequence[Any], day: date) -> list[Any]:
    return lessons_on(instances, day)