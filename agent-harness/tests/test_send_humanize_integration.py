"""Integration tests for humanized typing in send_message."""

import types
from unittest.mock import MagicMock

from cli_anything.whatsapp.core import actions, chat_list, search
from cli_anything.whatsapp.core.service import WhatsAppService
from tests.test_whatsapp_dom import chat, make_backend


def _sleeper(rec):
    def sl(seconds):
        rec.append(seconds)

    return sl


def test_send_humanized_default():
    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    b.poll_timeout = 1.0
    b.poll_interval = 0.0
    rec = []
    b.sleeper = _sleeper(rec)
    # make composer clear after send
    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js:
            return types.SimpleNamespace(data="")
        return orig(js)

    b.evaluate.side_effect = ev
    res = actions.send_message(b, "Alice", "hi", confirm=True)
    assert res["sent"] is True
    # type_text per char
    typed = [c.args[0] for c in b.type_text.call_args_list]
    assert "".join(typed) == "hi"
    # no fill of full body
    fills = [c for c in b.fill.call_args_list if len(c.args) >= 2 and c.args[1] == "hi"]
    assert not fills
    # Enter sent
    assert any(c.args and c.args[0] == "Enter" for c in b.keys.call_args_list)
    assert len(rec) > 0


def test_send_legacy_no_sleeps():
    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    b.poll_timeout = 1.0
    b.poll_interval = 0.0
    b.sleeper = lambda x: None
    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js:
            return types.SimpleNamespace(data="")
        return orig(js)

    b.evaluate.side_effect = ev
    # track type_text
    calls = {"t": []}
    b.type_text = lambda ch: calls["t"].append(ch)
    res = actions.send_message(b, "Alice", "hi", confirm=True, humanize=False)
    assert res["sent"] is True
    fills = [c for c in b.fill.call_args_list if len(c.args) >= 2 and c.args[1] == "hi"]
    assert fills
    assert calls["t"] == []


def test_send_humanized_fallback_to_fill():
    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    b.poll_timeout = 1.0
    b.poll_interval = 0.0
    b.sleeper = lambda x: None
    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js:
            return types.SimpleNamespace(data="")
        return orig(js)

    b.evaluate.side_effect = ev
    b.type_text = lambda ch: (_ for _ in ()).throw(RuntimeError("boom"))
    res = actions.send_message(b, "Alice", "hi", confirm=True, humanize=True)
    assert res["sent"] is True
    fills = [c for c in b.fill.call_args_list if len(c.args) >= 2 and c.args[1] == "hi"]
    assert fills


def test_send_guard_confirm_and_empty():
    from cli_anything.whatsapp.utils.errors import ActionRefusedError, WhatsAppError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    with __import__("pytest").raises(ActionRefusedError):
        actions.send_message(b, "Alice", "hi", confirm=False)
    with __import__("pytest").raises(WhatsAppError):
        actions.send_message(b, "Alice", "", confirm=True)


def test_service_propagation(monkeypatch):

    svc = WhatsAppService(backend=MagicMock(), brave=MagicMock(), humanize=True)
    svc._bound = True
    monkeypatch.setattr(chat_list, "open_chat", lambda *a, **k: {"chat": "Alice", "verified": True})
    monkeypatch.setattr(actions, "send_message", lambda *a, **k: {"sent": True, "chat": "Alice", "length": 2})
    seen = {}

    def fake_send(backend, chat, message, confirm=True, humanize=None):
        seen["send_humanize"] = humanize
        return {"sent": True, "chat": chat, "length": len(message)}

    monkeypatch.setattr(actions, "send_message", fake_send)
    svc.send("Alice", "hi", confirm=True)
    assert seen["send_humanize"] is True

    # read
    seen2 = {}

    def fake_open(backend, chat, humanize=None, **k):
        seen2["open_humanize"] = humanize
        return {"chat": chat, "verified": True}

    monkeypatch.setattr(chat_list, "open_chat", fake_open)
    monkeypatch.setattr(__import__("cli_anything.whatsapp.core.messages", fromlist=["x"]), "read_messages", lambda *a, **k: [])
    svc.read("Alice")
    assert seen2["open_humanize"] is True

    # search global
    seen3 = {}

    def fake_sg(backend, query, keep=False, sleeper=None, humanize=None, **k):
        seen3["sg_humanize"] = humanize
        return []

    monkeypatch.setattr(search, "search_global", fake_sg)
    monkeypatch.setattr(search, "search_in_chat", lambda *a, **k: [])
    svc.search("q")
    assert seen3["sg_humanize"] is True

    # None respected
    svc2 = WhatsAppService(backend=MagicMock(), brave=MagicMock(), humanize=None)
    svc2._bound = True
    seen4 = {}

    def fake_send2(backend, chat, message, confirm=True, humanize=None):
        seen4["h"] = humanize
        return {"sent": True, "chat": chat, "length": len(message)}

    monkeypatch.setattr(actions, "send_message", fake_send2)
    svc2.send("Alice", "hi", confirm=True)
    assert seen4["h"] is None


def _clear_composer_eval(b):
    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js:
            return types.SimpleNamespace(data="")
        return orig(js)

    b.evaluate.side_effect = ev


def test_send_partial_typing_failure_cleans_composer_once():
    from cli_anything.whatsapp.core.selectors import COMPOSER

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    b.poll_timeout = 1.0
    b.poll_interval = 0.0
    b.sleeper = lambda x: None
    _clear_composer_eval(b)
    calls = {"n": 0}

    def tt(ch):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")

    b.type_text = tt
    actions.send_message(b, "Alice", "abc", confirm=True, humanize=True)
    fills = [tuple(c.args) for c in b.fill.call_args_list]
    assert (COMPOSER, "") in fills
    # full text inserted exactly once after cleanup
    assert fills.count((COMPOSER, "abc")) == 1
    # cleanup happens before full insertion
    assert fills.index((COMPOSER, "")) < fills.index((COMPOSER, "abc"))


def test_send_final_pause_sleeper_failure_does_not_fallback(monkeypatch):
    from cli_anything.whatsapp.core import actions as actions_mod

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    b.poll_timeout = 1.0
    b.poll_interval = 0.0
    _clear_composer_eval(b)

    def sleeper(seconds):
        if seconds == 999:
            raise RuntimeError("final pause failed")

    b.sleeper = sleeper
    monkeypatch.setattr(actions_mod, "final_enter_pause", lambda *a, **k: 999)
    try:
        actions.send_message(b, "Alice", "abc", confirm=True, humanize=True)
    except RuntimeError as e:
        assert "final pause failed" in str(e)
    else:
        raise AssertionError("expected final pause failure to propagate")
    # no fallback full-text fill
    fills = [tuple(c.args) for c in b.fill.call_args_list]
    assert (actions_mod.COMPOSER, "abc") not in fills


def test_service_scoped_search_passes_sleeper_and_verified_chat(monkeypatch):
    svc = WhatsAppService(backend=MagicMock(), brave=MagicMock(), humanize=True)
    svc.brave.sleeper = lambda s: None
    svc._bound = True
    seen = {}

    def fake_open(backend, chat, humanize=None, sleeper=None):
        seen["open"] = (chat, humanize, sleeper)
        return {"chat": "Alice", "verified": True}

    def fake_in_chat(backend, query, chat_name=None, keep=False, sleeper=None, humanize=None):
        seen["in_chat"] = (query, chat_name, sleeper, humanize)
        return [{"chat": chat_name, "snippet": "x", "type": "message"}]

    monkeypatch.setattr(chat_list, "open_chat", fake_open)
    monkeypatch.setattr(search, "search_in_chat", fake_in_chat)
    res = svc.search("x", chat="Alice")
    assert res == [{"chat": "Alice", "snippet": "x", "type": "message"}]
    assert seen["open"] == ("Alice", True, svc.brave.sleeper)
    assert seen["in_chat"] == ("x", "Alice", svc.brave.sleeper, True)
