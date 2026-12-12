"""config.json 的默认值、读取、校验与保存。

这里只依赖标准库，方便在无 GUI 环境下单测。所有“用户可改”的项都从
DEFAULT_CONFIG 派生；坏值不会让程序崩溃，只会回退默认值并记一条警告。
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Mapping

import paths

DEFAULT_PERIOD_TIMES: dict[str, list[str]] = {
    "1": ["08:00", "08:50"],
    "2": ["09:00", "09:50"],
    "3": ["10:10", "11:00"],
    "4": ["11:10", "12:00"],
    "5": ["14:40", "15:30"],
    "6": ["15:40", "16:30"],
    "7": ["16:40", "17:30"],
    "8": ["17:40", "18:30"],
    "9": ["19:40", "20:30"],
    "10": ["20:40", "21:30"],
}

DEFAULT_CONFIG: dict[str, Any] = {
    "refresh_interval_minutes": 60,
    "use_proxy": False,
    "proxy_url": "http://127.0.0.1:10808",
    "request_timeout": {"connect": 8, "read": 20},
    "max_retries": 1,
    "period_times": copy.deepcopy(DEFAULT_PERIOD_TIMES),
    "theme": "auto",
    "autostart": False,
    "reminder_enabled": False,
    "reminder_minutes": 10,
    "browser_channel": "msedge",
    "auto_open_login": True,
    "login_timeout_seconds": 300,
    # 来自浏览器抓包，仅用于学校接口的公共表单，不是账号凭证。
    "device_id": "257245f4f8da3f1af81f3673c845cd9b",
}

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _valid_time(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    match = _TIME_RE.match(text)
    if not match:
        return None
    return f"{match.group(1)}:{match.group(2)}"


def _coerce_bool(value: Any, default: bool, key: str, warnings: list[str]) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"1", "true", "yes", "on"}:
            return True
        if text in {"0", "false", "no", "off"}:
            return False
    warnings.append(f"{key} 不是合法布尔值，已回退默认值 {default}")
    return default


def _coerce_int(
    value: Any,
    default: int,
    low: int,
    high: int,
    key: str,
    warnings: list[str],
) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        warnings.append(f"{key} 不是整数，已回退默认值 {default}")
        return default
    if not low <= number <= high:
        warnings.append(f"{key} 超出范围 {low}~{high}，已回退默认值 {default}")
        return default
    return number


def _coerce_text(value: Any, default: str, key: str, warnings: list[str]) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    warnings.append(f"{key} 不是非空字符串，已回退默认值")
    return default


def _deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(dict(base))
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(out.get(key), Mapping):
            out[key] = _deep_merge(out[key], value)  # type: ignore[arg-type]
        else:
            out[key] = copy.deepcopy(value)
    return out


def _normalise_period_times(raw: Any, warnings: list[str]) -> dict[str, list[str]]:
    # 以默认表为底，用户只覆盖其中几节也不会出现空洞。
    cleaned: dict[str, list[str]] = copy.deepcopy(DEFAULT_PERIOD_TIMES)
    if not isinstance(raw, Mapping):
        warnings.append("period_times 不是对象，已使用默认节次时间")
        return cleaned

    for key, value in raw.items():
        try:
            index = int(key)
        except (TypeError, ValueError):
            warnings.append(f"period_times 节次键 {key!r} 非法，已忽略")
            continue
        if not 1 <= index <= 30:
            warnings.append(f"period_times 节次 {index} 超出 1~30，已忽略")
            continue

        if isinstance(value, Mapping):
            start = value.get("start") or value.get("KSSJ")
            end = value.get("end") or value.get("JSSJ")
        elif isinstance(value, (list, tuple)) and len(value) >= 2:
            start, end = value[0], value[1]
        else:
            warnings.append(f"period_times 第 {index} 节格式非法，已忽略")
            continue

        start_text = _valid_time(start)
        end_text = _valid_time(end)
        if start_text is None or end_text is None:
            warnings.append(f"period_times 第 {index} 节时间非法，已忽略")
            continue
        cleaned[str(index)] = [start_text, end_text]

    return dict(sorted(cleaned.items(), key=lambda item: int(item[0])))


def _validated(raw: Mapping[str, Any], warnings: list[str]) -> dict[str, Any]:
    out = _deep_merge(DEFAULT_CONFIG, raw)
    defaults = DEFAULT_CONFIG

    out["refresh_interval_minutes"] = _coerce_int(
        out.get("refresh_interval_minutes"),
        defaults["refresh_interval_minutes"],
        1,
        1440,
        "refresh_interval_minutes",
        warnings,
    )
    out["use_proxy"] = _coerce_bool(
        out.get("use_proxy"), defaults["use_proxy"], "use_proxy", warnings
    )
    out["autostart"] = _coerce_bool(
        out.get("autostart"), defaults["autostart"], "autostart", warnings
    )
    out["reminder_enabled"] = _coerce_bool(
        out.get("reminder_enabled"),
        defaults["reminder_enabled"],
        "reminder_enabled",
        warnings,
    )
    out["auto_open_login"] = _coerce_bool(
        out.get("auto_open_login"),
        defaults["auto_open_login"],
        "auto_open_login",
        warnings,
    )

    proxy_url = out.get("proxy_url")
    if isinstance(proxy_url, str) and proxy_url.strip():
        proxy_url = proxy_url.strip()
        if "://" not in proxy_url:
            proxy_url = "http://" + proxy_url
        out["proxy_url"] = proxy_url
    else:
        out["proxy_url"] = defaults["proxy_url"]

    timeouts = out.get("request_timeout")
    if not isinstance(timeouts, Mapping):
        timeouts = defaults["request_timeout"]
    out["request_timeout"] = {
        "connect": _coerce_int(
            timeouts.get("connect"),
            defaults["request_timeout"]["connect"],
            1,
            300,
            "request_timeout.connect",
            warnings,
        ),
        "read": _coerce_int(
            timeouts.get("read"),
            defaults["request_timeout"]["read"],
            1,
            300,
            "request_timeout.read",
            warnings,
        ),
    }

    out["max_retries"] = _coerce_int(
        out.get("max_retries"), defaults["max_retries"], 0, 5, "max_retries", warnings
    )
    out["period_times"] = _normalise_period_times(
        out.get("period_times"), warnings
    )

    theme = out.get("theme")
    if isinstance(theme, str) and theme.strip().lower() in {"auto", "light", "dark"}:
        out["theme"] = theme.strip().lower()
    else:
        warnings.append("theme 不是 auto/light/dark，已回退 auto")
        out["theme"] = "auto"

    out["browser_channel"] = _coerce_text(
        out.get("browser_channel"),
        defaults["browser_channel"],
        "browser_channel",
        warnings,
    )
    out["device_id"] = _coerce_text(
        out.get("device_id"), defaults["device_id"], "device_id", warnings
    )
    out["reminder_minutes"] = _coerce_int(
        out.get("reminder_minutes"),
        defaults["reminder_minutes"],
        1,
        120,
        "reminder_minutes",
        warnings,
    )
    out["login_timeout_seconds"] = _coerce_int(
        out.get("login_timeout_seconds"),
        defaults["login_timeout_seconds"],
        10,
        3600,
        "login_timeout_seconds",
        warnings,
    )
    return out


class Config:
    """config.json 的薄封装。load() 永远不抛异常。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else paths.CONFIG_PATH
        self.warnings: list[str] = []
        self._data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)

    def load(self) -> "Config":
        try:
            raw_text = self.path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return self
        except OSError as exc:
            self.warnings.append(f"读取 config.json 失败：{exc.__class__.__name__}")
            return self

        try:
            parsed = json.loads(raw_text)
        except (json.JSONDecodeError, ValueError) as exc:
            self.warnings.append(
                f"config.json 不是合法 JSON（{exc.__class__.__name__} 第 {getattr(exc, 'lineno', '?')} 行），已使用默认值"
            )
            return self

        if not isinstance(parsed, Mapping):
            self.warnings.append("config.json 顶层不是对象，已使用默认值")
            return self

        self._data = _validated(parsed, self.warnings)
        return self

    def save(self) -> None:
        text = json.dumps(self._data, ensure_ascii=False, indent=2) + "\n"
        paths.atomic_write_text(self.path, text)

    def as_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def proxies(self) -> dict[str, str]:
        if not self._data.get("use_proxy"):
            return {}
        url = str(self._data.get("proxy_url") or "").strip()
        if not url:
            return {}
        return {"http": url, "https": url}

    def timeout(self) -> tuple[int, int]:
        timeouts = self._data["request_timeout"]
        return int(timeouts["connect"]), int(timeouts["read"])

    def period_times(self) -> dict[int, tuple[str, str]]:
        result: dict[int, tuple[str, str]] = {}
        for key, value in self._data["period_times"].items():
            result[int(key)] = (value[0], value[1])
        return result


def load_config(path: str | Path | None = None) -> Config:
    return Config(path).load()
