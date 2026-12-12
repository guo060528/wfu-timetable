from __future__ import annotations

import io
import logging

from logging_setup import (
    RedactingFormatter,
    close_logging,
    sanitize_text,
    setup_logging,
)


def test_redacts_cookie_header():
    text = "GET /x\nCookie: CTTICKET=SECRET123; sessionid=ABC456; lang=zh"
    cleaned = sanitize_text(text)
    assert "SECRET123" not in cleaned
    assert "ABC456" not in cleaned
    assert "Cookie: ***" in cleaned


def test_redacts_form_and_url_values():
    text = (
        "POST https://e.wfu.edu.cn/api_proxy/cplus/index.php?"
        "rid=getNowTermWeek&week=15&deviceId=abc123 "
        "body=CTTICKET=SECRET123&sessionid=ABC456&week=0"
    )
    cleaned = sanitize_text(text)
    assert "abc123" not in cleaned
    assert "SECRET123" not in cleaned
    assert "ABC456" not in cleaned
    assert "rid=getNowTermWeek" in cleaned
    assert "week=15" in cleaned
    assert "deviceId=***" in cleaned


def test_redacts_json_keys():
    text = '{"XH":"202412345678","KCM":"通信原理","CTTICKET":"SECRET"}'
    cleaned = sanitize_text(text)
    assert "202412345678" not in cleaned
    assert "SECRET" not in cleaned
    assert "通信原理" in cleaned


def test_formatter_applies_redaction():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(RedactingFormatter("%(message)s"))
    logger = logging.getLogger("test_redact_formatter")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)

    logger.info("sessionid=ABC123 Cookie: CTTICKET=XYZ")
    output = stream.getvalue()
    assert "ABC123" not in output
    assert "XYZ" not in output
    logger.handlers = []


def test_setup_logging_writes_redacted_file(tmp_path):
    log_path = tmp_path / "app.log"
    logger = setup_logging(log_path, console=False)
    logger.info("XH=202412345678 CTTICKET=SECRET123 week=15")
    close_logging()

    text = log_path.read_text(encoding="utf-8")
    assert "202412345678" not in text
    assert "SECRET123" not in text
    assert "week=15" in text
