"""学校接口抓取与 Playwright 登录。

对外状态只有四个（FetchStatus）：OK / AUTH_REQUIRED / NETWORK_ERROR / BAD_RESPONSE。
UI 只需要判断这个枚举，不需要解析响应 JSON 或错误字符串。

登录流程不自动填写任何内容：打开独立 profile 的 Edge，等待用户手动完成
扫码/统一身份认证，轮询 queryUser，成功则保存 Cookie 并关闭窗口；超时则
关闭窗口并返回 LoginStatus.TIMEOUT。
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import time
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import parse_qs, urlsplit

import requests

import paths
from config import Config, load_config
from logging_setup import sanitize_text, setup_logging
from parser import (
    ApiError,
    AuthError,
    PayloadError,
    ScheduleData,
    build_schedule,
    check_api_response,
    is_auth_failure_payload,
    parse_courses,
    parse_json_body,
    parse_periods,
    parse_week_info,
)

LOG = logging.getLogger(__name__)

BASE_URL = "https://e.wfu.edu.cn/api_proxy/cplus/index.php"
H5_URL = "https://e.wfu.edu.cn/h5/#/pages/schedule/schedule-new?titlebar=课程表"
H5_REFERER = "https://e.wfu.edu.cn/h5/"
ORIGIN = "https://e.wfu.edu.cn"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36 Edg/158.0.0.0"
)
COMMON_FORM = {
    "clientOSType": "H5-windows",
    "deviceModel": "PC",
    "clientVerNum": "102",
    "source": "157",
    "osType": "H5",
}
REQUIRED_COOKIE_NAMES = ("CTTICKET", "APPCTTICKET", "sessionid")
SUCCESS_CODES = frozenset(
    {"0x000000", "0x00000000", "0", "000000", "0x0", "success", "ok"}
)
PROBE_FIELDS = (
    "KBID",
    "KCM",
    "KCH",
    "KXH",
    "XNXQDM",
    "SKLS",
    "JSMC",
    "JASH",
    "SKXQ",
    "KSJC",
    "JSJC",
    "SKZC",
)

LOGIN_POLL_SECONDS = 2.0
RETRY_BACKOFF_SECONDS = 0.6


class FetchStatus(StrEnum):
    OK = "OK"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    NETWORK_ERROR = "NETWORK_ERROR"
    BAD_RESPONSE = "BAD_RESPONSE"


class LoginStatus(StrEnum):
    SUCCESS = "SUCCESS"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    BROWSER_ERROR = "BROWSER_ERROR"


@dataclass(frozen=True)
class FetchResult:
    status: FetchStatus
    message: str
    data: ScheduleData | None = None
    warnings: tuple[str, ...] = ()
    fetched_at: datetime | None = None

    @property
    def ok(self) -> bool:
        return self.status is FetchStatus.OK


@dataclass(frozen=True)
class LoginResult:
    status: LoginStatus
    message: str
    cookie_count: int = 0
    used_channel: str = ""

    @property
    def ok(self) -> bool:
        return self.status is LoginStatus.SUCCESS


@dataclass(frozen=True)
class LoginProbe:
    """一次登录判定。events 只包含脱敏诊断文本。"""

    ok: bool
    reason: str
    events: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProbeReport:
    status: FetchStatus
    message: str
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status.value, "message": self.message, **self.details}


class FetchFailure(Exception):
    """抓取失败的内部基类，不直接暴露给 UI。"""


class NetworkError(FetchFailure):
    pass


class AuthRequiredError(FetchFailure):
    pass


class BadResponseError(FetchFailure):
    pass


class LoginLaunchError(Exception):
    pass


def _now() -> datetime:
    return datetime.now().astimezone()


def _short_error(exc: BaseException, limit: int = 180) -> str:
    text = sanitize_text(" ".join(str(exc).split()))
    return text[:limit]


def _duration_label(seconds: float) -> str:
    total = max(1, int(round(seconds)))
    if total >= 60 and total % 60 == 0:
        return f"{total // 60} 分钟"
    return f"{total} 秒"


def _is_wfu_domain(domain: str) -> bool:
    clean = (domain or "").strip().lstrip(".").lower()
    return clean == "wfu.edu.cn" or clean.endswith(".wfu.edu.cn")


def _normalise_cookie(item: Mapping[str, Any]) -> dict[str, Any] | None:
    name = str(item.get("name") or "").strip()
    value = item.get("value")
    domain = str(item.get("domain") or "").strip()
    if not name or value is None or not domain or not _is_wfu_domain(domain):
        return None
    expires = item.get("expires")
    try:
        expires_value = float(expires) if expires not in (None, "", -1) else None
    except (TypeError, ValueError):
        expires_value = None
    return {
        "name": name,
        "value": str(value),
        "domain": domain,
        "path": str(item.get("path") or "/"),
        "secure": bool(item.get("secure", True)),
        "httpOnly": bool(item.get("httpOnly", False)),
        "expires": expires_value,
    }


def _extract_wfu_cookies(raw_cookies: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    cookies: list[dict[str, Any]] = []
    for item in raw_cookies:
        if not isinstance(item, Mapping):
            continue
        normalised = _normalise_cookie(item)
        if normalised is not None:
            cookies.append(normalised)
    cookies.sort(key=lambda item: (item["domain"], item["path"], item["name"]))
    return cookies


def _looks_like_login_page(text: str) -> bool:
    sample = (text or "")[:4000].lower()
    if "<html" not in sample and "<!doctype" not in sample:
        return False
    return any(
        token in sample
        for token in ("登录", "login", "统一身份认证", "用户名", "密码")
    )


def _is_no_course_week_error(exc: BaseException) -> bool:
    """学期末尾没有排课的周次会返回业务错误，按空周处理。"""
    return "获取课程表数据失败" in str(exc)


def _merge_course_payloads(
    payloads: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """合并各周课程并按 KBID 去重，重建整学期课程模板。

    ``getCurriculumScheduleByWeek`` 只返回指定周有效的课程；``week=0``
    等于当前周，不能代表整学期。按周抓取后再合并，才能拿到完整课表。
    同一 KBID 在不同周的数据一致，保留首次出现的条目。
    """
    rows: list[Any] = []
    seen: set[str] = set()
    for payload in payloads:
        data = payload.get("data")
        if not isinstance(data, list):
            continue
        for row in data:
            if isinstance(row, Mapping):
                kbid = _text(row.get("KBID"))
                if kbid:
                    if kbid in seen:
                        continue
                    seen.add(kbid)
            rows.append(row)
    return {"code": "0x000000", "msg": "合并周课程", "data": rows}


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _cookie_names(cookies: Sequence[Mapping[str, Any]]) -> list[str]:
    return sorted(
        {str(cookie.get("name")) for cookie in cookies if cookie.get("name")}
    )


def _domain_matches(domain: str, host: str) -> bool:
    clean = (domain or "").strip().lstrip(".").lower()
    target = (host or "").strip().lower()
    return bool(clean) and (target == clean or target.endswith("." + clean))


def _path_matches(cookie_path: str, request_path: str) -> bool:
    path = cookie_path or "/"
    if not path.startswith("/"):
        return False
    if path == "/":
        return True
    request_path = request_path or "/"
    return request_path == path or request_path.startswith(path.rstrip("/") + "/")


def _sent_cookie_names(
    cookies: Sequence[Mapping[str, Any]], url: str = BASE_URL
) -> list[str]:
    """按域名/路径/secure 规则推算请求会带上的 Cookie 名称（不含值）。"""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or "/"
    scheme = (parsed.scheme or "").lower()
    names: set[str] = set()
    for cookie in cookies:
        name = str(cookie.get("name") or "")
        if not name:
            continue
        if not _domain_matches(str(cookie.get("domain") or ""), host):
            continue
        if not _path_matches(str(cookie.get("path") or "/"), path):
            continue
        if cookie.get("secure") and scheme != "https":
            continue
        names.add(name)
    return sorted(names)


def _cookie_header_names(http: Any, url: str) -> list[str]:
    """requests 实际会写进 Cookie 头的名称，不含值。"""
    try:
        prepared = http.prepare_request(requests.Request("POST", url))
        header = prepared.headers.get("Cookie", "")
    except Exception:
        return []
    return sorted(
        {
            part.split("=", 1)[0].strip()
            for part in header.split(";")
            if "=" in part
        }
    )


_PERSONAL_KEY_RE = re.compile(
    r"(?i)(姓名|用户名|学号|账号|用户|name|user)\s*[:：=]\s*[^\s,，;；\"']+"
)
_PHONE_RE = re.compile(r"1[3-9]\d{9}")
_LONG_DIGITS_RE = re.compile(r"\d{6,}")


def _redact_message(value: Any) -> str:
    text = sanitize_text(_text(value))
    text = re.sub(r"<[^>]+>", " ", text)
    text = _PERSONAL_KEY_RE.sub(r"\1:***", text)
    text = _PHONE_RE.sub("***", text)
    text = _LONG_DIGITS_RE.sub("***", text)
    return " ".join(text.split())[:160]


def _page_on_schedule(page: Any) -> bool:
    try:
        url = str(page.url)
    except Exception:
        return False
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    target = f"{parsed.path or ''}{parsed.fragment or ''}".lower()
    return host == "e.wfu.edu.cn" and "schedule" in target


def _query_user_success(payload: Mapping[str, Any] | None) -> tuple[bool, str]:
    """queryUser 的成功码可能不是 0x000000，按多个证据宽松判定。"""
    if not isinstance(payload, Mapping):
        return False, "invalid_payload"
    code = _text(payload.get("code")).lower()
    if code in SUCCESS_CODES:
        return True, "code_success"
    if is_auth_failure_payload(payload):
        return False, "auth_failure"
    data = payload.get("data")
    if data not in (None, "", [], {}):
        return True, "non_empty_data"
    msg = _text(payload.get("msg"))
    lowered = msg.lower()
    if (
        ("成功" in msg or "success" in lowered or lowered.strip() in {"ok", "ok."})
        and not any(token in msg for token in ("失败", "错误", "异常"))
    ):
        return True, "msg_success"
    return False, "unknown_code"


def _is_profile_in_use(text: str) -> bool:
    sample = (text or "").lower()
    return any(
        token in sample
        for token in (
            "existing browser session",
            "already in use",
            "singletonlock",
            "profile is already in use",
        )
    )


class SessionStore:
    """data/session.json 的读写。只保存 wfu.edu.cn 域下的 Cookie。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else paths.SESSION_PATH

    def exists(self) -> bool:
        return self.path.exists()

    def save(
        self, cookies: Sequence[Mapping[str, Any]], device_id: str | None = None
    ) -> int:
        cleaned = _extract_wfu_cookies(cookies)
        if not cleaned:
            raise ValueError("没有可保存的 Cookie")
        document: dict[str, Any] = {
            "version": 1,
            "saved_at": _now().isoformat(timespec="seconds"),
            "cookies": cleaned,
        }
        device = str(device_id or "").strip()
        if device:
            document["device_id"] = device
        paths.atomic_write_text(
            self.path, json.dumps(document, ensure_ascii=False, indent=2) + "\n"
        )
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return len(cleaned)

    def load_device_id(self) -> str:
        """读取登录时浏览器实际使用的 deviceId（公共表单参数，非凭证）。"""
        try:
            text = self.path.read_text(encoding="utf-8-sig")
            document = json.loads(text)
        except (OSError, ValueError):
            return ""
        if not isinstance(document, Mapping):
            return ""
        value = document.get("device_id")
        return str(value).strip() if value else ""

    def load_cookies(self) -> list[dict[str, Any]]:
        try:
            text = self.path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            LOG.warning("读取 session.json 失败，按未登录处理")
            return []

        try:
            document = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            LOG.warning("session.json 不是合法 JSON，按未登录处理")
            return []

        raw_items: Any = None
        if isinstance(document, Mapping):
            raw_items = document.get("cookies")
        if raw_items is None or not isinstance(raw_items, list):
            LOG.warning("session.json 缺少 cookies 数组，按未登录处理")
            return []

        cookies = _extract_wfu_cookies(raw_items)
        now = time.time()
        valid: list[dict[str, Any]] = []
        for cookie in cookies:
            expires = cookie.get("expires")
            if expires is not None and expires > 0 and expires < now:
                continue
            valid.append(cookie)
        return valid

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            LOG.warning("删除 session.json 失败")


class LoginFlow:
    """在独立 profile 中启动 Edge/Chromium，等待手动登录。"""

    def __init__(
        self,
        config: Config,
        store: SessionStore,
        validator: Callable[[Sequence[Mapping[str, Any]]], bool],
        profile_dir: str | Path | None = None,
        poll_seconds: float = LOGIN_POLL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
        context_probe: Callable[
            [Any, Any, Sequence[Mapping[str, Any]], str], LoginProbe
        ]
        | None = None,
        session_verifier: Callable[
            [Sequence[Mapping[str, Any]], str],
            tuple[bool, str, tuple[str, ...]],
        ]
        | None = None,
        debug: bool = False,
    ) -> None:
        self.config = config
        self.store = store
        self.validator = validator
        self.profile_dir = (
            Path(profile_dir) if profile_dir is not None else paths.PROFILE_DIR
        )
        self.poll_seconds = max(0.2, float(poll_seconds))
        self.clock = clock
        self.sleeper = sleeper
        self.context_probe = context_probe
        self.session_verifier = session_verifier
        self.debug = debug
        # 浏览器当前实际使用的 deviceId（仅内存，不写日志）。
        self.browser_device_id = ""
        # 仅用于 debug：浏览器真实发出的接口请求 (rid, method, 参数名, deviceId 是否一致)。
        self.browser_requests: list[
            tuple[str, str, tuple[str, ...], bool]
        ] = []

    # ---- public ---------------------------------------------------------

    def run(
        self, visible: bool = True, timeout_seconds: float | None = None
    ) -> LoginResult:
        timeout = self._timeout_value(timeout_seconds)
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import sync_playwright
        except ImportError:
            return LoginResult(
                LoginStatus.BROWSER_ERROR,
                "未安装 playwright，请运行 python -m pip install -r requirements.txt",
            )

        started = self.clock()
        try:
            with sync_playwright() as playwright:
                context, used_channel = self._launch(playwright, headless=not visible)
                try:
                    page = context.pages[0] if context.pages else context.new_page()
                    self.browser_requests.clear()
                    # 始终观察浏览器实际 deviceId；只有 --debug 才输出诊断。
                    self._attach_api_observer(page)
                    try:
                        page.goto(
                            H5_URL,
                            wait_until="domcontentloaded",
                            timeout=min(30000, max(5000, int(timeout * 1000))),
                        )
                    except PlaywrightError as exc:
                        # 登录页加载慢/被拦截时仍然轮询，用户可能已经完成登录。
                        LOG.debug("打开课程表页时出现非致命错误：%s", _short_error(exc))
                    try:
                        page.bring_to_front()
                    except PlaywrightError:
                        pass

                    remaining = max(1.0, timeout - (self.clock() - started))
                    result = self._poll(
                        context,
                        remaining,
                        label_seconds=timeout,
                        page=page,
                    )
                    return replace(result, used_channel=used_channel)
                finally:
                    try:
                        context.close()
                    except Exception:
                        pass
        except LoginLaunchError as exc:
            return LoginResult(LoginStatus.BROWSER_ERROR, str(exc))
        except PlaywrightError as exc:
            return LoginResult(
                LoginStatus.BROWSER_ERROR,
                f"登录浏览器异常：{_short_error(exc)}",
            )
        except Exception as exc:
            LOG.exception("登录流程发生未预期错误")
            return LoginResult(
                LoginStatus.FAILED, f"登录失败：{type(exc).__name__}"
            )

    def check_browser(self) -> LoginResult:
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import sync_playwright
        except ImportError:
            return LoginResult(
                LoginStatus.BROWSER_ERROR,
                "未安装 playwright，请运行 python -m pip install -r requirements.txt",
            )

        try:
            with sync_playwright() as playwright:
                context, used_channel = self._launch(playwright, headless=True)
                try:
                    context.close()
                except Exception:
                    pass
                return LoginResult(
                    LoginStatus.SUCCESS,
                    f"浏览器启动成功：{used_channel}",
                    used_channel=used_channel,
                )
        except LoginLaunchError as exc:
            return LoginResult(LoginStatus.BROWSER_ERROR, str(exc))
        except PlaywrightError as exc:
            return LoginResult(
                LoginStatus.BROWSER_ERROR,
                f"浏览器启动失败：{_short_error(exc)}",
            )
        except Exception as exc:
            return LoginResult(
                LoginStatus.BROWSER_ERROR,
                f"浏览器启动失败：{type(exc).__name__}",
            )

    # ---- polling --------------------------------------------------------

    def _poll(
        self,
        context: Any,
        timeout_seconds: float,
        label_seconds: float | None = None,
        page: Any = None,
    ) -> LoginResult:
        deadline = self.clock() + max(1.0, float(timeout_seconds))
        while True:
            if self._all_pages_closed(context):
                self._diag("page closed, login cancelled")
                return LoginResult(
                    LoginStatus.CANCELLED, "登录窗口已关闭，未完成登录"
                )

            try:
                raw_cookies = context.cookies()
            except Exception:
                return LoginResult(
                    LoginStatus.CANCELLED, "登录窗口已关闭，未完成登录"
                )

            cookies = _extract_wfu_cookies(raw_cookies)
            page_obj = page
            if page_obj is None:
                try:
                    page_obj = context.pages[0] if context.pages else None
                except Exception:
                    page_obj = None

            self._diag_page_and_cookies(page_obj, raw_cookies, cookies)
            device_id = self.browser_device_id or self.store.load_device_id()
            if cookies:
                outcome = self._probe(
                    context, page_obj, cookies, device_id
                )
                for event in outcome.events:
                    self._diag(event)
            else:
                outcome = LoginProbe(False, "no_cookies")

            if outcome.ok:
                self._diag(f"decision=login_success source={outcome.reason}")
                if self.session_verifier is not None:
                    verified, reason, events = self.session_verifier(
                        cookies, device_id
                    )
                    for event in events:
                        self._diag(event)
                    if not verified:
                        LOG.warning(
                            "浏览器内判定登录成功，但 requests 校验失败：%s", reason
                        )
                        return LoginResult(
                            LoginStatus.FAILED,
                            f"浏览器内登录成功，但 requests 校验失败：{reason}",
                        )
                try:
                    count = self.store.save(
                        cookies, device_id=device_id
                    )
                except (OSError, ValueError):
                    LOG.warning("登录成功，但保存 session.json 失败")
                    return LoginResult(
                        LoginStatus.FAILED, "登录成功，但保存会话失败"
                    )
                return LoginResult(
                    LoginStatus.SUCCESS,
                    f"登录成功，已保存 {count} 个 Cookie",
                    cookie_count=count,
                )

            remaining = deadline - self.clock()
            if remaining <= 0:
                label = _duration_label(
                    label_seconds if label_seconds is not None else timeout_seconds
                )
                return LoginResult(
                    LoginStatus.TIMEOUT,
                    f"登录超时（{label}），已关闭登录窗口",
                )
            self.sleeper(min(self.poll_seconds, max(0.1, remaining)))

    def _probe(
        self,
        context: Any,
        page: Any,
        cookies: Sequence[Mapping[str, Any]],
        device_id: str = "",
    ) -> LoginProbe:
        if self.context_probe is not None:
            try:
                outcome = self.context_probe(
                    context, page, cookies, device_id
                )
            except Exception as exc:
                outcome = LoginProbe(
                    False,
                    "probe_error",
                    (f"context_probe error={type(exc).__name__}",),
                )
            if outcome.ok:
                return outcome
            # 只有在浏览器上下文请求本身失败/坏 JSON 时，才用 requests 兜底；
            # 明确的 auth_failure 不再重复请求。
            if outcome.reason not in {"transport_error", "probe_error", "bad_json"}:
                return outcome
            fallback_ok = self._validated(cookies, device_id)
            events = outcome.events + (
                f"fallback requests queryUser ok={fallback_ok}",
            )
            return LoginProbe(
                fallback_ok,
                "requests_fallback" if fallback_ok else outcome.reason,
                events,
            )

        ok = self._validated(cookies, device_id)
        return LoginProbe(ok, "validator" if ok else "not_yet")

    def _diag(self, message: str) -> None:
        if self.debug:
            LOG.info("登录诊断 | %s", message)

    def _attach_api_observer(self, page: Any) -> None:
        """记录浏览器自己发出的接口请求参数名，不记录参数值。"""
        expected_device = str(self.config.get("device_id") or "")

        def on_request(request: Any) -> None:
            try:
                url = str(request.url)
                if "api_proxy/cplus/index.php" not in url:
                    return
                query = parse_qs(urlsplit(url).query)
                rid = (query.get("rid") or [""])[0]
                if not rid:
                    return
                data = getattr(request, "post_data", None) or ""
                if isinstance(data, (bytes, bytearray)):
                    data = data.decode("utf-8", "replace")
                fields = parse_qs(str(data), keep_blank_values=True)
                keys = tuple(sorted(fields))
                browser_device = (fields.get("deviceId") or [""])[0]
                if browser_device:
                    self.browser_device_id = browser_device
                device_match = bool(expected_device) and browser_device == expected_device
                self.browser_requests.append(
                    (rid, str(getattr(request, "method", "POST")), keys, device_match)
                )
                if len(self.browser_requests) > 40:
                    del self.browser_requests[:10]
            except Exception:
                return

        try:
            page.on("request", on_request)
        except Exception:
            LOG.debug("无法挂接浏览器请求观察器")

    def _diag_page_and_cookies(
        self,
        page: Any,
        raw_cookies: Sequence[Mapping[str, Any]],
        cookies: Sequence[Mapping[str, Any]],
    ) -> None:
        if not self.debug:
            return
        if page is None:
            self._diag("page unavailable")
        else:
            try:
                parsed = urlsplit(str(page.url))
                self._diag(
                    f"page host={parsed.hostname or ''} path={parsed.path or '/'}"
                )
            except Exception:
                self._diag("page url unavailable")
        raw_names = _cookie_names(raw_cookies)
        wfu_names = _cookie_names(cookies)
        present = set(wfu_names)
        missing = [
            name for name in REQUIRED_COOKIE_NAMES if name not in present
        ]
        self._diag(
            f"cookies total={len(raw_cookies)} names={raw_names} "
            f"wfu={len(cookies)} wfu_names={wfu_names} "
            f"required_missing={missing}"
        )
        required_meta = [
            {
                "name": item.get("name"),
                "domain": item.get("domain"),
                "path": item.get("path"),
                "httpOnly": bool(item.get("httpOnly")),
                "secure": bool(item.get("secure")),
                "expires": item.get("expires"),
            }
            for item in cookies
            if item.get("name") in REQUIRED_COOKIE_NAMES
        ]
        self._diag(f"required_cookie_meta={required_meta}")
        if self.browser_requests:
            latest: dict[str, tuple[str, str, tuple[str, ...], bool]] = {}
            for item in self.browser_requests:
                latest[item[0]] = item
            self._diag(
                "browser_api (last per rid; last bool=config_device_match)="
                f"{list(latest.values())}"
            )
        else:
            self._diag("browser_api=<none>")

    def _validated(
        self, cookies: Sequence[Mapping[str, Any]], device_id: str = ""
    ) -> bool:
        try:
            return bool(self.validator(cookies, device_id))
        except TypeError:
            pass
        except Exception as exc:
            LOG.debug("校验登录态时忽略异常：%s", type(exc).__name__)
            return False
        try:
            return bool(self.validator(cookies))
        except Exception as exc:
            LOG.debug("校验登录态时忽略异常：%s", type(exc).__name__)
            return False

    @staticmethod
    def _all_pages_closed(context: Any) -> bool:
        try:
            pages = list(context.pages)
        except Exception:
            return True
        if not pages:
            return False
        return all(
            bool(getattr(page, "is_closed", lambda: False)()) for page in pages
        )

    # ---- launch ---------------------------------------------------------

    def _launch(self, playwright: Any, headless: bool) -> tuple[Any, str]:
        self.profile_dir.parent.mkdir(parents=True, exist_ok=True)
        errors: list[tuple[str, str]] = []

        for channel in self._channel_candidates():
            kwargs: dict[str, Any] = {
                "headless": headless,
                "args": self._browser_args(),
                "viewport": {"width": 1280, "height": 860},
                "locale": "zh-CN",
                "timezone_id": "Asia/Shanghai",
                "accept_downloads": False,
            }
            if channel:
                kwargs["channel"] = channel
            if self.config.get("use_proxy"):
                proxy_url = str(self.config.get("proxy_url") or "").strip()
                if proxy_url:
                    kwargs["proxy"] = {"server": proxy_url}

            label = channel or "chromium"
            for attempt in range(2):
                try:
                    context = playwright.chromium.launch_persistent_context(
                        str(self.profile_dir), **kwargs
                    )
                    LOG.info("登录浏览器已启动：%s", label)
                    return context, label
                except Exception as exc:
                    detail = _short_error(exc)
                    if _is_profile_in_use(detail) and attempt == 0:
                        LOG.warning(
                            "%s 的登录 profile 仍被上一个窗口占用，2 秒后重试",
                            label,
                        )
                        time.sleep(2.0)
                        continue
                    LOG.warning("%s 启动失败：%s", label, detail)
                    errors.append((label, detail))
                    break

        raise LoginLaunchError(self._launch_hint(errors))

    def _channel_candidates(self) -> list[str | None]:
        configured = str(self.config.get("browser_channel") or "").strip().lower()
        if configured in {"", "chromium"}:
            return [None]
        return [configured, None]

    def _browser_args(self) -> list[str]:
        args = ["--no-first-run", "--no-default-browser-check"]
        if not self.config.get("use_proxy"):
            args.append("--no-proxy-server")
        return args

    @staticmethod
    def _launch_hint(errors: Sequence[tuple[str, str]]) -> str:
        attempted = "；".join(f"{name}: {message}" for name, message in errors)
        hint = (
            "无法启动登录浏览器"
            + (f"（{attempted}）" if attempted else "")
            + "。请确认已安装 Microsoft Edge；"
            "或运行 python -m playwright install chromium 后把 config.json 的 "
            "browser_channel 改为 chromium；也可运行 python -m fetcher --check-browser 查看详情。"
        )
        return hint

    def _timeout_value(self, timeout_seconds: float | None) -> float:
        if timeout_seconds is not None:
            return max(1.0, float(timeout_seconds))
        try:
            value = float(self.config.get("login_timeout_seconds", 300))
        except (TypeError, ValueError):
            value = 300.0
        return max(1.0, value)


class WfuClient:
    """requests 抓取 + 登录编排。对外只返回 FetchResult / LoginResult。"""

    def __init__(
        self,
        config: Config,
        store: SessionStore | None = None,
        http_factory: Callable[[Sequence[Mapping[str, Any]]], Any] | None = None,
        profile_dir: str | Path | None = None,
    ) -> None:
        self.config = config
        self.store = store or SessionStore()
        self._http_factory = http_factory or self._build_http_session
        self.profile_dir = (
            Path(profile_dir) if profile_dir is not None else paths.PROFILE_DIR
        )

    # ---- HTTP ------------------------------------------------------------

    def _current_device_id(self) -> str:
        try:
            stored = self.store.load_device_id()
        except Exception:
            stored = ""
        return stored or str(self.config.get("device_id") or "")

    def _build_http_session(
        self, cookies: Sequence[Mapping[str, Any]]
    ) -> requests.Session:
        http = requests.Session()
        http.trust_env = False
        http.proxies = dict(self.config.proxies())
        http.headers.update(
            {
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "Origin": ORIGIN,
                "Referer": H5_REFERER,
                "User-Agent": USER_AGENT,
            }
        )
        for cookie in cookies:
            name = str(cookie.get("name") or "")
            if not name:
                continue
            http.cookies.set(
                name,
                str(cookie.get("value") or ""),
                domain=str(cookie.get("domain") or "e.wfu.edu.cn"),
                path=str(cookie.get("path") or "/"),
            )
        return http

    def _post(
        self,
        http: Any,
        rid: str,
        extra: Mapping[str, Any] | None = None,
        check_code: bool = True,
        device_id: str | None = None,
    ) -> Mapping[str, Any]:
        form = dict(COMMON_FORM)
        form["deviceId"] = str(device_id or self._current_device_id() or "")
        if extra:
            form.update({key: str(value) for key, value in extra.items()})

        try:
            response = http.post(
                f"{BASE_URL}?rid={rid}",
                data=form,
                timeout=self.config.timeout(),
                allow_redirects=False,
            )
        except requests.Timeout:
            raise NetworkError("请求超时") from None
        except requests.RequestException:
            raise NetworkError("网络请求失败") from None

        status = int(getattr(response, "status_code", 0) or 0)
        if status in (401, 403):
            raise AuthRequiredError(f"HTTP {status}，登录已失效")
        if 300 <= status < 400:
            raise AuthRequiredError("请求被重定向到登录页")
        if status >= 500:
            raise NetworkError(f"服务器错误 HTTP {status}")
        if status != 200:
            raise BadResponseError(f"接口返回 HTTP {status}")

        text = getattr(response, "text", "")
        content = getattr(response, "content", None)
        if isinstance(content, (bytes, bytearray)) and content:
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    text = content.decode("gb18030")
                except UnicodeDecodeError:
                    text = content.decode("utf-8", "replace")
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")

        try:
            payload = parse_json_body(text, rid)
            if check_code:
                check_api_response(payload, rid)
        except AuthError:
            raise AuthRequiredError("登录已失效，需要重新登录") from None
        except (PayloadError, ApiError) as exc:
            if _looks_like_login_page(text):
                raise AuthRequiredError("响应是登录页，需要重新登录") from None
            raise BadResponseError(str(exc)) from None
        return payload

    def _post_with_retries(
        self,
        http: Any,
        rid: str,
        extra: Mapping[str, Any] | None = None,
        check_code: bool = True,
        device_id: str | None = None,
    ) -> Mapping[str, Any]:
        try:
            retries = int(self.config.get("max_retries", 1) or 0)
        except (TypeError, ValueError):
            retries = 1
        attempts = max(1, retries + 1)
        last: NetworkError | None = None
        for attempt in range(attempts):
            try:
                return self._post(
                    http,
                    rid,
                    extra,
                    check_code=check_code,
                    device_id=device_id,
                )
            except NetworkError as exc:
                last = exc
                if attempt + 1 >= attempts:
                    raise
                time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
        raise last or NetworkError("网络请求失败")

    # ---- public fetch ----------------------------------------------------

    def refresh(self) -> FetchResult:
        fetched_at = _now()
        cookies = self.store.load_cookies()
        if not cookies:
            return FetchResult(
                FetchStatus.AUTH_REQUIRED,
                "尚未登录，请先完成登录",
                fetched_at=fetched_at,
            )

        http: Any = None
        warnings: list[str] = []
        try:
            http = self._http_factory(cookies)
            week_payload = self._post_with_retries(http, "getNowTermWeek")

            periods = {}
            try:
                period_payload = self._post_with_retries(
                    http, "getSchoolCalendarByCode"
                )
                periods = parse_periods(period_payload, warnings)
            except AuthRequiredError:
                raise
            except (FetchFailure, PayloadError) as exc:
                periods = {}
                warnings.append(f"节次表获取失败，已使用配置时间（{exc}）")
                LOG.warning("节次表获取失败，使用 config.period_times：%s", exc)

            week_info = parse_week_info(week_payload, warnings)

            # 课程接口按周过滤：week=0 只是“当前周”，必须逐周抓取后按
            # KBID 合并，才能得到整学期课表。
            course_payloads: list[Mapping[str, Any]] = []
            empty_weeks: list[int] = []
            last_empty_error: BadResponseError | None = None
            for week in week_info.weeks:
                try:
                    course_payload = self._post_with_retries(
                        http,
                        "getCurriculumScheduleByWeek",
                        {"week": str(week.value)},
                    )
                except BadResponseError as exc:
                    if _is_no_course_week_error(exc):
                        empty_weeks.append(week.value)
                        last_empty_error = exc
                        continue
                    raise
                course_payloads.append(course_payload)

            if not course_payloads:
                raise last_empty_error or BadResponseError(
                    "getCurriculumScheduleByWeek: 所有周次均未返回课程"
                )
            if empty_weeks:
                warnings.append(
                    "以下周次没有排课："
                    + "、".join(str(value) for value in empty_weeks)
                )

            patterns = parse_courses(
                _merge_course_payloads(course_payloads), warnings
            )
            data = build_schedule(
                week_info,
                periods,
                patterns,
                fallback_periods=self.config.period_times(),
                warnings=warnings,
            )
            return FetchResult(
                FetchStatus.OK,
                "刷新成功",
                data=data,
                warnings=tuple(warnings),
                fetched_at=fetched_at,
            )
        except AuthRequiredError as exc:
            return FetchResult(
                FetchStatus.AUTH_REQUIRED,
                str(exc),
                warnings=tuple(warnings),
                fetched_at=fetched_at,
            )
        except NetworkError as exc:
            return FetchResult(
                FetchStatus.NETWORK_ERROR,
                str(exc),
                warnings=tuple(warnings),
                fetched_at=fetched_at,
            )
        except BadResponseError as exc:
            return FetchResult(
                FetchStatus.BAD_RESPONSE,
                str(exc),
                warnings=tuple(warnings),
                fetched_at=fetched_at,
            )
        except (PayloadError, ApiError) as exc:
            return FetchResult(
                FetchStatus.BAD_RESPONSE,
                str(exc),
                warnings=tuple(warnings),
                fetched_at=fetched_at,
            )
        except Exception as exc:
            LOG.exception("刷新发生未预期错误")
            return FetchResult(
                FetchStatus.BAD_RESPONSE,
                f"刷新失败：{type(exc).__name__}",
                warnings=tuple(warnings),
                fetched_at=fetched_at,
            )
        finally:
            if http is not None:
                try:
                    http.close()
                except Exception:
                    pass

    def query_user_with(
        self,
        cookies: Sequence[Mapping[str, Any]],
        device_id: str | None = None,
    ) -> Mapping[str, Any]:
        http = self._http_factory(cookies)
        try:
            # queryUser 的成功码可能不是 0x000000，先取回原始 payload 再判定。
            return self._post(
                http, "queryUser", check_code=False, device_id=device_id
            )
        finally:
            if http is not None:
                try:
                    http.close()
                except Exception:
                    pass

    def validate_cookies(
        self,
        cookies: Sequence[Mapping[str, Any]],
        device_id: str | None = None,
    ) -> bool:
        try:
            payload = self.query_user_with(cookies, device_id=device_id)
            ok, _reason = _query_user_success(payload)
            return ok
        except FetchFailure:
            return False
        except Exception as exc:
            LOG.debug("校验登录态时忽略异常：%s", type(exc).__name__)
            return False

    # ---- browser-context login probe ------------------------------------

    def _context_post(
        self,
        context: Any,
        page: Any,
        rid: str,
        extra: Mapping[str, Any] | None = None,
        device_id: str | None = None,
    ) -> tuple[int, str, str]:
        """在 Playwright 上下文里发请求，共享浏览器 Cookie 和 UA。"""
        form = dict(COMMON_FORM)
        form["deviceId"] = str(device_id or self._current_device_id() or "")
        if extra:
            form.update({key: str(value) for key, value in extra.items()})

        user_agent = USER_AGENT
        if page is not None:
            try:
                candidate = page.evaluate("navigator.userAgent")
                if candidate:
                    user_agent = str(candidate)
            except Exception:
                pass

        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Origin": ORIGIN,
            "Referer": H5_REFERER,
            "User-Agent": user_agent,
        }
        timeout_ms = max(5000, int(self.config.timeout()[1] * 1000))
        try:
            response = context.request.post(
                f"{BASE_URL}?rid={rid}",
                form=form,
                headers=headers,
                timeout=timeout_ms,
                fail_on_status_code=False,
            )
            status = int(getattr(response, "status", 0) or 0)
            try:
                text = response.text()
            except Exception as exc:
                return status, "", _short_error(exc)
            return status, str(text), ""
        except Exception as exc:
            return 0, "", _short_error(exc)

    def _probe_with_context(
        self,
        context: Any,
        page: Any,
        cookies: Sequence[Mapping[str, Any]],
        device_id: str = "",
    ) -> LoginProbe:
        events: list[str] = []
        names = set(_cookie_names(cookies))
        sent = _sent_cookie_names(cookies)
        required_present = all(name in names for name in REQUIRED_COOKIE_NAMES)
        page_ok = _page_on_schedule(page)
        form_keys = sorted({*COMMON_FORM.keys(), "deviceId"})
        if device_id:
            device_source = "browser"
        elif self._current_device_id():
            device_source = "session/config"
        else:
            device_source = "empty"

        status, text, error = self._context_post(
            context, page, "queryUser", device_id=device_id
        )
        payload: Mapping[str, Any] | None = None
        code = ""
        msg = ""
        query_ok = False
        query_reason = ""
        if error:
            query_reason = "transport_error"
            events.append(
                "queryUser transport=context.request "
                f"error={error} sent_cookies={sent} form_keys={form_keys}"
            )
        else:
            try:
                payload = parse_json_body(text, "queryUser")
            except PayloadError as exc:
                query_reason = "bad_json"
                events.append(
                    "queryUser transport=context.request "
                    f"status={status} len={len(text)} error={exc.__class__.__name__} "
                    f"sent_cookies={sent} form_keys={form_keys}"
                )
            else:
                code = _text(payload.get("code"))
                msg = _text(payload.get("msg"))
                data = payload.get("data")
                if isinstance(data, Mapping):
                    data_shape = f"mapping:{','.join(sorted(str(k) for k in data))}"
                elif isinstance(data, list):
                    data_shape = f"list:{len(data)}"
                elif data is None:
                    data_shape = "none"
                else:
                    data_shape = type(data).__name__
                query_ok, query_reason = _query_user_success(payload)
                events.append(
                    "queryUser transport=context.request "
                    f"status={status} code={code} msg={_redact_message(msg)} "
                    f"len={len(text)} data={data_shape} "
                    f"sent_cookies={sent} form_keys={form_keys} "
                    f"device_source={device_source} "
                    f"ok={query_ok} reason={query_reason}"
                )

        week_ok = False
        if not query_ok and page_ok and required_present:
            week_status, week_text, week_error = self._context_post(
                context, page, "getNowTermWeek", device_id=device_id
            )
            week_code = ""
            if week_error:
                events.append(
                    "getNowTermWeek transport=context.request "
                    f"error={week_error} len={len(week_text)}"
                )
            else:
                try:
                    week_payload = parse_json_body(week_text, "getNowTermWeek")
                    week_code = _text(week_payload.get("code"))
                except PayloadError as exc:
                    events.append(
                        "getNowTermWeek transport=context.request "
                        f"status={week_status} len={len(week_text)} "
                        f"error={exc.__class__.__name__}"
                    )
                else:
                    week_ok = week_code == "0x000000"
                    events.append(
                        "getNowTermWeek transport=context.request "
                        f"status={week_status} code={week_code} "
                        f"len={len(week_text)} ok={week_ok}"
                    )

        ok = query_ok or (page_ok and required_present and week_ok)
        if query_ok:
            reason = "query_user"
        elif ok:
            reason = "alternative_now_week"
        elif error:
            reason = "transport_error"
        else:
            reason = "not_yet"
        events.append(
            "decision "
            f"page_on_schedule={page_ok} required_cookies={required_present} "
            f"query_user={query_ok}({query_reason}) now_week={week_ok} "
            f"device_source={device_source} => {ok}"
        )
        return LoginProbe(ok, reason, tuple(events))

    def _verify_session_with_requests(
        self,
        cookies: Sequence[Mapping[str, Any]],
        device_id: str = "",
    ) -> tuple[bool, str, tuple[str, ...]]:
        """浏览器内判定成功后，用 requests 再验证一次，通过才保存。"""
        events: list[str] = []
        names = set(_cookie_names(cookies))
        missing = [name for name in REQUIRED_COOKIE_NAMES if name not in names]
        if missing:
            reason = f"Cookie 缺失：{','.join(missing)}"
            events.append(f"verify requests {reason}")
            return False, reason, tuple(events)
        events.append(
            f"verify device_source={'browser' if device_id else 'session/config'}"
        )

        http: Any = None
        failure_reason = ""
        try:
            http = self._build_http_session(cookies)
            sent = _cookie_header_names(
                http, f"{BASE_URL}?rid=getNowTermWeek"
            )
            events.append(f"verify requests sent_cookies={sent}")
            missing_sent = [
                name for name in REQUIRED_COOKIE_NAMES if name not in sent
            ]
            if missing_sent:
                failure_reason = (
                    "Cookie 域名/路径不匹配：请求未携带 "
                    f"{','.join(missing_sent)}；实际携带 "
                    f"{','.join(sent) if sent else '无'}"
                )
            else:
                payload = self._post_with_retries(
                    http,
                    "getNowTermWeek",
                    check_code=False,
                    device_id=device_id,
                )
                code = _text(payload.get("code"))
                msg = _redact_message(payload.get("msg"))
                events.append(
                    "verify requests getNowTermWeek "
                    f"code={code} msg={msg} ok={code == '0x000000'}"
                )
                if code == "0x000000":
                    return True, "requests getNowTermWeek 成功", tuple(events)
                if is_auth_failure_payload(payload):
                    failure_reason = f"登录态问题：code={code} msg={msg}"
                else:
                    failure_reason = f"参数/响应问题：code={code} msg={msg}"
        except NetworkError as exc:
            failure_reason = f"网络/代理问题：{exc}"
        except AuthRequiredError as exc:
            failure_reason = f"登录态问题：{exc}"
        except BadResponseError as exc:
            failure_reason = f"参数/响应问题：{exc}"
        except Exception as exc:
            failure_reason = f"未预期错误：{type(exc).__name__}"
        finally:
            if http is not None:
                try:
                    http.close()
                except Exception:
                    pass

        events.append(f"verify requests {failure_reason}")
        return False, failure_reason, tuple(events)

    # ---- login -----------------------------------------------------------

    def login(
        self,
        visible: bool = True,
        timeout_seconds: float | None = None,
        debug: bool = False,
    ) -> LoginResult:
        flow = LoginFlow(
            self.config,
            self.store,
            self.validate_cookies,
            profile_dir=self.profile_dir,
            context_probe=self._probe_with_context,
            session_verifier=self._verify_session_with_requests,
            debug=debug,
        )
        return flow.run(visible=visible, timeout_seconds=timeout_seconds)

    def try_headless_refresh(self, debug: bool = False) -> bool:
        timeout = min(20.0, float(self.config.get("login_timeout_seconds", 300)))
        result = self.login(
            visible=False, timeout_seconds=timeout, debug=debug
        )
        return result.status is LoginStatus.SUCCESS

    def check_browser(self) -> LoginResult:
        flow = LoginFlow(
            self.config,
            self.store,
            self.validate_cookies,
            profile_dir=self.profile_dir,
        )
        return flow.check_browser()

    def refresh_with_recovery(
        self, auto_login: bool = True, debug: bool = False
    ) -> FetchResult:
        """requests → 无头复用 profile → 可见登录，按顺序降级。"""
        result = self.refresh()
        if result.status is not FetchStatus.AUTH_REQUIRED:
            return result

        if self._profile_has_content() and self.try_headless_refresh(debug=debug):
            retried = self.refresh()
            if retried.status is not FetchStatus.AUTH_REQUIRED:
                return retried

        if not auto_login:
            return result

        login = self.login(visible=True, debug=debug)
        if login.status is LoginStatus.TIMEOUT:
            return FetchResult(
                FetchStatus.AUTH_REQUIRED,
                "登录超时，已关闭登录窗口",
                fetched_at=_now(),
            )
        if login.status is not LoginStatus.SUCCESS:
            return FetchResult(
                FetchStatus.AUTH_REQUIRED,
                login.message,
                fetched_at=_now(),
            )
        return self.refresh()

    def _profile_has_content(self) -> bool:
        try:
            return self.profile_dir.exists() and any(self.profile_dir.iterdir())
        except OSError:
            return False

    # ---- probe -----------------------------------------------------------

    def probe(self) -> ProbeReport:
        cookies = self.store.load_cookies()
        if not cookies:
            return ProbeReport(
                FetchStatus.AUTH_REQUIRED,
                "尚未登录，请先运行 python -m fetcher --login",
                {},
            )

        http = self._http_factory(cookies)
        try:
            query_payload = self._post(http, "queryUser", check_code=False)
            query_ok, query_reason = _query_user_success(query_payload)
            query_code = _text(query_payload.get("code"))
            week_payload = self._post_with_retries(http, "getNowTermWeek")

            period_count = 0
            period_note = ""
            try:
                period_payload = self._post_with_retries(
                    http, "getSchoolCalendarByCode"
                )
                period_count = len(parse_periods(period_payload))
            except AuthRequiredError:
                raise
            except FetchFailure as exc:
                period_note = str(exc)

            week0_payload = self._post_with_retries(
                http, "getCurriculumScheduleByWeek", {"week": "0"}
            )
            week_info = parse_week_info(week_payload)
            week0_patterns = parse_courses(week0_payload)
            all_kbids = {pattern.kbid for pattern in week0_patterns}

            current_week = (
                week_info.this_week or week_info.current_week() or 1
            )
            candidates = [
                week.value
                for week in week_info.weeks
                if week.value != current_week
            ]
            # 选一个“有效课程集合与当前周不同”的周，才能证明 week 参数确实
            # 在过滤；若所有周都一样，退化为第一个不同的周。
            compare_week = candidates[0] if candidates else current_week
            for candidate in candidates:
                expected = {
                    pattern.kbid
                    for pattern in week0_patterns
                    if candidate - 1 < len(pattern.week_mask)
                    and pattern.week_mask[candidate - 1] == "1"
                }
                if expected != all_kbids:
                    compare_week = candidate
                    break

            compare_payload = self._post_with_retries(
                http,
                "getCurriculumScheduleByWeek",
                {"week": str(compare_week)},
            )
            compare_patterns = parse_courses(compare_payload)
            expected_active = {
                pattern.kbid
                for pattern in week0_patterns
                if compare_week - 1 < len(pattern.week_mask)
                and pattern.week_mask[compare_week - 1] == "1"
            }
            compare_kbids = {pattern.kbid for pattern in compare_patterns}

            raw_items = week0_payload.get("data")
            sample = (
                raw_items[0]
                if isinstance(raw_items, list)
                and raw_items
                and isinstance(raw_items[0], Mapping)
                else {}
            )
            fields_present = {
                field: field in sample for field in PROBE_FIELDS
            }

            details = {
                "query_user_ok": query_ok,
                "query_user_code": query_code,
                "query_user_reason": query_reason,
                "this_week": week_info.this_week,
                "week_count": len(week_info.weeks),
                "period_count": period_count,
                "period_note": period_note,
                "week0_items": len(raw_items) if isinstance(raw_items, list) else 0,
                "week0_kbids": len(all_kbids),
                "current_week": current_week,
                "compare_week": compare_week,
                "compare_items": (
                    len(compare_payload.get("data"))
                    if isinstance(compare_payload.get("data"), list)
                    else 0
                ),
                "compare_kbids": len(compare_kbids),
                "expected_active_kbids": len(expected_active),
                "same_kbid_set": compare_kbids == expected_active,
                "returned_all_active": compare_kbids.issubset(expected_active),
                "week_param_filters": compare_kbids != all_kbids,
                "mask_lengths": sorted({len(p.week_mask) for p in week0_patterns}),
                "fields_present": fields_present,
            }
            return ProbeReport(FetchStatus.OK, "探测完成", details)
        except AuthRequiredError as exc:
            return ProbeReport(FetchStatus.AUTH_REQUIRED, str(exc), {})
        except NetworkError as exc:
            return ProbeReport(FetchStatus.NETWORK_ERROR, str(exc), {})
        except BadResponseError as exc:
            return ProbeReport(FetchStatus.BAD_RESPONSE, str(exc), {})
        except (PayloadError, ApiError) as exc:
            return ProbeReport(FetchStatus.BAD_RESPONSE, str(exc), {})
        except Exception as exc:
            LOG.exception("探测发生未预期错误")
            return ProbeReport(
                FetchStatus.BAD_RESPONSE,
                f"探测失败：{type(exc).__name__}",
                {},
            )
        finally:
            if http is not None:
                try:
                    http.close()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _exit_code(status: FetchStatus) -> int:
    return {
        FetchStatus.OK: 0,
        FetchStatus.AUTH_REQUIRED: 2,
        FetchStatus.NETWORK_ERROR: 3,
        FetchStatus.BAD_RESPONSE: 4,
    }[status]


def _login_exit_code(status: LoginStatus) -> int:
    if status is LoginStatus.SUCCESS:
        return 0
    if status is LoginStatus.TIMEOUT:
        return 2
    return 3


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m fetcher",
        description="潍坊学院课程表抓取与登录工具（不打印 Cookie/学号/完整响应）",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--login", action="store_true", help="弹出 Edge 窗口，手动登录一次"
    )
    group.add_argument(
        "--headless-login",
        action="store_true",
        help="用 data/profile 无头刷新登录态，不弹窗",
    )
    group.add_argument(
        "--probe", action="store_true", help="登录后探测接口与 week 参数（脱敏统计）"
    )
    group.add_argument(
        "--refresh", action="store_true", help="用已保存登录态刷新一次"
    )
    group.add_argument(
        "--check-browser",
        action="store_true",
        help="检查 msedge / 内置 Chromium 能否启动",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="登录轮询时输出脱敏诊断（同时写入 data/app.log）",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(console=True)
    config = load_config()
    for warning in config.warnings:
        LOG.warning("%s", warning)

    client = WfuClient(config)

    if args.login:
        result = client.login(visible=True, debug=args.debug)
        print(f"{result.status.value}: {result.message}")
        if result.ok:
            print("下一步：python -m fetcher --probe")
        elif result.status is LoginStatus.FAILED:
            print("提示：重新运行 python -m fetcher --login --debug 查看脱敏诊断")
        return _login_exit_code(result.status)

    if args.headless_login:
        result = client.login(
            visible=False, timeout_seconds=20, debug=args.debug
        )
        print(f"{result.status.value}: {result.message}")
        return _login_exit_code(result.status)

    if args.check_browser:
        result = client.check_browser()
        print(f"{result.status.value}: {result.message}")
        return 0 if result.ok else 3

    if args.probe:
        report = client.probe()
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return _exit_code(report.status)

    if args.refresh:
        result = client.refresh()
        print(f"{result.status.value}: {result.message}")
        if result.ok and result.data is not None:
            print(
                f"课程实例 {len(result.data.instances)} 条，"
                f"周模板 {len(result.data.patterns)} 条，"
                f"第 {result.data.week_info.this_week} 周"
            )
        elif result.status is FetchStatus.AUTH_REQUIRED:
            print("下一步：python -m fetcher --login")
        for warning in result.warnings:
            print(f"警告：{warning}")
        return _exit_code(result.status)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
