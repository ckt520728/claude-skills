"""Run:  python -m pytest -q test_line_patient_bot.py   (no LINE account, no model)"""
import asyncio
import base64
import hashlib
import hmac
import itertools
import json

import pytest
from fastapi.testclient import TestClient

import line_patient_bot as bot

ids = itertools.count()


@pytest.fixture
def client(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.db"), "SECRET": "s", "HASH_KEY": "h", "DEMO": True, "VISION_MODEL": "", "KEEPALIVE": 0}.items():
        monkeypatch.setattr(bot, k, v)
    bot.OUTBOX.clear()
    with TestClient(bot.app) as c:
        yield c


def event(text, user="U1", eid=None, source="user"):
    return {"type": "message", "webhookEventId": eid or f"e{next(ids)}", "replyToken": "r",
            "source": {"type": source, "userId": user}, "message": {"type": "text", "id": "1", "text": text}}


def post(client, *events, sig=None):
    body = json.dumps({"events": events}).encode()
    good = base64.b64encode(hmac.new(b"s", body, hashlib.sha256).digest()).decode()
    return client.post("/line/webhook", content=body, headers={"x-line-signature": sig or good})


def say(client, text, **kw):
    before = len(bot.OUTBOX)
    assert post(client, event(text, **kw)).status_code == 200
    return bot.OUTBOX[-1]["text"] if len(bot.OUTBOX) > before else None


@pytest.fixture
def linked(client):
    assert "綁定完成" in say(client, bot.new_code("P1"))
    return client


def test_bad_signature(client):
    assert post(client, event("hi"), sig="x").status_code == 403


def test_code_works_once_and_guessing_is_limited(client):
    code = bot.new_code("P1")
    assert "綁定完成" in say(client, code)
    assert "不正確" in say(client, code, user="U2")
    for _ in range(4):
        say(client, "AAAABBBBCCCC", user="U2")
    assert "次數過多" in say(client, "AAAABBBBCCCC", user="U2")


def test_redelivered_event_is_processed_once(linked):
    say(linked, "血糖 120", eid="same")
    assert say(linked, "血糖 120", eid="same") is None
    assert len(bot.run("SELECT * FROM records")) == 1


def test_group_messages_are_ignored(linked):
    assert say(linked, "我的血糖 60", source="group") is None


def test_amount_is_asked_before_calories_and_saving(linked):
    assert "您要吃多少" in say(linked, "芭樂")
    assert "還沒有算好" in say(linked, "儲存這餐")
    assert "沒聽懂份量" in say(linked, "很多")
    assert "約 90 kcal" in say(linked, "1.5 份")
    assert "已儲存" in say(linked, "儲存這餐")
    assert json.loads(bot.run("SELECT value FROM records WHERE kind='meal'")[0]["value"])["kcal"] == 90


def test_low_glucose_wins_over_a_dose_question(linked):
    assert "15 公克糖" in say(linked, "血糖 45，胰島素要打幾單位？")
    assert len(bot.run("SELECT * FROM alerts")) == 1
    assert "不能回答胰島素" in say(linked, "胰島素要打多少")


def test_reply_to_a_scheduled_question_has_a_context(linked):
    assert "沒聽懂" in say(linked, "3")
    bot.ask_scheduled("P1", "mood")
    assert "已記錄" in say(linked, "0")
    assert bot.run("SELECT value FROM records WHERE kind='mood'")[0]["value"] == "0"


def test_unlink_stops_storage(linked):
    assert "已解除" in say(linked, "解除綁定")
    assert say(linked, "血糖 120") == bot.WELCOME
    assert not bot.run("SELECT * FROM records")


def test_text_waits_for_the_photo_but_low_glucose_does_not(linked, monkeypatch):
    async def slow(pid, message_id):
        await asyncio.sleep(0.2)
        return bot.ask_amount(pid, "guava")

    monkeypatch.setattr(bot, "on_photo", slow)
    photo = event("")
    photo["message"] = {"type": "image", "id": "9"}

    async def go():
        first = asyncio.create_task(bot.process(photo))
        await asyncio.sleep(0.05)
        await asyncio.gather(first, bot.process(event("2 份")), bot.process(event("血糖 50")))

    bot.OUTBOX.clear()
    asyncio.run(go())
    texts = [m["text"] for m in bot.OUTBOX]
    assert "偏低" in texts[0] and "您要吃多少" in texts[1] and "約 120 kcal" in texts[2]


def test_expired_reply_token_falls_back_to_push(client, monkeypatch):
    calls = []

    class Fake:
        def __init__(self, **_): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *_): ...
        async def post(self, url, json):
            calls.append(url.rsplit("/", 1)[1])
            return type("R", (), {"status_code": 400 if url.endswith("reply") else 200})

    monkeypatch.setattr(bot, "DEMO", False)
    monkeypatch.setattr(bot.httpx, "AsyncClient", Fake)
    asyncio.run(bot.answer("U1", "old", "hi"))
    assert calls == ["reply", "push"]
