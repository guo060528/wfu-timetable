from __future__ import annotations

import json

from config import DEFAULT_PERIOD_TIMES, Config


def test_missing_file_uses_defaults(tmp_path):
    config = Config(tmp_path / "config.json").load()
    assert config.get("refresh_interval_minutes") == 60
    assert config.get("theme") == "auto"
    assert config.get("use_proxy") is False
    assert config.get("login_timeout_seconds") == 300
    assert config.timeout() == (8, 20)


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    config = Config(path).load()
    config.set("theme", "dark")
    config.set("autostart", True)
    config.set("refresh_interval_minutes", 180)
    config.save()

    reloaded = Config(path).load()
    assert reloaded.get("theme") == "dark"
    assert reloaded.get("autostart") is True
    assert reloaded.get("refresh_interval_minutes") == 180


def test_invalid_values_fall_back(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "refresh_interval_minutes": 0,
                "theme": "neon",
                "use_proxy": "true",
                "reminder_minutes": 999,
                "login_timeout_seconds": 5,
                "request_timeout": {"connect": "x", "read": 10},
            }
        ),
        encoding="utf-8",
    )
    config = Config(path).load()
    assert config.get("refresh_interval_minutes") == 60
    assert config.get("theme") == "auto"
    assert config.get("use_proxy") is True
    assert config.get("reminder_minutes") == 10
    assert config.get("login_timeout_seconds") == 300
    assert config.timeout() == (8, 10)
    assert len(config.warnings) >= 3


def test_period_times_are_normalised(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "period_times": {
                    "1": ["8:00", "09:00"],
                    "2": {"start": "10:00", "end": "11:00"},
                    "99": ["08:00", "08:50"],
                }
            }
        ),
        encoding="utf-8",
    )
    config = Config(path).load()
    periods = config.period_times()
    assert periods[1] == ("08:00", "08:50")
    assert periods[2] == ("10:00", "11:00")
    assert 99 not in periods
    assert len(periods) == 10


def test_all_invalid_period_times_use_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"period_times": {"x": []}}), encoding="utf-8"
    )
    config = Config(path).load()
    periods = config.period_times()
    assert periods[1] == ("08:00", "08:50")
    assert len(periods) == len(DEFAULT_PERIOD_TIMES)


def test_proxy_settings(tmp_path):
    path = tmp_path / "config.json"
    config = Config(path).load()
    assert config.proxies() == {}

    config.set("use_proxy", True)
    config.set("proxy_url", "127.0.0.1:10808")
    config.save()
    reloaded = Config(path).load()
    assert reloaded.get("proxy_url") == "http://127.0.0.1:10808"
    assert reloaded.proxies() == {
        "http": "http://127.0.0.1:10808",
        "https": "http://127.0.0.1:10808",
    }


def test_malformed_json_falls_back(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{oops", encoding="utf-8")
    config = Config(path).load()
    assert config.get("refresh_interval_minutes") == 60
    assert config.warnings


def test_unknown_keys_are_preserved(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"future_flag": True}), encoding="utf-8")
    config = Config(path).load()
    assert config.get("future_flag") is True
