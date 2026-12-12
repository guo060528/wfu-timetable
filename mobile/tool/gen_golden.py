"""Generate golden data for the Flutter port from the desktop Python project.

Read-only: imports the desktop modules but never writes into E:\\课程表.
Output: mobile/test/golden/golden.json
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DESKTOP))

import changes  # noqa: E402
import exporter  # noqa: E402
import parser  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "test" / "golden" / "golden.json"


def load(name: str):
    with (DESKTOP / "data" / name).open(encoding="utf-8-sig") as fh:
        return json.load(fh)


def pattern_from_dict(raw: dict) -> parser.CoursePattern:
    return parser.CoursePattern(
        kbid=raw["kbid"], title=raw["title"], weekday=int(raw["weekday"]),
        start_period=int(raw["start_period"]), end_period=int(raw["end_period"]),
        week_mask=raw["week_mask"], kch=raw.get("kch", ""), kxh=raw.get("kxh", ""),
        xnxqdm=raw.get("xnxqdm", ""), teacher=raw.get("teacher", ""),
        room=raw.get("room", ""), room_code=raw.get("room_code", ""),
    )


def main() -> None:
    snapshot = load("snapshot.json")
    raw_weeks = [
        {"value": w["value"], "name": w.get("name", ""), "ks": w["start"], "js": w["end"]}
        for w in snapshot["weeks"]
    ]
    weeks = parser.parse_week_info(
        {"code": "0x000000", "data": {"weeks": raw_weeks, "thisWeek": {"value": snapshot["this_week"]}}}
    )
    periods = parser.normalize_periods(snapshot["periods"])
    patterns = [pattern_from_dict(p) for p in snapshot["patterns"]]

    data = parser.build_schedule(weeks, periods, patterns)

    golden: dict = {
        "source": "E:/课程表/data/snapshot.json",
        "current_week": weeks.current_week(date(2026, 12, 11)),
        "term": data.term,
        "weeks": [
            {"value": w.value, "name": w.name, "start": w.start.isoformat(), "end": w.end.isoformat()}
            for w in weeks.weeks
        ],
        "periods": {str(k): {"start": v.start, "end": v.end} for k, v in data.periods.items()},
        "patterns": [p.public_dict() for p in patterns],
        "instances": [i.public_dict() for i in data.instances],
        "checks": {
            "week15_tuesday": next(
                i.date.isoformat() for i in data.instances if i.week == 15 and i.weekday == 2
            ),
            "comm_week15_room": next(
                i.room for i in data.instances
                if i.week == 15 and i.weekday == 2 and i.start_period == 1
            ),
        },
    }

    # Seven diff scenarios built from one base pattern.
    base = patterns[0]
    base_dict = base.public_dict()

    def mutate(**kw):
        out = dict(base_dict)
        out.update(kw)
        return out

    scenarios = {
        "added": ([], [base_dict]),
        "removed": ([base_dict], []),
        "title": ([base_dict], [mutate(title="计算机网络")]),
        "teacher": ([base_dict], [mutate(teacher="李四")]),
        "room": ([base_dict], [mutate(room="7112")]),
        "slot": ([base_dict], [mutate(weekday=4, start_period=3, end_period=4)]),
        "weeks": ([base_dict], [mutate(week_mask="0000000011111111110000000")]),
    }
    golden["changes"] = {
        key: [
            {"kind": c.kind, "kbid": c.kbid, "title": c.title, "text": c.text, "week": c.week, "fields": list(c.fields)}
            for c in changes.diff_patterns(old, new, max_week=20)
        ]
        for key, (old, new) in scenarios.items()
    }
    golden["format_weeks"] = {
        "mask": changes.format_weeks(base.week_mask, 20),
        "mask10": changes.format_weeks("1010101010101010101000000", 20),
    }

    # ICS: deterministic subset + fixed timestamp.
    fixed_now = datetime(2026, 9, 1, 0, 0, 0, tzinfo=timezone.utc)
    ics_subset = [i for i in data.instances if i.week <= 2][:3]
    golden["ics_sample"] = exporter.build_ics(ics_subset, now=fixed_now)

    # Auth failure payload cases.
    auth_cases = [
        {"code": "0x000000", "msg": "ok"},
        {"code": "sys_auth_cplus_1001", "msg": ""},
        {"code": "10013", "msg": ""},
        {"code": "0x0000002e", "msg": ""},
        {"infocode": "10013", "code": "x"},
        {"code": "0x1", "msg": "请重新登录"},
        {"code": "0x1", "msg": "系统繁忙"},
    ]
    golden["auth_cases"] = [
        {"payload": p, "is_auth": parser.is_auth_failure_payload(p)} for p in auth_cases
    ]

    # Redaction sentinel.
    golden["sentinel_xh"] = "2023012345678"

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(golden, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT} instances={len(golden['instances'])} checks={golden['checks']}")


if __name__ == "__main__":
    main()