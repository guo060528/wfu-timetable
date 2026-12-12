"""刷新流水线 mock 测试：成功 / 登录失效 / 网络错误 / 互斥 / 基线。"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from changes import Change
from controller import (
    RefreshGate,
    Storage,
    build_change_map,
    process_fetch,
)
from fetcher import FetchResult, FetchStatus
from notifier import build_change_notification
from parser import (
    CoursePattern,
    Period,
    Week,
    WeekInfo,
    build_schedule,
)

NOW = datetime(2026, 12, 8, 10, 30)


def make_data(room: str = "7110", term: str = "2026-2027-1"):
    start = date(2026, 9, 7)
    weeks = tuple(
        Week(
            value=index,
            name=f"第{index}周",
            start=start + timedelta(days=7 * (index - 1)),
            end=start + timedelta(days=7 * (index - 1) + 6),
        )
        for index in range(1, 5)
    )
    periods = {
        1: Period(index=1, start="08:00", end="08:50"),
        2: Period(index=2, start="09:00", end="09:50"),
    }
    pattern = CoursePattern(
        kbid="K1",
        kch="C1",
        title="通信原理",
        weekday=1,
        start_period=1,
        end_period=2,
        week_mask="1111",
        teacher="张老师",
        room=room,
        xnxqdm=term,
    )
    return build_schedule(
        WeekInfo(this_week=1, weeks=weeks),
        periods,
        [pattern],
        fallback_periods={index: (item.start, item.end) for index, item in periods.items()},
    )


def storage(tmp_path) -> Storage:
    return Storage(
        schedule=tmp_path / "schedule.json",
        snapshot=tmp_path / "snapshot.json",
        ics=tmp_path / "schedule.ics",
        changes=tmp_path / "changes.log",
    )


def ok_result(data) -> FetchResult:
    return FetchResult(FetchStatus.OK, "刷新成功", data=data, fetched_at=NOW)


def test_first_run_is_baseline_and_does_not_notify(tmp_path):
    target = storage(tmp_path)
    outcome = process_fetch(ok_result(make_data()), target, now=NOW)

    assert outcome.ok and outcome.wrote
    assert outcome.baseline is True
    assert outcome.changes == ()
    assert target.schedule.exists()
    assert target.snapshot.exists()
    assert target.ics.exists()
    assert not target.changes.exists()


def test_second_identical_refresh_has_no_changes(tmp_path):
    target = storage(tmp_path)
    process_fetch(ok_result(make_data()), target, now=NOW)
    outcome = process_fetch(ok_result(make_data()), target, now=NOW)

    assert outcome.baseline is False
    assert outcome.changes == ()
    assert not target.changes.exists()


def test_modified_room_is_written_to_change_log(tmp_path):
    target = storage(tmp_path)
    process_fetch(ok_result(make_data()), target, now=NOW)
    outcome = process_fetch(ok_result(make_data(room="7111")), target, now=NOW)

    assert outcome.baseline is False
    assert len(outcome.changes) == 1
    change = outcome.changes[0]
    assert change.kind == "modified"
    assert "7110" in change.text and "7111" in change.text
    assert change.week == 1
    assert target.changes.exists()
    assert "7111" in target.changes.read_text(encoding="utf-8")


def test_auth_required_never_overwrites_old_files(tmp_path):
    target = storage(tmp_path)
    target.schedule.write_text("old-data", encoding="utf-8")
    result = FetchResult(FetchStatus.AUTH_REQUIRED, "登录已失效", fetched_at=NOW)

    outcome = process_fetch(result, target, now=NOW)

    assert outcome.ok is False
    assert outcome.wrote is False
    assert outcome.changes == ()
    assert target.schedule.read_text(encoding="utf-8") == "old-data"
    assert not target.snapshot.exists()
    assert not target.changes.exists()


def test_network_error_keeps_previous_snapshot(tmp_path):
    target = storage(tmp_path)
    process_fetch(ok_result(make_data()), target, now=NOW)
    before = target.snapshot.read_text(encoding="utf-8")

    result = FetchResult(FetchStatus.NETWORK_ERROR, "请求超时", fetched_at=NOW)
    outcome = process_fetch(result, target, now=NOW)

    assert outcome.status is FetchStatus.NETWORK_ERROR
    assert outcome.wrote is False
    assert target.snapshot.read_text(encoding="utf-8") == before


def test_term_change_rebuilds_baseline(tmp_path):
    target = storage(tmp_path)
    process_fetch(ok_result(make_data(term="2025-2026-2")), target, now=NOW)

    outcome = process_fetch(ok_result(make_data(term="2026-2027-1", room="7111")), target, now=NOW)

    assert outcome.baseline is True
    assert outcome.changes == ()
    assert not target.changes.exists()


def test_refresh_gate_is_mutually_exclusive():
    gate = RefreshGate()
    assert gate.acquire() is True
    assert gate.acquire() is False
    gate.release()
    assert gate.acquire() is True


def test_change_map_and_notification_text():
    changes = [
        Change("added", "K1", "通信原理", "新增 通信原理 周一1-2节", 1),
        Change("modified", "K2", "数字电路", "数字电路 周二3-4节", 3),
        Change("removed", "K3", "大学物理", "删除 大学物理 周三3-4节", 15),
        Change("modified", "K4", "高等数学", "高等数学 周二5-6节", 16),
    ]
    mapping = build_change_map(changes)
    assert mapping["K2"] == "数字电路 周二3-4节"

    title, body = build_change_notification(changes)
    assert title == "课程表有变动"
    assert "等共 4 条" in body
    assert len(body.splitlines()) == 4
    assert "新增 通信原理" in body