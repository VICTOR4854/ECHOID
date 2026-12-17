import os
os.environ.setdefault("GROQ_API_KEY", "x")
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

import main

KL = ZoneInfo("Asia/Kuala_Lumpur")
def at(y, mo, d, h): return datetime(y, mo, d, h, 0, tzinfo=KL)


def test_time_of_day():
    assert main.vibe("Asia/Kuala_Lumpur", now=at(2026, 12, 17, 3))["mood"] == "curious"   # Thu late night
    assert main.vibe("Asia/Kuala_Lumpur", now=at(2026, 12, 17, 7))["mood"] == "sleepy"
    assert main.vibe("Asia/Kuala_Lumpur", now=at(2026, 12, 17, 13))["mood"] == "cozy"
    assert main.vibe("Asia/Kuala_Lumpur", now=at(2026, 12, 17, 23))["mood"] == "curious"


def test_weekday_overrides():
    assert main.vibe("Asia/Kuala_Lumpur", now=at(2026, 12, 14, 8))["mood"] == "annoyed"   # Monday morning
    assert main.vibe("Asia/Kuala_Lumpur", now=at(2026, 12, 18, 17))["mood"] == "amused"   # Friday evening


def test_malaysian_holiday_only_for_malaysian_timezones():
    v = main.vibe("Asia/Kuala_Lumpur", now=at(2026, 8, 31, 10))                            # Merdeka (a Monday)
    assert v["mood"] == "warm" and "Malaysia" in v["prompt"]
    assert "Malaysia" not in main.vibe("America/New_York", now=at(2026, 8, 31, 10))["prompt"]


def test_bad_timezone_falls_back():
    assert main.vibe("../../etc/passwd")["label"]
    assert main.vibe("")["label"]


def test_absence_text():
    assert "moments ago" in main.vibe("", 30)["prompt"]
    assert "3 days" in main.vibe("", 3 * 86400 + 5)["prompt"]
    assert "last here" not in main.vibe("", None)["prompt"]


def test_endpoints():
    c = TestClient(main.app)
    j = c.get("/vibe", params={"tz": "Asia/Kuala_Lumpur"}).json()
    assert j["mood"] in main.MOOD_NAMES if hasattr(main, "MOOD_NAMES") else j["mood"]
    sent = {}
    fake = mock.Mock(status_code=200); fake.raise_for_status = lambda: None
    fake.json = lambda: {"choices": [{"message": {"content": "meh"}}]}
    def post(url, **k): sent.update(k["json"]); return fake
    with mock.patch("main.requests.post", post):
        r = c.post("/chat", json={"tz": "Asia/Kuala_Lumpur", "away": 7200,
                                  "messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200 and r.json()["mood"] == main.vibe("Asia/Kuala_Lumpur")["mood"]
    assert "# RIGHT NOW" in sent["messages"][0]["content"] and "2 hours" in sent["messages"][0]["content"]
    assert c.post("/chat", json={"away": -1, "messages": [{"role": "user", "content": "hi"}]}).status_code == 422
