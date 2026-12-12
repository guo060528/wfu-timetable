"""刷新流水线与后台线程。

GUI 无关的 part（文件落盘、变动比对、首次基线、互斥闸门）都在这里，
方便用 mock 的 FetchResult 直接测试；QThread 只是薄壳。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Mapping

from PySide6.QtCore import QThread, Signal

import paths
from changes import Change, diff_meta, diff_patterns
from exporter import (
    append_changes,
    load_json,
    snapshot_document,
    write_ics,
    write_schedule,
    write_snapshot,
)
from fetcher import FetchResult, FetchStatus
from parser import (
    CourseInstance,
    Period,
    ScheduleData,
    Week,
    WeekInfo,
)


@dataclass(frozen=True)
class Storage:
    """可注入的数据文件位置，测试时指向 tmp_path。"""

    schedule: Path = paths.SCHEDULE_PATH
    snapshot: Path = paths.SNAPSHOT_PATH
    ics: Path = paths.ICS_PATH
    changes: Path = paths.CHANGES_LOG_PATH


@dataclass(frozen=True)
class RefreshOutcome:
    status: FetchStatus
    message: str
    data: ScheduleData | None = None
    changes: tuple[Change, ...] = ()
    meta_logs: tuple[str, ...] = ()
    baseline: bool = False
    fetched_at: datetime | None = None
    warnings: tuple[str, ...] = ()
    wrote: bool = False

    @property
    def ok(self) -> bool:
        return self.status is FetchStatus.OK and self.data is not None


def _old_snapshot(storage: Storage) -> dict[str, Any] | None:
    document = load_json(storage.snapshot)
    return document if isinstance(document, dict) else None


def _old_patterns(document: Mapping[str, Any] | None) -> list[Mapping[str, Any]] | None:
    if document is None:
        return None
    rows = document.get("patterns")
    return list(rows) if isinstance(rows, list) else []


def process_fetch(
    result: FetchResult,
    storage: Storage | None = None,
    now: datetime | None = None,
    max_week: int | None = None,
) -> RefreshOutcome:
    """把一次抓取结果落盘；失败时绝不覆盖旧文件。"""
    target = storage or Storage()
    if result.status is not FetchStatus.OK or result.data is None:
        return RefreshOutcome(
            status=result.status,
            message=result.message,
            fetched_at=result.fetched_at,
            warnings=tuple(result.warnings),
        )

    data = result.data
    old = _old_snapshot(target)
    old_patterns = _old_patterns(old)
    old_term = str(old.get("term") or "") if old else ""
    new_term = str(data.term or "")

    # 首次运行（无 snapshot）或学期变化：只建立基线，不把全部课程当新增。
    baseline = old_patterns is None or bool(
        old_term and new_term and old_term != new_term
    )
    changes: tuple[Change, ...] = ()
    if not baseline:
        changes = tuple(diff_patterns(old_patterns, data.patterns, max_week))

    new_document = snapshot_document(data, now)
    meta_logs = tuple(diff_meta(old, new_document)) if old else ()

    write_schedule(target.schedule, data, now)
    write_snapshot(target.snapshot, data, now)
    write_ics(target.ics, data.instances, now)
    if changes:
        append_changes(target.changes, changes, now)

    return RefreshOutcome(
        status=FetchStatus.OK,
        message=result.message,
        data=data,
        changes=changes,
        meta_logs=meta_logs,
        baseline=baseline,
        fetched_at=result.fetched_at,
        warnings=tuple(result.warnings),
        wrote=True,
    )


class RefreshGate:
    """同一时间只允许一个刷新任务；重复触发直接忽略。"""

    def __init__(self) -> None:
        self._busy = False

    @property
    def busy(self) -> bool:
        return self._busy

    def acquire(self) -> bool:
        if self._busy:
            return False
        self._busy = True
        return True

    def release(self) -> None:
        self._busy = False


def build_change_map(changes: Any) -> dict[str, str]:
    """kbid -> 变动描述，供课表卡片红点与悬停提示使用。"""
    result: dict[str, str] = {}
    for change in changes:
        kbid = str(getattr(change, "kbid", "") or "")
        if not kbid:
            continue
        text = str(getattr(change, "text", "") or "")
        if not text:
            continue
        if kbid in result:
            result[kbid] += "；" + text
        else:
            result[kbid] = text
    return result


class RefreshWorker(QThread):
    completed = Signal(object)

    def __init__(
        self,
        fetch: Callable[[], FetchResult],
        storage: Storage | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self._fetch = fetch
        self._storage = storage or Storage()

    def run(self) -> None:  # noqa: D401
        try:
            result = self._fetch()
        except Exception as exc:  # 后台线程不能把异常抛给 Qt
            result = FetchResult(
                FetchStatus.BAD_RESPONSE,
                f"刷新失败：{type(exc).__name__}",
                fetched_at=datetime.now(),
            )
        outcome = process_fetch(result, self._storage)
        self.completed.emit(outcome)


class LoginWorker(QThread):
    completed = Signal(object)

    def __init__(self, login: Callable[[], Any], parent: Any = None) -> None:
        super().__init__(parent)
        self._login = login

    def run(self) -> None:  # noqa: D401
        try:
            result = self._login()
        except Exception as exc:
            from fetcher import LoginResult, LoginStatus

            result = LoginResult(
                LoginStatus.FAILED,
                f"登录失败：{type(exc).__name__}",
            )
        self.completed.emit(result)


# ---------------------------------------------------------------------------
# 本地课表读取（启动时先显示旧数据，不联网）
# ---------------------------------------------------------------------------


def load_local_schedule(path: str | Path | None = None) -> ScheduleData | None:
    document = load_json(path if path is not None else paths.SCHEDULE_PATH)
    if not document:
        return None

    weeks: list[Week] = []
    for row in document.get("weeks", []):
        try:
            weeks.append(
                Week(
                    value=int(row["value"]),
                    name=str(row.get("name") or f"第{row['value']}周"),
                    start=date.fromisoformat(str(row["start"])),
                    end=date.fromisoformat(str(row["end"])),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    if not weeks:
        return None

    periods: dict[int, Period] = {}
    for key, row in (document.get("periods") or {}).items():
        try:
            index = int(key)
            periods[index] = Period(
                index=index,
                start=str(row.get("start", "")),
                end=str(row.get("end", "")),
            )
        except (TypeError, ValueError):
            continue

    instances: list[CourseInstance] = []
    for row in document.get("courses", []):
        try:
            instances.append(
                CourseInstance(
                    instance_id=str(row.get("id", "")),
                    kbid=str(row.get("kbid", "")),
                    kch=str(row.get("kch", "")),
                    title=str(row.get("title", "")),
                    teacher=str(row.get("teacher", "")),
                    room=str(row.get("room", "")),
                    weekday=int(row.get("weekday", 0)),
                    start_period=int(row.get("start_period", 0)),
                    end_period=int(row.get("end_period", 0)),
                    start_time=str(row.get("start_time", "")),
                    end_time=str(row.get("end_time", "")),
                    date=date.fromisoformat(str(row.get("date", ""))),
                    week=int(row.get("week", 0)),
                )
            )
        except (TypeError, ValueError):
            continue

    this_week = document.get("this_week")
    try:
        this_week = int(this_week) if this_week is not None else None
    except (TypeError, ValueError):
        this_week = None

    return ScheduleData(
        week_info=WeekInfo(this_week=this_week, weeks=tuple(weeks)),
        periods=periods,
        patterns=[],
        instances=instances,
        term=str(document.get("term", "")),
    )