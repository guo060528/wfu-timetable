"""JSON / ICS / changes.log 的写出与读取。

所有写出都是原子的；ICS 使用 CRLF、UTF-8、Asia/Shanghai 时区，
UID 由 KBID + 日期组成，重复导出不会产生重复事件。
"""

from __future__ import annotations

import json
import logging
from collections import deque
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import paths
from changes import Change
from parser import CourseInstance, ScheduleData

LOG = logging.getLogger(__name__)

SCHEMA_VERSION = 1
ICS_TZID = "Asia/Shanghai"
ICS_PRODID = "-//WFU Timetable//CN"


def _now_iso(now: datetime | None = None) -> str:
    current = now or datetime.now().astimezone()
    if current.tzinfo is None:
        current = current.astimezone()
    return current.isoformat(timespec="seconds")


def _document_common(data: ScheduleData, now: datetime | None) -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "updated_at": _now_iso(now),
        "term": data.term,
        "this_week": data.week_info.this_week,
        "weeks": [
            {
                "value": week.value,
                "name": week.name,
                "start": week.start.isoformat(),
                "end": week.end.isoformat(),
            }
            for week in data.week_info.weeks
        ],
        "periods": {
            str(index): {"start": period.start, "end": period.end}
            for index, period in sorted(data.periods.items())
        },
    }


def schedule_document(data: ScheduleData, now: datetime | None = None) -> dict[str, Any]:
    document = _document_common(data, now)
    document["courses"] = [instance.public_dict() for instance in data.instances]
    return document


def snapshot_document(data: ScheduleData, now: datetime | None = None) -> dict[str, Any]:
    document = _document_common(data, now)
    document["patterns"] = [pattern.public_dict() for pattern in data.patterns]
    document["warnings"] = list(data.warnings)
    return document


def write_schedule(
    path: str | Path,
    data: ScheduleData,
    now: datetime | None = None,
) -> None:
    document = schedule_document(data, now)
    paths.atomic_write_text(
        path, json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    )


def write_snapshot(
    path: str | Path,
    data: ScheduleData,
    now: datetime | None = None,
) -> None:
    document = snapshot_document(data, now)
    paths.atomic_write_text(
        path, json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    )


def load_json(path: str | Path) -> dict[str, Any] | None:
    """读取 JSON；文件不存在或坏掉时返回 None，不覆盖旧数据。"""
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except OSError as exc:
        LOG.warning("读取 %s 失败：%s", target.name, exc.__class__.__name__)
        return None
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        LOG.warning("%s 不是合法 JSON，已忽略", target.name)
        return None
    return parsed if isinstance(parsed, dict) else None


# ---------------------------------------------------------------------------
# ICS
# ---------------------------------------------------------------------------


def _escape_ics_text(value: str) -> str:
    text = value.replace("\\", "\\\\")
    text = text.replace(";", "\\;")
    text = text.replace(",", "\\,")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    return text


def _fold_line(line: str) -> str:
    """按 RFC 5545 折行：每行不超过 75 个 UTF-8 字节。"""
    if len(line.encode("utf-8")) <= 75:
        return line

    parts: list[str] = []
    current: list[str] = []
    size = 0
    for char in line:
        char_size = len(char.encode("utf-8"))
        if size + char_size > 75:
            parts.append("".join(current))
            current = [" ", char]
            size = 1 + char_size
        else:
            current.append(char)
            size += char_size
    parts.append("".join(current))
    return "\r\n".join(parts)


def _ics_datetime(day: date, hhmm: str) -> str | None:
    try:
        hour_text, minute_text = hhmm.split(":")
        hour = int(hour_text)
        minute = int(minute_text)
    except (AttributeError, ValueError):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{day:%Y%m%d}T{hour:02d}{minute:02d}00"


def _utc_stamp(now: datetime | None) -> str:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def build_ics(
    instances: Sequence[CourseInstance],
    now: datetime | None = None,
) -> str:
    stamp = _utc_stamp(now)
    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{ICS_PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:潍坊学院课程表",
        f"X-WR-TIMEZONE:{ICS_TZID}",
        "BEGIN:VTIMEZONE",
        f"TZID:{ICS_TZID}",
        "BEGIN:STANDARD",
        "DTSTART:19700101T000000",
        "TZOFFSETFROM:+0800",
        "TZOFFSETTO:+0800",
        "TZNAME:CST",
        "END:STANDARD",
        "END:VTIMEZONE",
    ]

    uid_counts: dict[str, int] = {}
    ordered = sorted(
        instances,
        key=lambda item: (item.date, item.start_time, item.title, item.kbid),
    )

    for instance in ordered:
        start = _ics_datetime(instance.date, instance.start_time)
        end = _ics_datetime(instance.date, instance.end_time)
        if start is None or end is None:
            LOG.warning("课程 %s 的时间非法，已从 ICS 跳过", instance.kbid)
            continue

        base_uid = (
            f"{instance.kbid}-{instance.date.strftime('%Y%m%d')}@wfu-timetable"
        )
        count = uid_counts.get(base_uid, 0) + 1
        uid_counts[base_uid] = count
        uid = base_uid
        if count > 1:
            uid = (
                f"{instance.kbid}-{instance.date.strftime('%Y%m%d')}-{count}"
                "@wfu-timetable"
            )

        description_parts: list[str] = []
        if instance.teacher:
            description_parts.append(f"教师：{instance.teacher}")
        description_parts.append(
            f"节次：第{instance.start_period}-{instance.end_period}节"
        )
        description_parts.append(f"周次：第{instance.week}周")
        if instance.kch:
            description_parts.append(f"课程代码：{instance.kch}")
        description = "\n".join(description_parts)

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{stamp}",
                f"DTSTART;TZID={ICS_TZID}:{start}",
                f"DTEND;TZID={ICS_TZID}:{end}",
                f"SUMMARY:{_escape_ics_text(instance.title or '未命名课程')}",
            ]
        )
        if instance.room:
            lines.append(f"LOCATION:{_escape_ics_text(instance.room)}")
        lines.append(f"DESCRIPTION:{_escape_ics_text(description)}")
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    folded = [_fold_line(line) for line in lines]
    return "\r\n".join(folded) + "\r\n"


def write_ics(
    path: str | Path,
    instances: Sequence[CourseInstance],
    now: datetime | None = None,
) -> None:
    text = build_ics(instances, now)
    paths.atomic_write_bytes(path, text.encode("utf-8"))


# ---------------------------------------------------------------------------
# 变动日志
# ---------------------------------------------------------------------------


def append_changes(
    path: str | Path,
    changes: Iterable[Change],
    now: datetime | None = None,
) -> None:
    items = list(changes)
    if not items:
        return

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    timestamp = _now_iso(now)
    with target.open("a", encoding="utf-8", newline="\n") as handle:
        for change in items:
            record = {
                "ts": timestamp,
                "type": change.kind,
                "kbid": change.kbid,
                "title": change.title,
                "text": change.text,
                "week": change.week,
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_recent_changes(
    path: str | Path, limit: int = 50
) -> list[dict[str, Any]]:
    target = Path(path)
    if limit <= 0:
        return []
    records: deque[dict[str, Any]] = deque(maxlen=limit)
    try:
        with target.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                if isinstance(record, dict):
                    records.append(record)
    except FileNotFoundError:
        return []
    except OSError:
        LOG.warning("读取 changes.log 失败")
        return []
    return list(reversed(records))


def changes_log_text(changes: Sequence[Change]) -> str:
    """给日志/调试用的纯文本，不用于通知。"""
    return "\n".join(f"{change.kind} {change.text}" for change in changes)
