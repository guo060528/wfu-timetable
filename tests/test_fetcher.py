from __future__ import annotations

import copy
import json
import logging
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from config import Config
from fetcher import (
    BASE_URL,
    FetchStatus,
    LoginFlow,
    LoginProbe,
    LoginStatus,
    SessionStore,
    WfuClient,
    _query_user_success,
    _redact_message,
    _sent_cookie_names,
)


def cookie(name: str = "sessionid", value: str = "S", domain: str = "e.wfu.edu.cn") -> dict:
    return {
        "name": name,
        "value": value,
        "domain": domain,
        "path": "/",
        "secure": True,
        "httpOnly": True,
        "expires": None,
    }


class FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        text: str = "",
        headers: dict | None = None,
    ) -> None:
        self.status_code = status_code
        self.text = text
        self.headers = headers or {"Content-Type": "text/html;charset=UTF-8"}


class FakeHttp:
    def __init__(self, responses: dict) -> None:
        self.responses = responses
        self.calls: list[dict] = []
        self.closed = False
        self.trust_env = None
        self.proxies = None
        self.headers: dict = {}

    def post(self, url, data=None, timeout=None, allow_redirects=True):
        rid = parse_qs(urlsplit(url).query)["rid"][0]
        self.calls.append(
            {
                "rid": rid,
                "data": dict(data or {}),
                "timeout": timeout,
                "allow_redirects": allow_redirects,
            }
        )
        item = self.responses[rid]
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, list):
            item = item.pop(0)
        if callable(item):
            item = item()
        return item

    def close(self) -> None:
        self.closed = True


def json_response(payload: dict, status: int = 200) -> FakeResponse:
    return FakeResponse(status, json.dumps(payload, ensure_ascii=False))


def make_client(
    tmp_path, responses: dict, with_session: bool = True, device_id: str | None = None
):
    store = SessionStore(tmp_path / "session.json")
    if with_session:
        store.save(
            [cookie("CTTICKET", "T"), cookie("sessionid", "S")],
            device_id=device_id,
        )
    config = Config(tmp_path / "config.json").load()
    config.set("max_retries", 0)
    fake = FakeHttp(responses)
    client = WfuClient(
        config,
        store=store,
        http_factory=lambda _cookies: fake,
        profile_dir=tmp_path / "profile",
    )
    return client, fake, store, config


def test_fetch_status_surface_is_exactly_four_values():
    assert {status.value for status in FetchStatus} == {
        "OK",
        "AUTH_REQUIRED",
        "NETWORK_ERROR",
        "BAD_RESPONSE",
    }


def test_refresh_ok(tmp_path, week_payload, period_payload, course_payload):
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": json_response(course_payload),
    }
    client, fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert result.ok
    assert result.data is not None
    assert len(result.data.instances) == 67
    assert [call["rid"] for call in fake.calls] == [
        "getNowTermWeek",
        "getSchoolCalendarByCode",
        *["getCurriculumScheduleByWeek"] * 20,
    ]
    assert all(call["allow_redirects"] is False for call in fake.calls)
    week_calls = [
        call["data"]["week"]
        for call in fake.calls
        if call["rid"] == "getCurriculumScheduleByWeek"
    ]
    assert week_calls == [str(value) for value in range(1, 21)]
    assert fake.closed is True


def test_refresh_merges_courses_from_every_week(
    tmp_path, week_payload, period_payload, course_payload
):
    week1 = copy.deepcopy(course_payload)
    week1["data"] = [course_payload["data"][0]]
    week2 = copy.deepcopy(course_payload)
    week2["data"] = [course_payload["data"][1]]
    empty = json_response({"code": "0x000000", "msg": "ok", "data": []})
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": [
            json_response(week1),
            json_response(week2),
            *[empty] * 18,
        ],
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert result.data is not None
    assert {pattern.kbid for pattern in result.data.patterns} == {"KB001", "KB002"}
    assert {instance.title for instance in result.data.instances} == {
        "通信原理",
        "高等数学",
    }


def test_refresh_treats_no_course_week_error_as_empty(
    tmp_path, week_payload, period_payload, course_payload
):
    empty_week = json_response(
        {
            "code": "CampusController_class_0x00000600000",
            "msg": "获取课程表数据失败",
        }
    )
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": [
            json_response(course_payload),
            *[empty_week] * 19,
        ],
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert result.data is not None
    assert len(result.data.patterns) == 4
    assert any("没有排课" in warning for warning in result.warnings)


def test_refresh_propagates_unexpected_week_error(
    tmp_path, week_payload, period_payload
):
    bad_week = json_response({"code": "0x000001", "msg": "系统繁忙"})
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": bad_week,
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.BAD_RESPONSE
    assert "系统繁忙" in result.message


def test_refresh_uses_saved_browser_device_id(
    tmp_path, week_payload, period_payload, course_payload
):
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": json_response(course_payload),
    }
    client, fake, _store, _config = make_client(
        tmp_path, responses, device_id="BROWSERDEV"
    )

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert fake.calls
    assert all(call["data"]["deviceId"] == "BROWSERDEV" for call in fake.calls)


def test_200_with_auth_code_is_auth_required(tmp_path):
    responses = {
        "getNowTermWeek": json_response(
            {"code": "sys_auth_cplus_0x0000570000", "msg": "请重新登录"}
        )
    }
    client, fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.AUTH_REQUIRED
    assert len(fake.calls) == 1
    assert "登录" in result.message
    assert "CTTICKET" not in result.message
    assert "T" not in result.message.replace("HTTP", "")


def test_http_401_is_auth_required(tmp_path):
    responses = {
        "getNowTermWeek": FakeResponse(401, "<html>login</html>")
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.AUTH_REQUIRED
    assert "401" in result.message


def test_redirect_to_login_is_auth_required(tmp_path):
    responses = {
        "getNowTermWeek": FakeResponse(302, "", {"Location": "/login"})
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.AUTH_REQUIRED
    assert "重定向" in result.message


def test_timeout_is_network_error(tmp_path):
    responses = {"getNowTermWeek": requests.exceptions.Timeout()}
    client, fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.NETWORK_ERROR
    assert "超时" in result.message
    assert len(fake.calls) == 1


def test_5xx_is_network_error(tmp_path):
    responses = {"getNowTermWeek": FakeResponse(502, "bad gateway")}
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.NETWORK_ERROR
    assert "502" in result.message


def test_bad_json_is_bad_response(tmp_path):
    responses = {"getNowTermWeek": FakeResponse(200, "not json at all")}
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.BAD_RESPONSE
    assert "JSON" in result.message


def test_html_wrapped_json_is_ok(
    tmp_path, week_payload, period_payload, course_payload
):
    responses = {
        "getNowTermWeek": FakeResponse(
            200,
            json.dumps(week_payload),
            {"Content-Type": "text/html;charset=UTF-8"},
        ),
        "getSchoolCalendarByCode": FakeResponse(
            200,
            json.dumps(period_payload),
            {"Content-Type": "text/html;charset=UTF-8"},
        ),
        "getCurriculumScheduleByWeek": FakeResponse(
            200,
            json.dumps(course_payload),
            {"Content-Type": "text/html;charset=UTF-8"},
        ),
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert result.data is not None
    assert len(result.data.instances) == 67


def test_no_session_is_auth_required(tmp_path):
    client, fake, _store, _config = make_client(tmp_path, {}, with_session=False)

    result = client.refresh()

    assert result.status is FetchStatus.AUTH_REQUIRED
    assert "尚未登录" in result.message
    assert fake.calls == []


def test_bad_week_structure_is_bad_response(tmp_path, period_payload, course_payload):
    responses = {
        "getNowTermWeek": json_response({"code": "0x000000", "data": "nope"}),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": json_response(course_payload),
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.BAD_RESPONSE


def test_calendar_network_failure_falls_back(
    tmp_path, week_payload, course_payload
):
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": FakeResponse(502, ""),
        "getCurriculumScheduleByWeek": json_response(course_payload),
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert result.data is not None
    assert result.data.periods[1].start == "08:00"
    assert any("节次表" in warning for warning in result.warnings)


def test_calendar_bad_structure_falls_back(
    tmp_path, week_payload, course_payload
):
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(
            {"code": "0x000000", "data": "not a list"}
        ),
        "getCurriculumScheduleByWeek": json_response(course_payload),
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.OK
    assert result.data is not None
    assert result.data.periods[1].start == "08:00"


def test_calendar_auth_failure_aborts(
    tmp_path, week_payload, course_payload
):
    responses = {
        "getNowTermWeek": json_response(week_payload),
        "getSchoolCalendarByCode": json_response(
            {"code": "sys_auth_cplus_0x0000570000", "msg": "请重新登录"}
        ),
        "getCurriculumScheduleByWeek": json_response(course_payload),
    }
    client, fake, _store, _config = make_client(tmp_path, responses)

    result = client.refresh()

    assert result.status is FetchStatus.AUTH_REQUIRED
    assert len(fake.calls) == 2


def test_http_session_disables_proxy_and_env(tmp_path):
    config = Config(tmp_path / "config.json").load()
    client = WfuClient(config, store=SessionStore(tmp_path / "s.json"))
    http = client._build_http_session([cookie()])
    try:
        assert http.trust_env is False
        assert http.proxies == {}
    finally:
        http.close()


def test_http_session_uses_configured_proxy(tmp_path):
    config = Config(tmp_path / "config.json").load()
    config.set("use_proxy", True)
    config.set("proxy_url", "http://127.0.0.1:10808")
    client = WfuClient(config, store=SessionStore(tmp_path / "s.json"))
    http = client._build_http_session([cookie()])
    try:
        assert http.trust_env is False
        assert http.proxies == {
            "http": "http://127.0.0.1:10808",
            "https": "http://127.0.0.1:10808",
        }
    finally:
        http.close()


def test_session_store_roundtrip(tmp_path):
    store = SessionStore(tmp_path / "session.json")
    count = store.save(
        [cookie("CTTICKET", "T"), cookie("APPCTTICKET", "A"), cookie("sessionid", "S")],
        device_id="BROWSERDEV",
    )
    loaded = store.load_cookies()
    assert count == 3
    assert {item["name"] for item in loaded} == {
        "CTTICKET",
        "APPCTTICKET",
        "sessionid",
    }
    assert store.load_device_id() == "BROWSERDEV"
    document = json.loads((tmp_path / "session.json").read_text(encoding="utf-8"))
    assert "saved_at" in document
    assert document["device_id"] == "BROWSERDEV"
    assert len(document["cookies"]) == 3


def test_session_store_drops_unrelated_domains(tmp_path):
    store = SessionStore(tmp_path / "session.json")
    store.save(
        [
            cookie("sessionid", "S", "e.wfu.edu.cn"),
            cookie("tracking", "X", "example.com"),
        ]
    )
    loaded = store.load_cookies()
    assert [item["name"] for item in loaded] == ["sessionid"]


def test_session_store_corrupt_file(tmp_path):
    path = tmp_path / "session.json"
    path.write_text("{oops", encoding="utf-8")
    store = SessionStore(path)
    assert store.load_cookies() == []


class FakePage:
    def __init__(self, closed: bool = False) -> None:
        self.closed = closed

    def is_closed(self) -> bool:
        return self.closed


class FakeContext:
    def __init__(self, cookies: list[dict], closed: bool = False) -> None:
        self._cookies = cookies
        self.pages = [FakePage(closed)]

    def cookies(self):
        return self._cookies


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def make_login_flow(tmp_path, validator):
    config = Config(tmp_path / "config.json").load()
    store = SessionStore(tmp_path / "login_session.json")
    clock = FakeClock()
    flow = LoginFlow(
        config,
        store,
        validator=validator,
        profile_dir=tmp_path / "profile",
        poll_seconds=1.0,
        clock=clock,
        sleeper=clock.sleep,
    )
    return flow, store, clock


def test_login_poll_success(tmp_path):
    flow, store, _clock = make_login_flow(tmp_path, lambda _cookies: True)
    flow.browser_device_id = "BROWSERDEV"
    context = FakeContext([cookie()])

    result = flow._poll(context, timeout_seconds=10)

    assert result.status is LoginStatus.SUCCESS
    assert result.cookie_count == 1
    assert len(store.load_cookies()) == 1
    assert store.load_device_id() == "BROWSERDEV"


def test_login_poll_preserves_stored_device_when_browser_not_seen(tmp_path):
    flow, store, _clock = make_login_flow(tmp_path, lambda _cookies: True)
    store.save([cookie()], device_id="STOREDDEV")
    flow.browser_device_id = ""
    context = FakeContext([cookie()])

    result = flow._poll(context, timeout_seconds=10)

    assert result.status is LoginStatus.SUCCESS
    assert store.load_device_id() == "STOREDDEV"


def test_login_poll_timeout(tmp_path):
    flow, store, clock = make_login_flow(tmp_path, lambda _cookies: False)
    context = FakeContext([cookie()])

    result = flow._poll(context, timeout_seconds=5)

    assert result.status is LoginStatus.TIMEOUT
    assert "登录超时" in result.message
    assert clock.now >= 5
    assert store.load_cookies() == []


def test_login_poll_cancelled(tmp_path):
    flow, _store, _clock = make_login_flow(tmp_path, lambda _cookies: True)
    context = FakeContext([cookie()], closed=True)

    result = flow._poll(context, timeout_seconds=10)

    assert result.status is LoginStatus.CANCELLED


def test_probe_reports_week_filtering_without_secrets(
    tmp_path, week_payload, period_payload, course_payload
):
    sentinel = "202412345678"
    for item in course_payload["data"]:
        item["XH"] = sentinel

    week8 = copy.deepcopy(week_payload)
    week8["data"]["thisWeek"] = {"name": "10-19 ~ 10-25", "value": 8}
    current = copy.deepcopy(course_payload)
    current["data"] = [
        item for item in current["data"] if item["SKZC"][1] == "1"
    ]

    responses = {
        "queryUser": json_response(
            {"code": "0x000000", "msg": "ok", "data": {"name": "XXX"}}
        ),
        "getNowTermWeek": json_response(week8),
        "getSchoolCalendarByCode": json_response(period_payload),
        "getCurriculumScheduleByWeek": [
            json_response(course_payload),
            json_response(current),
        ],
    }
    client, _fake, _store, _config = make_client(tmp_path, responses)

    report = client.probe()

    assert report.status is FetchStatus.OK
    details = report.details
    assert details["this_week"] == 8
    assert details["week0_kbids"] == 4
    assert details["compare_week"] == 2
    assert details["compare_kbids"] == 3
    assert details["expected_active_kbids"] == 3
    assert details["same_kbid_set"] is True
    assert details["week_param_filters"] is True
    assert details["mask_lengths"] == [25]
    assert details["fields_present"]["SKZC"] is True
    assert "XH" not in details["fields_present"]
    assert sentinel not in json.dumps(report.to_dict(), ensure_ascii=False)


def test_probe_without_session(tmp_path):
    client, _fake, _store, _config = make_client(tmp_path, {}, with_session=False)
    report = client.probe()
    assert report.status is FetchStatus.AUTH_REQUIRED
    assert report.details == {}


class FakeApiResponse:
    def __init__(self, status: int, text: str) -> None:
        self.status = status
        self._text = text

    def text(self) -> str:
        return self._text


class FakeRequestContext:
    def __init__(self, responses: dict) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def post(
        self,
        url,
        form=None,
        headers=None,
        timeout=None,
        fail_on_status_code=False,
    ):
        rid = parse_qs(urlsplit(url).query)["rid"][0]
        self.calls.append(rid)
        item = self.responses[rid]
        if isinstance(item, BaseException):
            raise item
        return item


class FakeBrowserContext:
    def __init__(self, responses: dict) -> None:
        self.request = FakeRequestContext(responses)


class FakeBrowserPage:
    def __init__(self, url: str | None = None) -> None:
        self.url = url or (
            "https://e.wfu.edu.cn/h5/#/pages/schedule/schedule-new?titlebar=x"
        )

    def evaluate(self, script: str) -> str:
        return "TestUA/1.0"


def _three_cookies():
    return [
        cookie("CTTICKET", "T"),
        cookie("APPCTTICKET", "A"),
        cookie("sessionid", "S"),
    ]


def test_query_user_fails_but_now_week_succeeds(tmp_path):
    responses = {
        "queryUser": FakeApiResponse(
            200, json.dumps({"code": "E_NOT_LOGGED", "msg": "未登录"})
        ),
        "getNowTermWeek": FakeApiResponse(
            200, json.dumps({"code": "0x000000", "data": {"weeks": []}})
        ),
    }
    client, _fake, _store, _config = make_client(tmp_path, {})
    context = FakeBrowserContext(responses)
    page = FakeBrowserPage()

    outcome = client._probe_with_context(context, page, _three_cookies())

    assert outcome.ok is True
    assert outcome.reason == "alternative_now_week"
    assert any("queryUser" in event for event in outcome.events)
    assert any("getNowTermWeek" in event for event in outcome.events)
    assert context.request.calls == ["queryUser", "getNowTermWeek"]


def test_query_user_accepts_nonstandard_success_code():
    ok, reason = _query_user_success(
        {"code": "0x00000001", "msg": "获取成功", "data": {"name": "XXX"}}
    )
    assert ok is True
    assert reason == "non_empty_data"

    ok, reason = _query_user_success({"code": "E1", "data": ["XXX"]})
    assert ok is True
    assert reason == "non_empty_data"

    ok, reason = _query_user_success({"code": "E1", "msg": "登录成功"})
    assert ok is True
    assert reason == "msg_success"

    ok, reason = _query_user_success({"code": "E1", "msg": "ok"})
    assert ok is True
    assert reason == "msg_success"

    ok, _reason = _query_user_success({"code": "E1", "msg": "未登录"})
    assert ok is False


def test_login_poll_checks_requests_before_saving(tmp_path):
    flow, store, _clock = make_login_flow(tmp_path, lambda _cookies: True)
    flow.browser_device_id = "BROWSERDEV"
    flow.context_probe = lambda _context, _page, _cookies, _device: LoginProbe(
        True, "query_user", ("probe ok",)
    )
    seen_device = {}

    def verifier(_cookies, device_id):
        seen_device["value"] = device_id
        return (
            False,
            "Cookie 域名/路径不匹配：请求未携带 sessionid",
            ("verify failed",),
        )

    flow.session_verifier = verifier
    context = FakeContext([cookie()])

    result = flow._poll(context, timeout_seconds=10)

    assert result.status is LoginStatus.FAILED
    assert "requests 校验失败" in result.message
    assert seen_device["value"] == "BROWSERDEV"
    assert store.load_cookies() == []


def test_debug_diagnostics_do_not_log_cookie_values(tmp_path, caplog):
    flow, _store, _clock = make_login_flow(tmp_path, lambda _cookies: False)
    flow.debug = True
    flow.context_probe = lambda _context, _page, _cookies, _device: LoginProbe(
        False, "not_yet", ("queryUser status=200 code=sys_auth msg=未登录",)
    )
    context = FakeContext(
        [cookie("CTTICKET", "SECRET123"), cookie("sessionid", "ABC456")]
    )
    caplog.set_level(logging.INFO)

    flow._poll(context, timeout_seconds=0.5)

    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "SECRET123" not in text
    assert "ABC456" not in text
    assert "CTTICKET" in text
    assert "sessionid" in text
    assert "httpOnly" in text


def test_sent_cookie_names_respects_domain_and_path():
    names = _sent_cookie_names(
        [
            cookie("sessionid", "S", "e.wfu.edu.cn"),
            cookie("parent", "P", ".wfu.edu.cn"),
            cookie("other", "O", "example.com"),
        ]
    )
    assert names == ["parent", "sessionid"]


def test_redact_message_removes_ids_and_phones():
    text = _redact_message("学号202412345678，电话13812345678，姓名：张三")
    assert "202412345678" not in text
    assert "13812345678" not in text
    assert "张三" not in text
    assert "学号" in text


class FakeObservedRequest:
    def __init__(self, url: str, method: str = "POST", post_data: str = "") -> None:
        self.url = url
        self.method = method
        self.post_data = post_data


class FakeObservedPage:
    def __init__(self) -> None:
        self.handler = None

    def on(self, event: str, handler) -> None:
        assert event == "request"
        self.handler = handler


def test_api_observer_records_keys_without_values(tmp_path):
    flow, _store, _clock = make_login_flow(tmp_path, lambda _cookies: True)
    page = FakeObservedPage()
    flow._attach_api_observer(page)
    device = flow.config.get("device_id")

    page.handler(
        FakeObservedRequest(
            f"{BASE_URL}?rid=queryUser",
            post_data=(
                "clientOSType=H5-windows&deviceId="
                f"{device}&token=SECRETVALUE"
            ),
        )
    )

    rid, method, keys, device_match = flow.browser_requests[0]
    assert rid == "queryUser"
    assert method == "POST"
    assert "clientOSType" in keys
    assert "token" in keys
    assert device_match is True
    assert flow.browser_device_id == device
    assert "SECRETVALUE" not in repr(flow.browser_requests)


def test_api_observer_prefers_browser_device_id(tmp_path):
    flow, _store, _clock = make_login_flow(tmp_path, lambda _cookies: True)
    page = FakeObservedPage()
    flow._attach_api_observer(page)

    page.handler(
        FakeObservedRequest(
            f"{BASE_URL}?rid=queryUser",
            post_data="clientOSType=H5-windows&deviceId=BROWSERDEV",
        )
    )

    assert flow.browser_device_id == "BROWSERDEV"
    assert flow.browser_requests[0][3] is False
