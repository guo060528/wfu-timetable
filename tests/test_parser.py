from __future__ import annotations

import copy
import json
from datetime import date

import pytest

from parser import (
    ApiError,
    AuthError,
    CoursePattern,
    PayloadError,
    build_schedule,
    check_api_response,
    expand_instances,
    is_auth_failure_payload,
    parse_courses,
    parse_json_body,
    parse_periods,
    parse_week_info,
)


def test_parse_week_info_reads_all_weeks(week_payload):
    info = parse_week_info(week_payload)
    assert len(info.weeks) == 20
    assert info.this_week == 15
    assert info.weeks[14].value == 15
    assert info.weeks[14].start == date(2026, 12, 7)
    assert info.weeks[14].end == date(2026, 12, 13)
    assert info.weeks[-1].start == date(2027, 1, 11)
    assert info.current_week(date(2026, 12, 11)) == 15


def test_parse_week_info_skips_bad_rows(week_payload):
    payload = copy.deepcopy(week_payload)
    payload["data"]["weeks"].append(copy.deepcopy(payload["data"]["weeks"][14]))
    payload["data"]["weeks"].append(
        {"name": "bad", "value": 21, "ks": "not-a-date", "js": "2027-01-01"}
    )
    warnings: list[str] = []
    info = parse_week_info(payload, warnings)
    assert len(info.weeks) == 20
    assert len(warnings) == 2


def test_parse_periods(period_payload):
    periods = parse_periods(period_payload)
    assert len(periods) == 10
    assert periods[1].start == "08:00"
    assert periods[1].end == "08:50"
    assert periods[2].end == "09:50"
    assert periods[5].start == "14:40"


def test_parse_periods_skips_bad_entries(period_payload):
    payload = copy.deepcopy(period_payload)
    payload["data"].append({"JCDM": "x", "KSSJ": "08:00", "JSSJ": "08:50"})
    payload["data"].append({"JCDM": "11", "KSSJ": "25:00", "JSSJ": "26:00"})
    warnings: list[str] = []
    periods = parse_periods(payload, warnings)
    assert len(periods) == 10
    assert len(warnings) == 2


def test_parse_courses_never_reads_xh(course_payload):
    payload = copy.deepcopy(course_payload)
    sentinel = "202412345678"
    for item in payload["data"]:
        item["XH"] = sentinel
    patterns = parse_courses(payload)
    blob = json.dumps([item.public_dict() for item in patterns], ensure_ascii=False)
    assert sentinel not in blob
    assert "XH" not in blob
    assert patterns[0].title == "通信原理"


def test_parse_courses_skips_invalid_rows(course_payload):
    payload = copy.deepcopy(course_payload)
    payload["data"].append(
        {"KBID": "", "KCM": "无 ID", "SKXQ": "1", "KSJC": "1", "JSJC": "2", "SKZC": "1"}
    )
    payload["data"].append(
        {"KBID": "BAD1", "KCM": "坏星期", "SKXQ": "9", "KSJC": "1", "JSJC": "2", "SKZC": "1"}
    )
    payload["data"].append(
        {"KBID": "BAD2", "KCM": "坏掩码", "SKXQ": "1", "KSJC": "1", "JSJC": "2", "SKZC": "11x"}
    )
    warnings: list[str] = []
    patterns = parse_courses(payload, warnings)
    assert len(patterns) == 4
    assert len(warnings) == 3


def test_parse_courses_deduplicates_kbid(course_payload):
    payload = copy.deepcopy(course_payload)
    duplicate = copy.deepcopy(payload["data"][0])
    duplicate["KCM"] = "重复课程"
    payload["data"].append(duplicate)
    warnings: list[str] = []
    patterns = parse_courses(payload, warnings)
    assert len(patterns) == 4
    assert patterns[0].title == "通信原理"
    assert any("重复" in warning for warning in warnings)


def test_parse_courses_handles_null_optional_fields(course_payload):
    payload = copy.deepcopy(course_payload)
    payload["data"][0]["JSMC"] = None
    payload["data"][0]["SKLS"] = None
    payload["data"][0]["KXH"] = None
    patterns = parse_courses(payload)
    assert patterns[0].room == ""
    assert patterns[0].teacher == ""
    assert patterns[0].kxh == ""


def test_expand_communications_pattern(parsed_schedule):
    comm = [item for item in parsed_schedule.instances if item.kbid == "KB001"]
    assert [item.week for item in comm] == list(range(1, 8)) + list(range(9, 19))
    assert len(comm) == 17
    week15 = next(item for item in comm if item.week == 15)
    assert week15.date == date(2026, 12, 8)
    assert week15.start_time == "08:00"
    assert week15.end_time == "09:50"
    assert week15.title == "通信原理"
    assert week15.room == "7110"


def test_expand_monday_week_one(parsed_schedule):
    math = [item for item in parsed_schedule.instances if item.kbid == "KB002"]
    assert len(math) == 20
    assert math[0].date == date(2026, 8, 31)
    assert math[-1].date == date(2027, 1, 11)
    assert (math[0].start_time, math[0].end_time) == ("10:10", "12:00")


def test_expand_sunday_week_15(week_payload, period_payload):
    info = parse_week_info(week_payload)
    periods = parse_periods(period_payload)
    pattern = CoursePattern(
        kbid="KBSUN",
        title="周日课",
        weekday=7,
        start_period=1,
        end_period=2,
        week_mask="0" * 14 + "1" + "0" * 10,
    )
    instances = expand_instances([pattern], info, periods)
    assert len(instances) == 1
    assert instances[0].date == date(2026, 12, 13)


def test_mask_bits_beyond_weeks_are_ignored(week_payload, period_payload):
    info = parse_week_info(week_payload)
    periods = parse_periods(period_payload)
    pattern = CoursePattern(
        kbid="KBLONG",
        title="长掩码",
        weekday=1,
        start_period=1,
        end_period=2,
        week_mask="1" * 25,
    )
    warnings: list[str] = []
    data = build_schedule(info, periods, [pattern], warnings=warnings)
    assert len(data.instances) == 20
    assert data.instances[-1].date == date(2027, 1, 11)
    assert warnings == []


def test_period_fallback_is_used(week_payload):
    info = parse_week_info(week_payload)
    pattern = CoursePattern(
        kbid="KBFALL",
        title="回退课",
        weekday=2,
        start_period=1,
        end_period=2,
        week_mask="0" * 14 + "1" + "0" * 10,
    )
    fallback = {1: ("08:00", "08:50"), 2: ("09:00", "09:50")}
    instances = expand_instances([pattern], info, {}, fallback_periods=fallback)
    assert len(instances) == 1
    assert instances[0].start_time == "08:00"
    assert instances[0].end_time == "09:50"


def test_missing_period_skips_instance(week_payload):
    info = parse_week_info(week_payload)
    pattern = CoursePattern(
        kbid="KBMISS",
        title="缺节次",
        weekday=2,
        start_period=1,
        end_period=2,
        week_mask="0" * 14 + "1" + "0" * 10,
    )
    warnings: list[str] = []
    instances = expand_instances(
        [pattern], info, {}, fallback_periods={1: ("08:00", "08:50")}, warnings=warnings
    )
    assert instances == []
    assert any("缺少节次" in warning for warning in warnings)


def test_parse_json_body_tolerates_bom_and_whitespace():
    payload = parse_json_body('﻿  {"code": "0x000000", "data": []}  ')
    assert payload["code"] == "0x000000"


def test_parse_json_body_rejects_html():
    with pytest.raises(PayloadError) as excinfo:
        parse_json_body("<html><body>login</body></html>", "queryUser")
    assert "html" not in str(excinfo.value).lower()


def test_auth_failure_detection():
    with pytest.raises(AuthError):
        check_api_response(
            {"code": "sys_auth_cplus_0x0000570000", "msg": "请重新登录"}
        )
    with pytest.raises(AuthError):
        check_api_response({"code": "10013", "msg": "USER_KEY_RECYCLED"})
    with pytest.raises(ApiError):
        check_api_response({"code": "E100", "msg": "业务错误"})
    payload = {"code": "0x000000", "data": []}
    assert check_api_response(payload) is payload


def test_success_message_is_not_auth_failure():
    assert is_auth_failure_payload({"code": "E1", "msg": "登录成功"}) is False
    assert is_auth_failure_payload({"code": "E1", "msg": "获取成功"}) is False
    assert is_auth_failure_payload({"code": "E1", "msg": "未登录"}) is True
    assert is_auth_failure_payload({"code": "E1", "msg": "请重新登录"}) is True
