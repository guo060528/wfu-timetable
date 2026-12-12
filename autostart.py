"""开机自启：命令构造是纯函数，注册表读写单独隔离。

开发态用 pythonw.exe 启动 main.py，打包态直接用 exe 路径。
注册表位置固定为 HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run。
"""

from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "WfuTimetable"


def quote_argument(path: str) -> str:
    """给带空格的路径加引号；已带引号的原样返回。"""
    text = (path or "").strip()
    if not text:
        return '""'
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        return text
    return f'"{text}"'


def build_command(
    *,
    frozen: bool,
    executable: str,
    script: str,
    pythonw: str | None = None,
) -> str:
    """构造写入 Run 键的命令行。

    打包态：``"C:\\Apps\\WfuTimetable\\WfuTimetable.exe"``
    开发态：``"C:\\...\\pythonw.exe" "E:\\课程表\\main.py"``
    """
    if frozen:
        return quote_argument(executable)
    launcher = pythonw or executable
    return f"{quote_argument(launcher)} {quote_argument(script)}"


def current_command() -> str:
    frozen = bool(getattr(sys, "frozen", False))
    executable = str(sys.executable)
    script = str(Path(__file__).resolve().parent / "main.py")
    launcher = executable
    if not frozen:
        candidate = Path(executable).with_name("pythonw.exe")
        if candidate.exists():
            launcher = str(candidate)
    return build_command(
        frozen=frozen,
        executable=executable,
        script=script,
        pythonw=launcher,
    )


def _winreg():
    import winreg  # 仅 Windows 存在

    return winreg


def is_enabled(name: str = VALUE_NAME, key: str = RUN_KEY) -> bool:
    if sys.platform != "win32":
        return False
    winreg = _winreg()
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ
        ) as handle:
            winreg.QueryValueEx(handle, name)
        return True
    except OSError:
        return False


def set_enabled(
    enabled: bool,
    command: str | None = None,
    name: str = VALUE_NAME,
    key: str = RUN_KEY,
) -> bool:
    """写入/删除自启项，返回是否成功。"""
    if sys.platform != "win32":
        return False
    winreg = _winreg()
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE
        ) as handle:
            if enabled:
                winreg.SetValueEx(
                    handle,
                    name,
                    0,
                    winreg.REG_SZ,
                    command or current_command(),
                )
            else:
                try:
                    winreg.DeleteValue(handle, name)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def autostart_supported() -> bool:
    return sys.platform == "win32"