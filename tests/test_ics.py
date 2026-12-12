from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from exporter import build_ics, schedule_document, snapshot_document, write_ics
from parser import CourseInstance, parse_schedule

NOW = datetime(2026, 12, 11, 8, 0, tzinfo=timezone(timedelta(hours=8)))


def _instance(**overrides):
    data = {
        "instance_id": "KB001-2026-12-08",
        "kbid": "KB001",
        "kch": "C001",
        "title": "通信原理",
        "teacher": "张鲁筠",
        "room": "7110",
        "weekday": 2,
        "start_period": 1,
        "end_period": 2,
        "start_time": "08:00",
        "end_time": "09:50",
        "date": date(2026, 12, 8),
        "week": 15,
    }
    data.update(overrides)
    return CourseInstance(**data)


def test_event_count_matches_instances(parsed_schedule):
    ics = build_ics(parsed_schedule.instances, now=NOW)
    assert ics.count("BEGIN:VEVENT") == len(parsed_schedule.instances)
    assert ics.count("END:VEVENT") == len(parsed_schedule.instances)


def test_uid_is_kbid_plus_date_and_stable(parsed_schedule):
    first = build_ics(parsed_schedule.instances, now=NOW)
    second = build_ics(
        parsed_schedule.instances,
        now=datetime(2027, 1, 1, tzinfo=timezone.utc),
    )
    assert "UID:KB001-20261208@wfu-timetable" in first
    uids_first = [line for line in first.split("\r\n") if line.startswith("UID:")]
    uids_second = [line for line in second.split("\r\n") if line.startswith("UID:")]
    assert uids_first == uids_second
    assert len(uids_first) == len(set(uids_first))


def test_timezone_and_event_times(parsed_schedule):
    ics = build_ics(parsed_schedule.instances, now=NOW)
    assert "TZID:Asia/Shanghai" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261208T080000" in ics
    assert "DTEND;TZID=Asia/Shanghai:20261208T095000" in ics
    assert "DTSTAMP:20261211T000000Z" in ics


def test_text_escaping():
    ics = build_ics(
        [
            _instance(
                title="通信,原理;A\\B",
                room="教;室",
                teacher="张,三",
            )
        ],
        now=NOW,
    )
    assert "SUMMARY:通信\\,原理\\;A\\\\B" in ics
    assert "LOCATION:教\\;室" in ics
    unfolded = ics.replace("\r\n ", "")
    assert (
        "DESCRIPTION:教师：张\\,三\\n节次：第1-2节\\n周次：第15周\\n课程代码：C001"
        in unfolded
    )


def test_lines_are_folded_to_75_octets():
    ics = build_ics(
        [_instance(title="超长课程名" * 20, room="很长的教室名称" * 10)],
        now=NOW,
    )
    for line in ics.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75
    assert "\r\n " in ics


def test_no_student_id_in_ics_or_json(week_payload, period_payload, course_payload):
    sentinel = "202412345678"
    for item in course_payload["data"]:
        item["XH"] = sentinel
    data = parse_schedule(week_payload, period_payload, course_payload)
    ics = build_ics(data.instances, now=NOW)
    schedule_text = json.dumps(schedule_document(data, NOW), ensure_ascii=False)
    snapshot_text = json.dumps(snapshot_document(data, NOW), ensure_ascii=False)
    for blob in (ics, schedule_text, snapshot_text):
        assert sentinel not in blob
        assert "XH" not in blob


def test_schedule_document_shape(parsed_schedule):
    document = schedule_document(parsed_schedule, NOW)
    assert document["schema"] == 1
    assert document["term"] == "2026-2027-1"
    assert document["this_week"] == 15
    assert len(document["weeks"]) == 20
    assert len(document["courses"]) == len(parsed_schedule.instances)
    week15 = next(
        item
        for item in document["courses"]
        if item["kbid"] == "KB001" and item["week"] == 15
    )
    assert week15["date"] == "2026-12-08"
    assert week15["start_time"] == "08:00"


def test_write_ics_uses_crlf(tmp_path):
    target = tmp_path / "schedule.ics"
    write_ics(target, [_instance()], now=NOW)
    data = target.read_bytes()
    assert data.startswith(b"BEGIN:VCALENDAR\r\n")
    assert data.endswith(b"END:VCALENDAR\r\n")
    assert data.count(b"\n") == data.count(b"\r\n")
