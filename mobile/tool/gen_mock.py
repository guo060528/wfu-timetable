"""Regenerate assets/mock/schedule.json with the corrected period times.

Read-only against the desktop project; only writes under mobile/assets.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DESKTOP))

import exporter  # noqa: E402
import parser  # noqa: E402

PERIODS = {
    "1": ["08:00", "08:50"],
    "2": ["09:00", "09:50"],
    "3": ["10:10", "11:00"],
    "4": ["11:10", "12:00"],
    "5": ["14:00", "14:50"],
    "6": ["15:00", "15:50"],
    "7": ["16:10", "17:00"],
    "8": ["17:10", "18:00"],
    "9": ["19:00", "19:50"],
    "10": ["20:00", "20:50"],
}


def main() -> None:
    snapshot_path = DESKTOP / "data" / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8-sig"))
    raw_weeks = [
        {"value": w["value"], "name": w.get("name", ""), "ks": w["start"], "js": w["end"]}
        for w in snapshot["weeks"]
    ]
    weeks = parser.parse_week_info(
        {"code": "0x000000", "data": {"weeks": raw_weeks, "thisWeek": {"value": snapshot["this_week"]}}}
    )
    periods = parser.normalize_periods(PERIODS)
    patterns = [
        parser.CoursePattern(
            kbid=p["kbid"], title=p["title"], weekday=int(p["weekday"]),
            start_period=int(p["start_period"]), end_period=int(p["end_period"]),
            week_mask=p["week_mask"], kch=p.get("kch", ""), kxh=p.get("kxh", ""),
            xnxqdm=p.get("xnxqdm", ""), teacher=p.get("teacher", ""),
            room=p.get("room", ""), room_code=p.get("room_code", ""),
        )
        for p in snapshot["patterns"]
    ]
    data = parser.build_schedule(weeks, periods, patterns)
    now = datetime.fromisoformat(snapshot["updated_at"])
    document = exporter.schedule_document(data, now=now)
    out = Path(__file__).resolve().parents[1] / "assets" / "mock" / "schedule.json"
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} courses={len(document['courses'])} period5={document['periods']['5']}")


if __name__ == "__main__":
    main()