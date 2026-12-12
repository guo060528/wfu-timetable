"""测试用 mock 数据。学号一律写 XXX。"""

from __future__ import annotations

import copy
from datetime import date, timedelta

import pytest

from parser import parse_schedule

TERM = "2026-2027-1"


def build_weeks(count: int = 20, start: date = date(2026, 8, 31)) -> list[dict]:
    weeks = []
    for index in range(count):
        week_start = start + timedelta(days=7 * index)
        week_end = week_start + timedelta(days=6)
        weeks.append(
            {
                "name": f"{week_start:%m-%d} ~ {week_end:%m-%d}",
                "value": index + 1,
                "ks": week_start.isoformat(),
                "js": week_end.isoformat(),
            }
        )
    return weeks


def build_periods() -> list[dict]:
    specs = [
        ("1", "08:00", "08:50", "上午第一节"),
        ("2", "09:00", "09:50", "上午第二节"),
        ("3", "10:10", "11:00", "上午第三节"),
        ("4", "11:10", "12:00", "上午第四节"),
        ("5", "14:40", "15:30", "下午第一节"),
        ("6", "15:40", "16:30", "下午第二节"),
        ("7", "16:40", "17:30", "下午第三节"),
        ("8", "17:40", "18:30", "下午第四节"),
        ("9", "19:40", "20:30", "晚上第一节"),
        ("10", "20:40", "21:30", "晚上第二节"),
    ]
    return [
        {
            "WID": str(index),
            "JCDM": code,
            "JCMC": f"第{code}节",
            "KSSJ": start,
            "JSSJ": end,
            "BZ": note,
            "JCLB": "1",
        }
        for index, (code, start, end, note) in enumerate(specs, start=1)
    ]


def build_courses() -> list[dict]:
    common = {
        "JXBID": None,
        "XNXQDM": TERM,
        "KXH": "1",
        "SJSM": "",
        "JXLJC": "",
        "XQMC": None,
        "JSH": "",
        "XH": "XXX",
    }

    def course(**overrides):
        item = copy.deepcopy(common)
        item.update(overrides)
        return item

    return [
        course(
            KBID="KB001",
            KCH="C001",
            KCM="通信原理",
            SKLS="张鲁筠",
            JSMC="7110",
            JASH="A07007110",
            SKXQ="2",
            KSJC="1",
            JSJC="2",
            SKZC="1111111011111111110000000",
        ),
        course(
            KBID="KB002",
            KCH="C002",
            KCM="高等数学",
            SKLS="李明",
            JSMC="A203",
            JASH="A020203",
            SKXQ="1",
            KSJC="3",
            JSJC="4",
            SKZC="1" * 20 + "0" * 5,
        ),
        course(
            KBID="KB003",
            KCH="C003",
            KCM="大学英语",
            SKLS="王芳",
            JSMC="B105",
            JASH="B010105",
            SKXQ="4",
            KSJC="5",
            JSJC="6",
            SKZC="10" * 10 + "0" * 5,
        ),
        course(
            KBID="KB004",
            KCH="C004",
            KCM="体育",
            SKLS="赵强",
            JSMC="操场",
            JASH="C000001",
            SKXQ="5",
            KSJC="7",
            JSJC="8",
            SKZC="1" * 20 + "0" * 5,
        ),
    ]


@pytest.fixture()
def week_payload() -> dict:
    return {
        "code": "0x000000",
        "msg": "获取成功",
        "data": {
            "thisWeek": {"name": "12-07 ~ 12-13", "value": 15},
            "weeks": build_weeks(),
        },
    }


@pytest.fixture()
def period_payload() -> dict:
    return {
        "code": "0x000000",
        "msg": "获取学校校历列表信息成功",
        "data": build_periods(),
    }


@pytest.fixture()
def course_payload() -> dict:
    return {
        "code": "0x000000",
        "msg": "获取课程表信息成功",
        "currenttime": 1796947200,
        "data": build_courses(),
    }


@pytest.fixture()
def parsed_schedule(week_payload, period_payload, course_payload):
    return parse_schedule(week_payload, period_payload, course_payload)
