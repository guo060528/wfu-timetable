"""按 KBID 比对两次课程模板，生成人类可读的变动描述。

只比较需求中约定的字段：KCM、SKLS、JSMC、SKXQ、KSJC、JSJC、SKZC。
节次表、周次表的变化只返回日志字符串，不产生通知。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from parser import WEEKDAY_CN, CoursePattern

COMPARE_FIELDS = (
    "title",
    "teacher",
    "room",
    "weekday",
    "start_period",
    "end_period",
    "week_mask",
)

FIELD_LABELS = {
    "title": "课程名",
    "teacher": "教师",
    "room": "教室",
    "weekday": "星期",
    "start_period": "开始节次",
    "end_period": "结束节次",
    "week_mask": "周次",
}


@dataclass(frozen=True)
class Change:
    kind: str  # added / removed / modified
    kbid: str
    title: str
    text: str
    week: int | None
    fields: tuple[str, ...] = ()


def _to_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _pick(mapping: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def _normalise_pattern(pattern: CoursePattern | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(pattern, CoursePattern):
        data: Mapping[str, Any] = pattern.public_dict()
    elif isinstance(pattern, Mapping):
        data = pattern
    else:
        raise TypeError(f"无法识别的课程模板类型：{type(pattern)!r}")

    return {
        "kbid": _text(_pick(data, "kbid", "KBID")),
        "kch": _text(_pick(data, "kch", "KCH")),
        "kxh": _text(_pick(data, "kxh", "KXH")),
        "xnxqdm": _text(_pick(data, "xnxqdm", "XNXQDM")),
        "title": _text(_pick(data, "title", "KCM")),
        "teacher": _text(_pick(data, "teacher", "SKLS")),
        "room": _text(_pick(data, "room", "JSMC")),
        "room_code": _text(_pick(data, "room_code", "JASH")),
        "weekday": _to_int(_pick(data, "weekday", "SKXQ")),
        "start_period": _to_int(_pick(data, "start_period", "KSJC")),
        "end_period": _to_int(_pick(data, "end_period", "JSJC")),
        "week_mask": _text(_pick(data, "week_mask", "SKZC")),
    }


def _index(patterns: Iterable[CoursePattern | Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for pattern in patterns:
        item = _normalise_pattern(pattern)
        if item["kbid"]:
            result[item["kbid"]] = item
    return result


def _sort_key(pattern: Mapping[str, Any]) -> tuple[int, int, str, str]:
    return (
        pattern.get("weekday") or 99,
        pattern.get("start_period") or 99,
        _text(pattern.get("title")),
        _text(pattern.get("kbid")),
    )


def format_weeks(mask: str, max_week: int | None = None) -> str:
    limit = len(mask) if max_week is None else min(len(mask), max_week)
    weeks = [index + 1 for index, flag in enumerate(mask[:limit]) if flag == "1"]
    if not weeks:
        return "无"

    ranges: list[str] = []
    start = previous = weeks[0]
    for week in weeks[1:]:
        if week == previous + 1:
            previous = week
            continue
        ranges.append(f"{start}" if start == previous else f"{start}-{previous}")
        start = previous = week
    ranges.append(f"{start}" if start == previous else f"{start}-{previous}")
    return "、".join(ranges) + "周"


def earliest_week(mask: str, max_week: int | None = None) -> int | None:
    limit = len(mask) if max_week is None else min(len(mask), max_week)
    for index, flag in enumerate(mask[:limit]):
        if flag == "1":
            return index + 1
    return None


def _slot(pattern: Mapping[str, Any]) -> str:
    weekday = WEEKDAY_CN.get(pattern.get("weekday"), "周?")
    return f"{weekday}{pattern.get('start_period')}-{pattern.get('end_period')}节"


def _added_text(pattern: Mapping[str, Any]) -> str:
    text = f"新增 {pattern['title']} {_slot(pattern)}"
    if pattern["room"]:
        text += f" 教室 {pattern['room']}"
    return text


def _removed_text(pattern: Mapping[str, Any]) -> str:
    return f"删除 {pattern['title']} {_slot(pattern)}"


def _modified_text(
    old: Mapping[str, Any],
    new: Mapping[str, Any],
    max_week: int | None,
) -> tuple[str, tuple[str, ...]] | None:
    title = new["title"] or old["title"]
    old_slot = _slot(old)
    new_slot = _slot(new)

    slot_changed = (
        old["weekday"] != new["weekday"]
        or old["start_period"] != new["start_period"]
        or old["end_period"] != new["end_period"]
    )
    base_slot = f"{old_slot} → {new_slot}" if slot_changed else new_slot

    clauses: list[str] = []
    fields: list[str] = []

    if old["title"] != new["title"]:
        clauses.append(
            f"课程名 {old['title'] or '未填'} → {new['title'] or '未填'}"
        )
        fields.append("title")

    if old["room"] != new["room"]:
        clauses.append(f"教室 {old['room'] or '未填'} → {new['room'] or '未填'}")
        fields.append("room")

    if old["teacher"] != new["teacher"]:
        clauses.append(
            f"教师 {old['teacher'] or '未填'} → {new['teacher'] or '未填'}"
        )
        fields.append("teacher")

    if slot_changed:
        fields.extend(
            field
            for field in ("weekday", "start_period", "end_period")
            if old[field] != new[field]
        )

    if old["week_mask"] != new["week_mask"]:
        clauses.append(
            f"周次 {format_weeks(old['week_mask'], max_week)} → "
            f"{format_weeks(new['week_mask'], max_week)}"
        )
        fields.append("week_mask")

    if not clauses and not slot_changed:
        return None

    text = f"{title} {base_slot}"
    if clauses:
        text += " " + "；".join(clauses)
    return text, tuple(fields)


def diff_patterns(
    old_patterns: Sequence[CoursePattern | Mapping[str, Any]] | None,
    new_patterns: Sequence[CoursePattern | Mapping[str, Any]],
    max_week: int | None = None,
) -> list[Change]:
    """old_patterns 为 None 表示首次运行：只建立基线，不产生通知。"""
    if old_patterns is None:
        return []

    old_map = _index(old_patterns)
    new_map = _index(new_patterns)
    changes: list[Change] = []

    for kbid in sorted(set(new_map) - set(old_map), key=lambda key: _sort_key(new_map[key])):
        pattern = new_map[kbid]
        changes.append(
            Change(
                kind="added",
                kbid=kbid,
                title=pattern["title"],
                text=_added_text(pattern),
                week=earliest_week(pattern["week_mask"], max_week),
            )
        )

    for kbid in sorted(set(old_map) - set(new_map), key=lambda key: _sort_key(old_map[key])):
        pattern = old_map[kbid]
        changes.append(
            Change(
                kind="removed",
                kbid=kbid,
                title=pattern["title"],
                text=_removed_text(pattern),
                week=earliest_week(pattern["week_mask"], max_week),
            )
        )

    for kbid in sorted(set(old_map) & set(new_map), key=lambda key: _sort_key(new_map[key])):
        old = old_map[kbid]
        new = new_map[kbid]
        result = _modified_text(old, new, max_week)
        if result is None:
            continue
        text, fields = result
        changes.append(
            Change(
                kind="modified",
                kbid=kbid,
                title=new["title"] or old["title"],
                text=text,
                week=earliest_week(new["week_mask"], max_week),
                fields=fields,
            )
        )

    return changes


def _snapshot_week_signature(snapshot: Mapping[str, Any]) -> tuple[tuple[int, str, str], ...]:
    weeks = snapshot.get("weeks")
    if not isinstance(weeks, list):
        return ()
    signature: list[tuple[int, str, str]] = []
    for week in weeks:
        if not isinstance(week, Mapping):
            continue
        value = _to_int(week.get("value"))
        if value is None:
            continue
        signature.append(
            (value, _text(week.get("start") or week.get("ks")), _text(week.get("end") or week.get("js")))
        )
    return tuple(sorted(signature))


def _snapshot_period_signature(snapshot: Mapping[str, Any]) -> tuple[tuple[int, str, str], ...]:
    periods = snapshot.get("periods")
    if not isinstance(periods, Mapping):
        return ()
    signature: list[tuple[int, str, str]] = []
    for key, value in periods.items():
        index = _to_int(key)
        if index is None:
            continue
        if isinstance(value, Mapping):
            start = _text(value.get("start") or value.get("KSSJ"))
            end = _text(value.get("end") or value.get("JSSJ"))
        elif isinstance(value, (list, tuple)) and len(value) >= 2:
            start, end = _text(value[0]), _text(value[1])
        else:
            continue
        signature.append((index, start, end))
    return tuple(sorted(signature))


def diff_meta(
    old_snapshot: Mapping[str, Any] | None,
    new_snapshot: Mapping[str, Any] | None,
) -> list[str]:
    """周次表/节次表变化只写日志，不触发通知。"""
    if not old_snapshot or not new_snapshot:
        return []
    logs: list[str] = []
    if _snapshot_week_signature(old_snapshot) != _snapshot_week_signature(new_snapshot):
        logs.append("周次表已更新")
    if _snapshot_period_signature(old_snapshot) != _snapshot_period_signature(new_snapshot):
        logs.append("节次时间已更新")
    return logs
