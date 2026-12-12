"""日志初始化与脱敏。

Cookie、sessionid、deviceId、学号 XH 都不允许出现在日志里。
requests/urllib3 的 DEBUG 日志会打印请求头，因此统一压到 WARNING。
"""

from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import paths

SECRET_KEYS = (
    "CTTICKET",
    "APPCTTICKET",
    "sessionid",
    "deviceId",
    "device_id",
    "XH",
)

_JSON_SECRET_RE = re.compile(
    r'(?i)("(?:' + "|".join(SECRET_KEYS) + r')"\s*:\s*)"[^"]*"'
)
_COOKIE_HEADER_RE = re.compile(r"(?i)\b(cookie|set-cookie)\s*:\s*[^\r\n]*")
_AUTH_HEADER_RE = re.compile(r"(?i)\bauthorization\s*:\s*[^\r\n]*")
_SECRET_KEY_RE = re.compile(
    r"(?i)\b(" + "|".join(SECRET_KEYS) + r")\b(\s*[=:]\s*)([^&\s;,'\"<>]+)"
)


def sanitize_text(text: str) -> str:
    if not text:
        return text
    text = _JSON_SECRET_RE.sub(r'\1"***"', text)
    text = _COOKIE_HEADER_RE.sub(r"\1: ***", text)
    text = _AUTH_HEADER_RE.sub("Authorization: ***", text)
    text = _SECRET_KEY_RE.sub(r"\1\2***", text)
    return text


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return sanitize_text(super().format(record))


def setup_logging(
    log_path: str | Path | None = None,
    level: int = logging.INFO,
    console: bool = False,
) -> logging.Logger:
    target = Path(log_path) if log_path is not None else paths.APP_LOG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)

    for handler in list(root.handlers):
        if getattr(handler, "_wfu_handler", False):
            root.removeHandler(handler)
            handler.close()

    formatter = RedactingFormatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    file_handler = RotatingFileHandler(
        target,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler._wfu_handler = True  # type: ignore[attr-defined]
    root.addHandler(file_handler)

    if console and sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler._wfu_handler = True  # type: ignore[attr-defined]
        root.addHandler(console_handler)

    for noisy in ("urllib3", "requests", "playwright", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    return logging.getLogger("wfu")


def close_logging() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_wfu_handler", False):
            root.removeHandler(handler)
            handler.close()
