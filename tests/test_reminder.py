"""上课提醒与“下一节”文案的纯函数测试。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from reminder import (
    build_tray_tooltip,
    format_reminder,
    lesson_state,
    lessons_on,
    minutes_until,
    next_lesson,
    next_lesson_sentence,
    next_lesson_short,
    reminder_due,
)


@dataclass
class FakeInstance:
    title: str
    room: str
    date: date
    start_time: str
    end_time: str
    kbid: str = "K1"
    start_period: int = 1


NOW = datetime(2026, 12, 8, 9, 50)
DAY = date(2026, 12, 8)


def test_lessons_on_filters_and_sorts():
    later = FakeInstance("英语", "4402", DAY, "14:40", "15:30", kbid="K2")
    earlier = FakeInstance("通信原理", "7110", DAY, "10:10", "11:00")
    other = FakeInstance("其他", "", date(2026, 12, 9), "08:00", "08:50", kbid="K3")
    assert lessons_on([later, earlier, other], DAY) == [earlier, later]


def test_lesson_state():
    upcoming = FakeInstance("课", "", DAY, "10:10", "11:00")
    ongoing = FakeInstance("课", "", DAY, "09:00", "10:00")
    done = FakeInstance("课", "", DAY, "08:00", "09:00")
    assert lesson_state(upcoming, NOW) == "upcoming"
    assert lesson_state(ongoing, NOW) == "ongoing"
    assert lesson_state(done, NOW) == "done"


def test_minutes_until_rounds_up():
    lesson = FakeInstance("课", "", DAY, "10:10", "11:00")
    assert minutes_until(lesson, NOW) == 20
    assert minutes_until(lesson, datetime(2026, 12, 8, 10, 10)) == 0
    assert minutes_until(lesson, datetime(2026, 12, 8, 10, 10, 1)) == 0


def test_next_lesson_skips_finished():
    done = FakeInstance("早课", "", DAY, "08:00", "09:00")
    later = FakeInstance("通信原理", "7110", DAY, "10:10", "11:00", kbid="K2")
    assert next_lesson([done, later], NOW) is later
    assert next_lesson([done], NOW) is None


def test_reminder_due_window():
    lesson = FakeInstance("通信原理", "7110", DAY, "10:10", "11:00")
    assert reminder_due(lesson, NOW, 20) == 20
    assert reminder_due(lesson, NOW, 10) is None
    assert reminder_due(lesson, datetime(2026, 12, 8, 10, 30), 10) == 0
    assert reminder_due(lesson, datetime(2026, 12, 8, 11, 1), 10) is None


def test_formatting():
    lesson = FakeInstance("通信原理", "7110", DAY, "10:10", "11:00")
    assert format_reminder(lesson, 10) == "10 分钟后：通信原理 @7110"
    assert next_lesson_short(lesson, NOW) == "下一节：通信原理 @7110 · 距现在 20 分钟"
    assert next_lesson_sentence(lesson, NOW) == "下一节：通信原理，20 分钟后，7110"
    ongoing = FakeInstance("通信原理", "7110", DAY, "09:00", "10:00")
    assert next_lesson_short(ongoing, NOW) == "下一节：通信原理 @7110 · 正在进行"


def test_tray_tooltip():
    assert (
        build_tray_tooltip("下一节：通信原理 @7110 · 距现在 20 分钟", "14:30", "正常")
        == "下一节：通信原理 @7110 · 距现在 20 分钟｜上次刷新 14:30 正常"
    )
    assert (
        build_tray_tooltip(None, "14:30", "需登录")
        == "今天没有课了｜上次刷新 14:30 需登录"
    )