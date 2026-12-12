"""QT_QPA_PLATFORM=offscreen 冒烟测试：启动 main 的控制器，跑通一次刷新循环。

用法：
    python tests/smoke_main.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TEMP_DATA = Path(tempfile.mkdtemp(prefix="wfu-smoke-"))
os.environ["WFUTT_DATA_DIR"] = str(TEMP_DATA)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402

import paths  # noqa: E402
from config import Config  # noqa: E402
from fetcher import FetchResult, FetchStatus  # noqa: E402
from main import TimetableApp, _make_app  # noqa: E402
from ui.demo import mock_schedule  # noqa: E402


class FakeStore:
    def exists(self) -> bool:
        return True


class FakeClient:
    def __init__(self, data) -> None:
        self.data = data
        self.store = FakeStore()
        self.calls = 0

    def refresh(self) -> FetchResult:
        self.calls += 1
        return FetchResult(
            FetchStatus.OK,
            "刷新成功",
            data=self.data,
            fetched_at=datetime.now(),
        )


def main() -> int:
    app = _make_app(["smoke_main.py"])
    config = Config()
    controller = TimetableApp(app, config)
    fake = FakeClient(mock_schedule())
    controller.client = fake

    controller.start()
    failures: list[str] = []
    ticks = {"count": 0}

    def check() -> None:
        ticks["count"] += 1
        if fake.calls >= 1 and controller._refresh_worker is None:
            if controller._last_status != "正常":
                failures.append(f"刷新后状态为 {controller._last_status!r}")
            for name in ("schedule.json", "snapshot.json", "schedule.ics"):
                if not (paths.DATA_DIR / name).exists():
                    failures.append(f"缺少 {name}")
            if controller.window.week is None:
                failures.append("主窗口未设置周次")
            if controller.tray.toolTip() == "":
                failures.append("托盘 tooltip 为空")
            controller.quit()
            return
        if ticks["count"] > 100:
            failures.append("10 秒内未完成刷新循环")
            controller.quit()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(100)
    app.exec()

    if failures:
        print("SMOKE FAIL: " + "；".join(failures))
        return 1
    print(
        "SMOKE OK: 刷新 1 次；"
        f"schedule/snapshot/ics 已写入 {paths.DATA_DIR}；"
        f"周次={controller.window.week}；tooltip={controller.tray.toolTip()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())