"""应用路径与原子写入工具。

打包后所有可变数据都放在 exe 同目录的 data/ 下，不使用 PyInstaller
的临时解压目录（_MEIPASS），否则登录态和课表会在每次启动时丢失。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

APP_NAME = "WfuTimetable"


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = _app_dir()

# 允许测试或高级用户把数据目录指到别处，不影响默认行为。
DATA_DIR = Path(os.environ.get("WFUTT_DATA_DIR") or (APP_DIR / "data"))

CONFIG_PATH = APP_DIR / "config.json"
SESSION_PATH = DATA_DIR / "session.json"
PROFILE_DIR = DATA_DIR / "profile"
SCHEDULE_PATH = DATA_DIR / "schedule.json"
SNAPSHOT_PATH = DATA_DIR / "snapshot.json"
ICS_PATH = DATA_DIR / "schedule.ics"
CHANGES_LOG_PATH = DATA_DIR / "changes.log"
APP_LOG_PATH = DATA_DIR / "app.log"
UI_STATE_PATH = DATA_DIR / "ui_state.json"


def ensure_data_dir() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR


def atomic_write_bytes(path: str | os.PathLike[str], data: bytes) -> None:
    """先写同目录临时文件，再 os.replace，避免半截文件覆盖旧数据。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_text(path: str | os.PathLike[str], text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))
