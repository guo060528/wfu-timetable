"""课表网格的纯布局计算，不依赖 Qt，方便单元测试。

坐标约定：原点在网格控件左上角，单位为逻辑像素。
- 左侧是节次行头，上方是星期列头。
- 每列宽度相同，每行高度相同；列/行之间留 gap。
- 同一星期内时间段重叠的课程按“车道”并排，各占均分宽度。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping, Sequence

DEFAULT_LEFT_WIDTH = 70.0
DEFAULT_HEADER_HEIGHT = 50.0
DEFAULT_PADDING = 12.0
DEFAULT_COLUMN_GAP = 6.0
DEFAULT_ROW_GAP = 4.0
CARD_PADDING = 3.0
LANE_GAP = 4.0


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x <= self.right and self.y <= y <= self.bottom


@dataclass(frozen=True)
class GridMetrics:
    padding: float
    left_width: float
    header_height: float
    left: float
    top: float
    column_widths: tuple[float, ...]
    row_heights: tuple[float, ...]
    column_gap: float
    row_gap: float

    def column_x(self, index: int) -> float:
        return self.left + sum(self.column_widths[:index]) + self.column_gap * index

    def row_y(self, index: int) -> float:
        return self.top + sum(self.row_heights[:index]) + self.row_gap * index

    def column_rect(self, index: int) -> Rect:
        return Rect(
            self.column_x(index),
            self.top,
            self.column_widths[index],
            sum(self.row_heights) + self.row_gap * max(0, len(self.row_heights) - 1),
        )

    def header_rect(self, index: int) -> Rect:
        return Rect(
            self.column_x(index),
            self.padding,
            self.column_widths[index],
            self.header_height,
        )


@dataclass(frozen=True)
class PlacedCard:
    instance: Any
    rect: Rect
    lane: int
    lane_count: int


def visible_weekdays(
    instances: Iterable[Any],
    today_weekday: int | None = None,
) -> tuple[int, ...]:
    """周一至周五恒显示；周六/周日只有本周有课或是今天时才显示。"""
    active = {int(item.weekday) for item in instances}
    days = [1, 2, 3, 4, 5]
    for day in (6, 7):
        if day in active or day == today_weekday:
            days.append(day)
    return tuple(days)


def compute_metrics(
    width: float,
    height: float,
    weekdays: Sequence[int],
    period_count: int,
    *,
    padding: float = DEFAULT_PADDING,
    left_width: float = DEFAULT_LEFT_WIDTH,
    header_height: float = DEFAULT_HEADER_HEIGHT,
    column_gap: float = DEFAULT_COLUMN_GAP,
    row_gap: float = DEFAULT_ROW_GAP,
) -> GridMetrics:
    if not weekdays:
        raise ValueError("weekdays 不能为空")
    if period_count <= 0:
        raise ValueError("period_count 必须大于 0")

    body_left = padding + left_width
    body_top = padding + header_height
    body_width = max(1.0, width - body_left - padding)
    body_height = max(1.0, height - body_top - padding)

    column_width = max(
        1.0,
        (body_width - column_gap * (len(weekdays) - 1)) / len(weekdays),
    )
    row_height = max(
        1.0,
        (body_height - row_gap * (period_count - 1)) / period_count,
    )
    return GridMetrics(
        padding=padding,
        left_width=left_width,
        header_height=header_height,
        left=body_left,
        top=body_top,
        column_widths=(column_width,) * len(weekdays),
        row_heights=(row_height,) * period_count,
        column_gap=column_gap,
        row_gap=row_gap,
    )


def layout_cards(
    instances: Iterable[Any],
    weekdays: Sequence[int],
    metrics: GridMetrics,
) -> tuple[PlacedCard, ...]:
    """把某周的课程实例放到网格里。

    - 每门课按 ``start_period..end_period`` 跨行；
    - 同一天内时间重叠的课按车道并排；
    - 不重叠的课复用同一车道。
    """
    day_index = {day: index for index, day in enumerate(weekdays)}
    period_count = len(metrics.row_heights)

    grouped: dict[int, list[Any]] = {}
    for item in instances:
        weekday = int(getattr(item, "weekday"))
        start = int(getattr(item, "start_period"))
        end = int(getattr(item, "end_period"))
        if weekday not in day_index:
            continue
        if start < 1 or end < start or end > period_count:
            continue
        grouped.setdefault(weekday, []).append(item)

    placed: list[PlacedCard] = []
    for weekday, items in grouped.items():
        items.sort(
            key=lambda item: (
                int(getattr(item, "start_period")),
                int(getattr(item, "end_period")),
                str(getattr(item, "kbid", "")),
                str(getattr(item, "title", "")),
            )
        )
        lane_ends: list[int] = []
        assigned: list[tuple[Any, int]] = []
        for item in items:
            start = int(getattr(item, "start_period"))
            end = int(getattr(item, "end_period"))
            lane = next(
                (index for index, lane_end in enumerate(lane_ends) if lane_end < start),
                None,
            )
            if lane is None:
                lane = len(lane_ends)
                lane_ends.append(end)
            else:
                lane_ends[lane] = end
            assigned.append((item, lane))

        # 只有真正重叠的课才并排。把时间上连通的一组课合成一个组件，
        # 组件内的最大车道数决定这一组卡片的宽度；不重叠的课恢复整列宽。
        parent = list(range(len(assigned)))

        def find(index: int) -> int:
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        def union(first: int, second: int) -> None:
            root_a, root_b = find(first), find(second)
            if root_a != root_b:
                parent[root_b] = root_a

        for first in range(len(assigned)):
            start_a = int(getattr(assigned[first][0], "start_period"))
            end_a = int(getattr(assigned[first][0], "end_period"))
            for second in range(first + 1, len(assigned)):
                start_b = int(getattr(assigned[second][0], "start_period"))
                end_b = int(getattr(assigned[second][0], "end_period"))
                if start_a <= end_b and start_b <= end_a:
                    union(first, second)

        component_lanes: dict[int, set[int]] = {}
        for index, (_, lane) in enumerate(assigned):
            component_lanes.setdefault(find(index), set()).add(lane)

        column = day_index[weekday]
        column_width = metrics.column_widths[column]

        for index, (item, lane) in enumerate(assigned):
            start = int(getattr(item, "start_period"))
            end = int(getattr(item, "end_period"))
            lane_count = max(1, len(component_lanes[find(index)]))
            lane_width = max(
                1.0,
                (column_width - CARD_PADDING * 2 - LANE_GAP * (lane_count - 1))
                / lane_count,
            )
            row_index = start - 1
            last_row = end - 1
            y = metrics.row_y(row_index) + CARD_PADDING
            bottom = metrics.row_y(last_row) + metrics.row_heights[last_row] - CARD_PADDING
            x = (
                metrics.column_x(column)
                + CARD_PADDING
                + lane * (lane_width + LANE_GAP)
            )
            placed.append(
                PlacedCard(
                    instance=item,
                    rect=Rect(x, y, lane_width, max(1.0, bottom - y)),
                    lane=lane,
                    lane_count=lane_count,
                )
            )

    placed.sort(
        key=lambda card: (
            int(getattr(card.instance, "weekday")),
            int(getattr(card.instance, "start_period")),
            card.lane,
        )
    )
    return tuple(placed)


def to_minutes(hhmm: str) -> int | None:
    try:
        hour_text, minute_text = hhmm.split(":", 1)
        hour = int(hour_text)
        minute = int(minute_text)
    except (AttributeError, TypeError, ValueError):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _start_end(period: Any) -> tuple[int | None, int | None]:
    if hasattr(period, "start") and hasattr(period, "end"):
        return to_minutes(period.start), to_minutes(period.end)
    if isinstance(period, Mapping):
        return to_minutes(period.get("start", "")), to_minutes(period.get("end", ""))
    if isinstance(period, (tuple, list)) and len(period) >= 2:
        return to_minutes(period[0]), to_minutes(period[1])
    return None, None


def now_minutes(now: datetime) -> float:
    return now.hour * 60 + now.minute + now.second / 60.0


def current_period(periods: Mapping[int, Any], now: datetime) -> int | None:
    minute = now_minutes(now)
    for index in sorted(periods):
        start, end = _start_end(periods[index])
        if start is None or end is None or end <= start:
            continue
        if start <= minute < end:
            return index
    return None


def time_line_y(
    metrics: GridMetrics,
    periods: Mapping[int, Any],
    now: datetime,
) -> float | None:
    """当前时间在网格中的 y 坐标；不在任何一节课内时返回 None。"""
    minute = now_minutes(now)
    for index in sorted(periods):
        start, end = _start_end(periods[index])
        if start is None or end is None or end <= start:
            continue
        if not (start <= minute <= end):
            continue
        row = index - 1
        if row < 0 or row >= len(metrics.row_heights):
            return None
        fraction = (minute - start) / (end - start)
        return metrics.row_y(row) + fraction * metrics.row_heights[row]
    return None


def is_ongoing(instance: Any, today: Any, now: datetime) -> bool:
    """按日期 + 起止时间判断课程是否正在进行。"""
    if getattr(instance, "date", None) != today:
        return False
    start = to_minutes(getattr(instance, "start_time", ""))
    end = to_minutes(getattr(instance, "end_time", ""))
    if start is None or end is None or end <= start:
        return False
    minute = now_minutes(now)
    return start <= minute < end
