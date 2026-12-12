"""开机自启命令构造的纯函数测试（不触碰注册表）。"""

from __future__ import annotations

from autostart import build_command, quote_argument


def test_quote_argument_adds_quotes_once():
    assert quote_argument(r"C:\Program Files\app.exe") == r'"C:\Program Files\app.exe"'
    assert quote_argument('"C:\\already\\quoted.exe"') == '"C:\\already\\quoted.exe"'
    assert quote_argument("") == '""'


def test_frozen_command_uses_exe_only():
    command = build_command(
        frozen=True,
        executable=r"C:\Apps\WfuTimetable\WfuTimetable.exe",
        script=r"C:\Apps\WfuTimetable\main.py",
        pythonw=r"C:\Python\pythonw.exe",
    )
    assert command == r'"C:\Apps\WfuTimetable\WfuTimetable.exe"'


def test_dev_command_uses_pythonw_and_script():
    command = build_command(
        frozen=False,
        executable=r"C:\Python312\python.exe",
        script=r"E:\课程表\main.py",
        pythonw=r"C:\Python312\pythonw.exe",
    )
    assert command == r'"C:\Python312\pythonw.exe" "E:\课程表\main.py"'


def test_dev_command_falls_back_to_executable():
    command = build_command(
        frozen=False,
        executable=r"C:\Python312\python.exe",
        script=r"E:\课程表\main.py",
        pythonw=None,
    )
    assert command == r'"C:\Python312\python.exe" "E:\课程表\main.py"'