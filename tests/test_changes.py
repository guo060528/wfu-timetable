from __future__ import annotations

from changes import diff_meta, diff_patterns, earliest_week, format_weeks


def pattern(**overrides):
    data = {
        "kbid": "KB001",
        "kch": "C001",
        "kxh": "1",
        "xnxqdm": "2026-2027-1",
        "title": "通信原理",
        "teacher": "张鲁筠",
        "room": "7110",
        "room_code": "A07007110",
        "weekday": 2,
        "start_period": 1,
        "end_period": 2,
        "week_mask": "1111111011111111110000000",
    }
    data.update(overrides)
    return data


def test_first_run_establishes_baseline():
    assert diff_patterns(None, [pattern()]) == []


def test_added_course():
    changes = diff_patterns(
        [],
        [
            pattern(
                kbid="KB009",
                title="数据结构",
                weekday=4,
                start_period=3,
                end_period=4,
                room="机房",
            )
        ],
    )
    assert len(changes) == 1
    assert changes[0].kind == "added"
    assert changes[0].text == "新增 数据结构 周四3-4节 教室 机房"
    assert changes[0].week == 1


def test_removed_course():
    changes = diff_patterns([pattern()], [])
    assert len(changes) == 1
    assert changes[0].kind == "removed"
    assert changes[0].text == "删除 通信原理 周二1-2节"
    assert changes[0].week == 1


def test_room_change_text():
    changes = diff_patterns([pattern()], [pattern(room="7112")])
    assert len(changes) == 1
    assert changes[0].kind == "modified"
    assert changes[0].text == "通信原理 周二1-2节 教室 7110 → 7112"
    assert changes[0].fields == ("room",)


def test_teacher_change_text():
    changes = diff_patterns([pattern()], [pattern(teacher="李明")])
    assert changes[0].text == "通信原理 周二1-2节 教师 张鲁筠 → 李明"


def test_slot_change_text():
    changes = diff_patterns(
        [pattern()],
        [pattern(weekday=3, start_period=3, end_period=4)],
    )
    assert changes[0].text == "通信原理 周二1-2节 → 周三3-4节"
    assert changes[0].fields == ("weekday", "start_period", "end_period")


def test_mask_change_text():
    old_mask = "1" * 8 + "0" * 17
    changes = diff_patterns([pattern(week_mask=old_mask)], [pattern()])
    assert changes[0].text == "通信原理 周二1-2节 周次 1-8周 → 1-7、9-18周"
    assert changes[0].fields == ("week_mask",)


def test_unrelated_field_is_ignored():
    changes = diff_patterns([pattern()], [pattern(room_code="A07007112")])
    assert changes == []


def test_multiple_fields_are_joined():
    changes = diff_patterns(
        [pattern()], [pattern(room="7112", teacher="李明")]
    )
    assert (
        changes[0].text
        == "通信原理 周二1-2节 教室 7110 → 7112；教师 张鲁筠 → 李明"
    )


def test_earliest_week():
    assert earliest_week("0000000010000000000000000") == 9
    assert earliest_week("0" * 25) is None
    assert earliest_week("1" * 25, max_week=20) == 1


def test_format_weeks():
    assert format_weeks("1" * 8 + "0" * 17) == "1-8周"
    assert format_weeks("1111" + "0" + "111" + "0" * 17) == "1-4、6-8周"
    assert format_weeks("0" * 25) == "无"
    assert format_weeks("1" * 25, max_week=20) == "1-20周"


def _snapshot(week_start="2026-12-07", period_start="08:00"):
    return {
        "weeks": [
            {"value": 15, "start": week_start, "end": "2026-12-13"},
        ],
        "periods": {
            "1": {"start": period_start, "end": "08:50"},
        },
    }


def test_diff_meta_detects_week_and_period_changes():
    old = _snapshot()
    new = _snapshot(week_start="2026-12-08", period_start="08:10")
    assert diff_meta(old, new) == ["周次表已更新", "节次时间已更新"]


def test_diff_meta_unchanged():
    assert diff_meta(_snapshot(), _snapshot()) == []
    assert diff_meta(None, _snapshot()) == []
