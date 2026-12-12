"""纯布局函数测试：不导入 PySide6。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pytest

from ui.layout import (
    compute_metrics,
    current_period,
    is_ongoing,
    layout_cards,
    time_line_y,
    visible_weekdays,
)


@dataclass
class FakeInstance:
    kbid: str
    title: str
    weekday: int
    start_period: int
    end_period: int
    date: date = date(2026, 12, 8)
    start_time: str = "10:10"
    end_time: str = "11:00"


PERIODS = {
    1: ("08:00", "08:50"),
    2: ("09:00", "09:50"),
    3: ("10:10", "11:00"),
    4: ("11:10", "12:00"),
    5: ("14:40", "15:30"),
    6: ("15:40", "16:30"),
    7: ("16:40", "17:30"),
    8: ("19:00", "19:50"),
    9: ("20:00", "20:50"),
    10: ("21:00", "21:50"),
}


def metrics(weekdays=(1, 2, 3, 4, 5), periods: int = 10):
    return compute_metrics(800, 600, weekdays, periods)


def test_visible_weekdays_collapses_empty_weekend():
    instances = [FakeInstance("A", "课", weekday=day, start_period=1, end_period=2) for day in range(1, 6)]
    assert visible_weekdays(instances) == (1, 2, 3, 4, 5)
    assert visible_weekdays(instances, today_weekday=7) == (1, 2, 3, 4, 5, 7)


def test_visible_weekdays_keeps_active_saturday():
    instances = [
        FakeInstance("A", "课", weekday=1, start_period=1, end_period=2),
        FakeInstance("B", "周末课", weekday=6, start_period=1, end_period=2),
    ]
    assert visible_weekdays(instances) == (1, 2, 3, 4, 5, 6)


def test_compute_metrics_uniform_grid():
    m = metrics()
    assert m.left == pytest.approx(82.0)
    assert m.top == pytest.approx(62.0)
    assert m.column_widths[0] == pytest.approx((800 - 82 - 12 - 6 * 4) / 5)
    assert m.row_heights[0] == pytest.approx((600 - 62 - 12 - 4 * 9) / 10)
    assert m.row_y(0) == pytest.approx(62.0)
    assert m.column_x(1) == pytest.approx(82 + (800 - 82 - 12 - 24) / 5 + 6)


def test_card_spans_two_periods():
    m = metrics()
    instances = [FakeInstance("A", "通信原理", weekday=2, start_period=3, end_period=4)]
    cards = layout_cards(instances, (1, 2, 3, 4, 5), m)
    assert len(cards) == 1
    card = cards[0]
    assert card.lane == 0
    assert card.lane_count == 1
    assert card.rect.x == pytest.approx(m.column_x(1) + 3)
    assert card.rect.y == pytest.approx(m.row_y(2) + 3)
    assert card.rect.width == pytest.approx(m.column_widths[1] - 6)
    assert card.rect.height == pytest.approx(2 * m.row_heights[2] + m.row_gap - 6)


def test_overlapping_cards_share_column():
    m = metrics()
    instances = [
        FakeInstance("B", "数字电路", weekday=2, start_period=3, end_period=4),
        FakeInstance("C", "信号与系统", weekday=2, start_period=3, end_period=4),
    ]
    cards = layout_cards(instances, (1, 2, 3, 4, 5), m)
    assert len(cards) == 2
    first, second = cards
    assert (first.lane, first.lane_count) == (0, 2)
    assert (second.lane, second.lane_count) == (1, 2)
    assert first.rect.width == pytest.approx((m.column_widths[1] - 6 - 4) / 2)
    assert second.rect.x == pytest.approx(first.rect.right + 4)


def test_non_overlapping_course_keeps_full_width():
    m = metrics()
    instances = [
        FakeInstance("A", "通信原理", weekday=2, start_period=1, end_period=2),
        FakeInstance("B", "数字电路", weekday=2, start_period=3, end_period=4),
        FakeInstance("C", "信号与系统", weekday=2, start_period=3, end_period=4),
    ]
    cards = layout_cards(instances, (1, 2, 3, 4, 5), m)
    by_id = {card.instance.kbid: card for card in cards}
    assert by_id["A"].lane_count == 1
    assert by_id["A"].rect.width == pytest.approx(m.column_widths[1] - 6)
    assert by_id["B"].lane_count == 2
    assert by_id["C"].lane_count == 2


def test_three_way_overlap_uses_three_lanes():
    m = metrics()
    instances = [
        FakeInstance(name, name, weekday=1, start_period=1, end_period=2)
        for name in ("A", "B", "C")
    ]
    cards = layout_cards(instances, (1, 2, 3, 4, 5), m)
    assert {card.lane for card in cards} == {0, 1, 2}
    assert {card.lane_count for card in cards} == {3}
    expected = (m.column_widths[0] - 6 - 8) / 3
    assert all(card.rect.width == pytest.approx(expected) for card in cards)


def test_time_line_inside_period():
    m = metrics()
    y = time_line_y(m, PERIODS, datetime(2026, 12, 8, 10, 30))
    assert y == pytest.approx(m.row_y(2) + 0.4 * m.row_heights[2])


def test_time_line_outside_period_is_none():
    m = metrics()
    assert time_line_y(m, PERIODS, datetime(2026, 12, 8, 13, 0)) is None
    assert time_line_y(m, PERIODS, datetime(2026, 12, 8, 7, 0)) is None


def test_current_period():
    assert current_period(PERIODS, datetime(2026, 12, 8, 8, 0)) == 1
    assert current_period(PERIODS, datetime(2026, 12, 8, 10, 30)) == 3
    assert current_period(PERIODS, datetime(2026, 12, 8, 12, 30)) is None


def test_is_ongoing_checks_date_and_time():
    item = FakeInstance("A", "课", weekday=2, start_period=3, end_period=4)
    assert is_ongoing(item, date(2026, 12, 8), datetime(2026, 12, 8, 10, 30))
    assert not is_ongoing(item, date(2026, 12, 9), datetime(2026, 12, 9, 10, 30))
    assert not is_ongoing(item, date(2026, 12, 8), datetime(2026, 12, 8, 11, 30))
