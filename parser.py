"""解析学校接口响应并展开课程实例。

安全约定：
- 只读取白名单字段，学号 XH 从不进入任何内部对象。
- 异常消息不包含响应正文，避免把隐私写进日志。
- 单条脏数据只跳过该条，不让整次刷新失败。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Mapping, Sequence

OK_CODE = "0x000000"

WEEKDAY_CN = {
    1: "周一",
    2: "周二",
    3: "周三",
    4: "周四",
    5: "周五",
    6: "周六",
    7: "周日",
}

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_MASK_RE = re.compile(r"^[01]+$")


class ParseError(Exception):
    """解析层异常基类。"""


class PayloadError(ParseError):
    """JSON、结构或字段类型不符合预期。"""


class ApiError(ParseError):
    """接口返回了非成功的业务码。"""

    def __init__(self, code: str, msg: str = "", endpoint: str = "") -> None:
        self.code = code
        self.msg = msg
        self.endpoint = endpoint
        prefix = f"{endpoint}: " if endpoint else ""
        detail = f"（{msg}）" if msg else ""
        super().__init__(f"{prefix}接口返回 {code}{detail}")


class AuthError(ParseError):
    """登录失效，需要重新登录。"""


@dataclass(frozen=True)
class Week:
    value: int
    name: str
    start: date
    end: date


@dataclass(frozen=True)
class WeekInfo:
    this_week: int | None
    weeks: tuple[Week, ...]

    def by_value(self) -> dict[int, Week]:
        return {week.value: week for week in self.weeks}

    def start_for(self, value: int) -> date | None:
        week = self.by_value().get(value)
        return week.start if week else None

    def current_week(self, today: date | None = None) -> int | None:
        if self.this_week is not None and self.by_value().get(self.this_week):
            return self.this_week
        day = today or date.today()
        for week in self.weeks:
            if week.start <= day <= week.end:
                return week.value
        return None


@dataclass(frozen=True)
class Period:
    index: int
    start: str
    end: str
    label: str = ""


@dataclass(frozen=True)
class CoursePattern:
    """接口里的一条“每周重复时段”，不是具体某天的课。"""

    kbid: str
    title: str
    weekday: int
    start_period: int
    end_period: int
    week_mask: str
    kch: str = ""
    kxh: str = ""
    xnxqdm: str = ""
    teacher: str = ""
    room: str = ""
    room_code: str = ""

    def active_weeks(self, max_week: int | None = None) -> list[int]:
        limit = len(self.week_mask)
        if max_week is not None:
            limit = min(limit, max_week)
        return [index + 1 for index, flag in enumerate(self.week_mask[:limit]) if flag == "1"]

    def public_dict(self) -> dict[str, Any]:
        return {
            "kbid": self.kbid,
            "kch": self.kch,
            "kxh": self.kxh,
            "xnxqdm": self.xnxqdm,
            "title": self.title,
            "teacher": self.teacher,
            "room": self.room,
            "room_code": self.room_code,
            "weekday": self.weekday,
            "start_period": self.start_period,
            "end_period": self.end_period,
            "week_mask": self.week_mask,
        }


@dataclass(frozen=True)
class CourseInstance:
    """展开后的具体某天课程，供 UI、JSON、ICS 使用。"""

    instance_id: str
    kbid: str
    kch: str
    title: str
    teacher: str
    room: str
    weekday: int
    start_period: int
    end_period: int
    start_time: str
    end_time: str
    date: date
    week: int

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.instance_id,
            "kbid": self.kbid,
            "kch": self.kch,
            "title": self.title,
            "teacher": self.teacher,
            "room": self.room,
            "weekday": self.weekday,
            "start_period": self.start_period,
            "end_period": self.end_period,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "date": self.date.isoformat(),
            "week": self.week,
        }


@dataclass
class ScheduleData:
    week_info: WeekInfo
    periods: dict[int, Period]
    patterns: list[CoursePattern]
    instances: list[CourseInstance]
    term: str
    warnings: tuple[str, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------------------
# 通用解析
# ---------------------------------------------------------------------------


def _to_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _valid_time(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = _TIME_RE.match(value.strip())
    if not match:
        return None
    return f"{match.group(1)}:{match.group(2)}"


def _safe_msg(value: Any) -> str:
    if value is None:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(value))
    return " ".join(text.split())[:120]


def _warn(warnings: list[str] | None, message: str) -> None:
    if warnings is not None:
        warnings.append(message)


def parse_json_body(text: str, endpoint: str = "") -> dict[str, Any]:
    """接口返回 text/html，但正文是 JSON；不依赖 Content-Type。"""
    if not isinstance(text, str):
        raise PayloadError(f"{endpoint}: 响应不是文本")
    cleaned = text.lstrip("﻿").strip()
    if not cleaned:
        raise PayloadError(f"{endpoint}: 响应为空")
    try:
        payload = json.loads(cleaned)
    except (json.JSONDecodeError, ValueError) as exc:
        line = getattr(exc, "lineno", "?")
        raise PayloadError(
            f"{endpoint}: 响应不是合法 JSON（{exc.__class__.__name__} 第 {line} 行）"
        ) from None
    if not isinstance(payload, dict):
        raise PayloadError(f"{endpoint}: 响应顶层不是对象")
    return payload


AUTH_MESSAGE_TOKENS = (
    "未登录",
    "请登录",
    "请重新登录",
    "重新登录",
    "登录已失效",
    "登录失效",
    "认证信息不存在",
    "认证失败",
    "会话过期",
    "凭证过期",
    "token已过期",
    "令牌过期",
    "USER_KEY_RECYCLED",
)


def is_auth_failure_payload(payload: Mapping[str, Any]) -> bool:
    code = _text(payload.get("code"))
    if code == OK_CODE:
        return False
    if code.startswith("sys_auth_cplus_"):
        return True
    if code in {"10013", "0x0000002e"}:
        return True
    if _text(payload.get("infocode")) == "10013":
        return True
    msg = _text(payload.get("msg"))
    return any(token in msg for token in AUTH_MESSAGE_TOKENS)


def check_api_response(
    payload: Mapping[str, Any], endpoint: str = ""
) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise PayloadError(f"{endpoint}: 响应不是对象")
    code = _text(payload.get("code"))
    if code == OK_CODE:
        return payload
    if is_auth_failure_payload(payload):
        raise AuthError(f"{endpoint}: 登录已失效，需要重新登录")
    raise ApiError(code or "unknown", _safe_msg(payload.get("msg")), endpoint)


# ---------------------------------------------------------------------------
# 三个接口
# ---------------------------------------------------------------------------


def parse_week_info(
    payload: Mapping[str, Any], warnings: list[str] | None = None
) -> WeekInfo:
    check_api_response(payload, "getNowTermWeek")
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise PayloadError("getNowTermWeek: data 不是对象")

    raw_weeks = data.get("weeks")
    if not isinstance(raw_weeks, list):
        raise PayloadError("getNowTermWeek: weeks 不是数组")

    weeks: list[Week] = []
    seen: set[int] = set()
    for item in raw_weeks:
        if not isinstance(item, Mapping):
            _warn(warnings, "周次表中存在非对象条目，已跳过")
            continue
        value = _to_int(item.get("value"))
        if value is None or value <= 0:
            _warn(warnings, "周次表中存在非法周序号，已跳过")
            continue
        if value in seen:
            _warn(warnings, f"周次表中周 {value} 重复，已跳过")
            continue
        start = _parse_date(item.get("ks"))
        end = _parse_date(item.get("js"))
        if start is None or end is None or end < start:
            _warn(warnings, f"第 {value} 周日期非法，已跳过")
            continue
        seen.add(value)
        weeks.append(
            Week(value=value, name=_text(item.get("name")), start=start, end=end)
        )

    if not weeks:
        raise PayloadError("getNowTermWeek: 没有可用的周次")

    weeks.sort(key=lambda week: week.value)

    this_raw = data.get("thisWeek")
    this_week = _to_int(this_raw.get("value")) if isinstance(this_raw, Mapping) else None
    if this_week not in seen:
        this_week = None

    return WeekInfo(this_week=this_week, weeks=tuple(weeks))


def parse_periods(
    payload: Mapping[str, Any], warnings: list[str] | None = None
) -> dict[int, Period]:
    check_api_response(payload, "getSchoolCalendarByCode")
    data = payload.get("data")
    if data is None:
        return {}
    if not isinstance(data, list):
        raise PayloadError("getSchoolCalendarByCode: data 不是数组")

    periods: dict[int, Period] = {}
    for item in data:
        if not isinstance(item, Mapping):
            _warn(warnings, "节次表中存在非对象条目，已跳过")
            continue
        index = _to_int(item.get("JCDM"))
        start = _valid_time(item.get("KSSJ"))
        end = _valid_time(item.get("JSSJ"))
        if index is None or start is None or end is None:
            _warn(warnings, "节次表中存在非法条目，已跳过")
            continue
        periods[index] = Period(
            index=index, start=start, end=end, label=_text(item.get("JCMC"))
        )

    return dict(sorted(periods.items()))


def parse_courses(
    payload: Mapping[str, Any], warnings: list[str] | None = None
) -> list[CoursePattern]:
    check_api_response(payload, "getCurriculumScheduleByWeek")
    data = payload.get("data")
    if data is None:
        return []
    if not isinstance(data, list):
        raise PayloadError("getCurriculumScheduleByWeek: data 不是数组")

    patterns: list[CoursePattern] = []
    seen: set[str] = set()

    for item in data:
        if not isinstance(item, Mapping):
            _warn(warnings, "课程表中存在非对象条目，已跳过")
            continue

        kbid = _text(item.get("KBID"))
        title = _text(item.get("KCM"))
        if not kbid:
            _warn(warnings, "课程存在空 KBID，已跳过")
            continue
        if not title:
            _warn(warnings, f"课程 {kbid} 缺少课程名，已跳过")
            continue
        if kbid in seen:
            _warn(warnings, f"课程 {kbid} 重复，已保留第一条")
            continue

        weekday = _to_int(item.get("SKXQ"))
        if weekday is None or not 1 <= weekday <= 7:
            _warn(warnings, f"课程 {kbid} 星期非法，已跳过")
            continue

        start_period = _to_int(item.get("KSJC"))
        end_period = _to_int(item.get("JSJC"))
        if (
            start_period is None
            or end_period is None
            or not 1 <= start_period <= 30
            or not 1 <= end_period <= 30
        ):
            _warn(warnings, f"课程 {kbid} 节次非法，已跳过")
            continue
        if end_period < start_period:
            _warn(warnings, f"课程 {kbid} 结束节次小于开始节次，已交换")
            start_period, end_period = end_period, start_period

        mask = re.sub(r"\s+", "", _text(item.get("SKZC")))
        if not mask or not _MASK_RE.match(mask):
            _warn(warnings, f"课程 {kbid} 周次掩码非法，已跳过")
            continue

        seen.add(kbid)
        patterns.append(
            CoursePattern(
                kbid=kbid,
                title=title,
                weekday=weekday,
                start_period=start_period,
                end_period=end_period,
                week_mask=mask,
                kch=_text(item.get("KCH")),
                kxh=_text(item.get("KXH")),
                xnxqdm=_text(item.get("XNXQDM")),
                teacher=_text(item.get("SKLS")),
                room=_text(item.get("JSMC")),
                room_code=_text(item.get("JASH")),
            )
        )

    return patterns


# ---------------------------------------------------------------------------
# 展开
# ---------------------------------------------------------------------------


def _period_bounds(value: Any) -> tuple[str | None, str | None]:
    if isinstance(value, Period):
        return value.start, value.end
    if isinstance(value, Mapping):
        return (
            _valid_time(value.get("start") or value.get("KSSJ")),
            _valid_time(value.get("end") or value.get("JSSJ")),
        )
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return _valid_time(value[0]), _valid_time(value[1])
    return None, None


def normalize_periods(mapping: Mapping[Any, Any] | None) -> dict[int, Period]:
    result: dict[int, Period] = {}
    if not mapping:
        return result
    for key, value in mapping.items():
        index = _to_int(key)
        if index is None:
            continue
        start, end = _period_bounds(value)
        if start is None or end is None:
            continue
        result[index] = Period(index=index, start=start, end=end)
    return dict(sorted(result.items()))


def expand_instances(
    patterns: Sequence[CoursePattern],
    week_info: WeekInfo,
    periods: Mapping[int, Any] | None,
    fallback_periods: Mapping[int, Any] | None = None,
    warnings: list[str] | None = None,
) -> list[CourseInstance]:
    merged = normalize_periods(fallback_periods)
    merged.update(normalize_periods(periods))

    instances: list[CourseInstance] = []
    id_counts: dict[str, int] = {}

    for pattern in patterns:
        for week in week_info.weeks:
            index = week.value - 1
            if index < 0 or index >= len(pattern.week_mask):
                continue
            if pattern.week_mask[index] != "1":
                continue

            day = week.start + timedelta(days=pattern.weekday - 1)

            start_period = pattern.start_period
            end_period = pattern.end_period
            if end_period < start_period:
                start_period, end_period = end_period, start_period

            start_bound = _period_bounds(merged.get(start_period))
            end_bound = _period_bounds(merged.get(end_period))
            if start_bound[0] is None or end_bound[1] is None:
                _warn(
                    warnings,
                    f"课程 {pattern.kbid} 第 {week.value} 周缺少节次 {start_period}-{end_period} 的时间，已跳过",
                )
                continue

            base_id = f"{pattern.kbid}-{day.isoformat()}"
            count = id_counts.get(base_id, 0) + 1
            id_counts[base_id] = count
            instance_id = base_id if count == 1 else f"{base_id}-{count}"

            instances.append(
                CourseInstance(
                    instance_id=instance_id,
                    kbid=pattern.kbid,
                    kch=pattern.kch,
                    title=pattern.title,
                    teacher=pattern.teacher,
                    room=pattern.room,
                    weekday=pattern.weekday,
                    start_period=start_period,
                    end_period=end_period,
                    start_time=start_bound[0],
                    end_time=end_bound[1],
                    date=day,
                    week=week.value,
                )
            )

    instances.sort(key=lambda item: (item.date, item.start_time, item.title, item.kbid))
    return instances


def detect_term(patterns: Iterable[CoursePattern]) -> str:
    counts: dict[str, int] = {}
    for pattern in patterns:
        if pattern.xnxqdm:
            counts[pattern.xnxqdm] = counts.get(pattern.xnxqdm, 0) + 1
    if not counts:
        return ""
    return max(counts.items(), key=lambda item: (item[1], item[0]))[0]


def build_schedule(
    week_info: WeekInfo,
    periods: Mapping[int, Any] | None,
    patterns: Sequence[CoursePattern],
    fallback_periods: Mapping[int, Any] | None = None,
    warnings: list[str] | None = None,
) -> ScheduleData:
    merged = normalize_periods(fallback_periods)
    merged.update(normalize_periods(periods))
    instances = expand_instances(
        patterns, week_info, merged, warnings=warnings
    )
    return ScheduleData(
        week_info=week_info,
        periods=merged,
        patterns=list(patterns),
        instances=instances,
        term=detect_term(patterns),
        warnings=tuple(warnings or ()),
    )


def parse_schedule(
    week_payload: Mapping[str, Any],
    period_payload: Mapping[str, Any] | None,
    course_payload: Mapping[str, Any],
    fallback_periods: Mapping[int, Any] | None = None,
) -> ScheduleData:
    warnings: list[str] = []
    week_info = parse_week_info(week_payload, warnings)
    periods = parse_periods(period_payload, warnings) if period_payload else {}
    patterns = parse_courses(course_payload, warnings)
    return build_schedule(
        week_info, periods, patterns, fallback_periods, warnings
    )
