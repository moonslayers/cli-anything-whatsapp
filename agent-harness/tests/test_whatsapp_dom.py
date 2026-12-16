import types
from unittest.mock import MagicMock

import pytest


def make_backend(state="ready", chats=None, current="", msgs=None):
    b = MagicMock()

    def evaluate(js):
        if "qrcode" in js and "chat-list" in js:
            return types.SimpleNamespace(data=state)
        if "cell-frame-container" in js:
            return types.SimpleNamespace(data=chats or [])
        if "conversation-info-header-chat-title" in js:
            return types.SimpleNamespace(data=current)
        if "msg-container" in js:
            return types.SimpleNamespace(data=msgs or [])
        return types.SimpleNamespace(data=None)

    b.evaluate.side_effect = evaluate
    return b


def chat(name, row, unread=0, archived=False, is_row=True, has_title=True, last="preview"):
    return {
        "index": 0,
        "name": name,
        "last_message": last,
        "unread": unread,
        "_row": row,
        "_is_row": is_row,
        "_archived": archived,
        "_has_title": has_title,
    }


def test_state_qr():
    from cli_anything.whatsapp.core.chat_list import detect_state

    b = MagicMock()
    b.evaluate.return_value = types.SimpleNamespace(data="qr")
    with pytest.raises(Exception):
        detect_state(b)


def test_list_chats_excludes_archived_entry_and_section_rows():
    from cli_anything.whatsapp.core.chat_list import list_chats

    raw = [
        chat("Archived", None, unread=6, archived=True, is_row=False),
        chat("Section header", None, is_row=False),
        chat("Alice", "list-item-0", unread=2),
        chat("Bob", "list-item-1"),
        chat("", "list-item-2"),
    ]
    b = make_backend(chats=raw)
    res = list_chats(b, limit=200)
    assert [c["name"] for c in res] == ["Alice", "Bob"]
    # indexes are renumbered over real rows only
    assert [c["index"] for c in res] == [0, 1]


def test_list_chats_limit_and_unread_apply_after_filtering():
    from cli_anything.whatsapp.core.chat_list import list_chats

    raw = [
        chat("Archived", None, unread=9, archived=True, is_row=False),
        chat("Alice", "list-item-0", unread=2),
        chat("Bob", "list-item-1", unread=0),
        chat("Carol", "list-item-2", unread=1),
    ]
    b = make_backend(chats=raw)
    assert [c["name"] for c in list_chats(b, limit=2)] == ["Alice", "Bob"]
    assert [c["name"] for c in list_chats(b, unread_only=True, limit=5)] == ["Alice", "Carol"]


def test_open_chat_clicks_row_and_verifies_header():
    from cli_anything.whatsapp.core.chat_list import open_chat

    b = make_backend(chats=[chat("Alice", "list-item-0"), chat("Bob", "list-item-1")], current="")
    b.evaluate.side_effect = [
        types.SimpleNamespace(data="ready"),  # detect_state (open_chat)
        types.SimpleNamespace(data="ready"),  # detect_state (list_chats)
        types.SimpleNamespace(data=[chat("Alice", "list-item-0")]),  # list_chats
        types.SimpleNamespace(data=""),  # header before click
        types.SimpleNamespace(data="Alice"),  # header after click
    ]
    res = open_chat(b, "Alice")
    assert res == {"opened": True, "already_open": False, "chat": "Alice", "verified": True}
    b.click.assert_called_once_with('[data-testid="list-item-0"]')


def test_open_chat_raises_when_header_never_matches():
    from cli_anything.whatsapp.core.chat_list import open_chat
    from cli_anything.whatsapp.utils.errors import PreconditionError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="")
    b.evaluate.side_effect = [
        types.SimpleNamespace(data="ready"),
        types.SimpleNamespace(data="ready"),
        types.SimpleNamespace(data=[chat("Alice", "list-item-0")]),
        types.SimpleNamespace(data="Bob"),  # header before click
    ] + [types.SimpleNamespace(data="Bob")] * 10  # never switches
    with pytest.raises(PreconditionError, match="Could not open chat"):
        open_chat(b, "Alice")


def test_open_chat_not_found():
    from cli_anything.whatsapp.core.chat_list import open_chat
    from cli_anything.whatsapp.utils.errors import PreconditionError

    b = make_backend(chats=[chat("Alice", "list-item-0")])
    with pytest.raises(PreconditionError, match="Chat not found"):
        open_chat(b, "Nope")


def test_open_chat_already_open_does_not_click():
    from cli_anything.whatsapp.core.chat_list import open_chat

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    res = open_chat(b, "Alice")
    assert res["already_open"] is True
    b.click.assert_not_called()


def test_parse_pre_plain_text():
    from cli_anything.whatsapp.core.messages import parse_pre_plain_text

    assert parse_pre_plain_text("[11:19, 12/15/2026] Alice: ") == ("Alice", "11:19")
    assert parse_pre_plain_text("[11:19, 12/15/2026] J Marquez: ") == ("J Marquez", "11:19")
    assert parse_pre_plain_text("") == (None, None)


def test_normalize_messages_text_link_media_system():
    from cli_anything.whatsapp.core.messages import normalize_messages

    raw = [
        # incoming text
        {
            "pre": "[11:19, 12/15/2026] Alice: ",
            "metaText": "11:19",
            "align": "flex-start",
            "texts": ["hello there"],
            "emojis": [],
            "hasMedia": False,
        },
        # outgoing text
        {
            "pre": "[11:20, 12/15/2026] Me: ",
            "metaText": "11:20",
            "align": "flex-end",
            "texts": ["hi back"],
            "emojis": [],
            "hasMedia": False,
        },
        # outgoing media, no pre: sender inferred from own outgoing name, meta time
        {
            "pre": "",
            "metaText": "14:20",
            "align": "flow-end",
            "texts": [],
            "emojis": [],
            "hasMedia": True,
        },
        # incoming media, no pre: sender inferred in a 1:1 chat
        {
            "pre": "",
            "metaText": "14:21",
            "align": "flow-start",
            "texts": [],
            "emojis": [],
            "hasMedia": True,
        },
        # link message: URL is real text, preview title is not part of texts
        {
            "pre": "[14:22, 12/15/2026] Alice: ",
            "metaText": "14:22",
            "align": "flow-start",
            "texts": ["https://example.com"],
            "emojis": [],
            "hasMedia": False,
        },
        # system row: no text, no media, centered layout
        {
            "pre": "",
            "metaText": "",
            "align": "center",
            "texts": [],
            "emojis": [],
            "hasMedia": False,
        },
        # emoji-only message
        {
            "pre": "[14:23, 12/15/2026] Alice: ",
            "metaText": "14:23",
            "align": "flow-start",
            "texts": [],
            "emojis": ["🙂"],
            "hasMedia": False,
        },
    ]
    msgs = normalize_messages(raw, chat_name="Alice")
    assert [m["direction"] for m in msgs] == ["in", "out", "out", "in", "in", "in", "in"]
    assert msgs[0] == {
        "direction": "in",
        "sender": "Alice",
        "timestamp": "11:19",
        "text": "hello there",
    }
    assert msgs[1]["sender"] == "Me" and msgs[1]["timestamp"] == "11:20"
    assert msgs[2] == {"direction": "out", "sender": "Me", "timestamp": "14:20", "text": "[media]"}
    assert msgs[3] == {
        "direction": "in",
        "sender": "Alice",
        "timestamp": "14:21",
        "text": "[media]",
    }
    assert msgs[4]["text"] == "https://example.com"
    assert msgs[5]["text"] == "[system]"
    assert msgs[6]["text"] == "🙂"


def test_normalize_messages_group_incoming_media_keeps_unknown_sender():
    from cli_anything.whatsapp.core.messages import normalize_messages

    raw = [
        {
            "pre": "[10:00, 12/15/2026] Alice: ",
            "metaText": "10:00",
            "align": "flow-start",
            "texts": ["a"],
            "emojis": [],
            "hasMedia": False,
        },
        {
            "pre": "[10:01, 12/15/2026] Bob: ",
            "metaText": "10:01",
            "align": "flow-start",
            "texts": ["b"],
            "emojis": [],
            "hasMedia": False,
        },
        {
            "pre": "",
            "metaText": "10:02",
            "align": "flow-start",
            "texts": [],
            "emojis": [],
            "hasMedia": True,
        },
    ]
    msgs = normalize_messages(raw, chat_name="Team")
    assert msgs[2]["sender"] is None and msgs[2]["text"] == "[media]"


def test_read_messages_limit_applies_after_normalization():
    from cli_anything.whatsapp.core.messages import read_messages

    raw = [
        {
            "pre": "[1:00, 12/15/2026] Alice: ",
            "metaText": "1:00",
            "align": "flow-start",
            "texts": ["one"],
            "emojis": [],
            "hasMedia": False,
        },
        {
            "pre": "[1:01, 12/15/2026] Alice: ",
            "metaText": "1:01",
            "align": "flow-start",
            "texts": ["two"],
            "emojis": [],
            "hasMedia": False,
        },
    ]
    b = MagicMock()
    b.evaluate.return_value = types.SimpleNamespace(data=raw)
    res = read_messages(b, limit=1, chat_name="Alice")
    assert len(res) == 1 and res[0]["text"] == "two"


def test_send_action_opens_verified_chat():
    from cli_anything.whatsapp.core.actions import send_message

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    res = send_message(b, "Alice", "hi", confirm=True)
    assert res["sent"] is True
    b.keys.assert_called()


def test_service_read_does_not_read_when_open_chat_fails(monkeypatch):
    from cli_anything.whatsapp.core import chat_list, messages
    from cli_anything.whatsapp.core.service import WhatsAppService
    from cli_anything.whatsapp.utils.errors import PreconditionError

    svc = WhatsAppService(backend=MagicMock(), brave=MagicMock())
    svc._bound = True

    def fail(*a, **k):
        raise PreconditionError("could not open")

    monkeypatch.setattr(chat_list, "open_chat", fail)
    called = []
    monkeypatch.setattr(messages, "read_messages", lambda *a, **k: called.append(1) or [])
    with pytest.raises(PreconditionError):
        svc.read("Alice")
    assert called == []


def test_service_limit_negative_raises(monkeypatch):
    from cli_anything.whatsapp.core.service import WhatsAppService
    from cli_anything.whatsapp.utils.errors import PreconditionError

    svc = WhatsAppService(backend=MagicMock(), brave=MagicMock())
    svc._bound = True
    for method, args in (("chats", ()), ("read", ("Alice",)), ("search", ("q",))):
        with pytest.raises(PreconditionError):
            if method == "chats":
                svc.chats(limit=-1)
            elif method == "read":
                svc.read("Alice", limit=-1)
            else:
                svc.search("q", limit=-1)


def test_read_messages_limit_zero_empty():
    from cli_anything.whatsapp.core.messages import read_messages

    raw = [
        {
            "pre": "[1:00, 12/15/2026] Alice: ",
            "metaText": "1:00",
            "align": "flow-start",
            "texts": ["one"],
            "emojis": [],
            "hasMedia": False,
        }
    ]
    b = MagicMock()
    b.evaluate.return_value = types.SimpleNamespace(data=raw)
    assert read_messages(b, limit=0) == []


def test_send_message_confirm_false_raises():
    from cli_anything.whatsapp.core.actions import send_message
    from cli_anything.whatsapp.utils.errors import ActionRefusedError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    with pytest.raises(ActionRefusedError):
        send_message(b, "Alice", "hi", confirm=False)


def test_send_message_empty_text_raises():
    from cli_anything.whatsapp.core.actions import send_message
    from cli_anything.whatsapp.utils.errors import WhatsAppError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    with pytest.raises(WhatsAppError):
        send_message(b, "Alice", "   ", confirm=True)


def test_send_message_verification_failure_raises():
    from cli_anything.whatsapp.core.actions import send_message
    from cli_anything.whatsapp.utils.errors import PreconditionError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    # make evaluate return non-empty composer for the verification call
    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js or "innerText || c.textContent" in js:
            return types.SimpleNamespace(data="leftover")
        return orig(js)

    b.evaluate.side_effect = ev
    with pytest.raises(PreconditionError):
        send_message(b, "Alice", "hi", confirm=True)


def test_send_message_composer_clears_after_retries():
    from cli_anything.whatsapp.core.actions import send_message

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    calls = {"n": 0}

    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js:
            calls["n"] += 1
            if calls["n"] == 1:
                return types.SimpleNamespace(data="leftover")
            return types.SimpleNamespace(data="")
        return orig(js)

    b.evaluate.side_effect = ev
    b.poll_timeout = 1.0
    b.poll_interval = 0.0
    b.sleeper = lambda x: None
    res = send_message(b, "Alice", "hi", confirm=True)
    assert res["sent"] is True
    assert calls["n"] > 1


def test_send_message_composer_never_clears_raises():
    from cli_anything.whatsapp.core.actions import send_message
    from cli_anything.whatsapp.utils.errors import PreconditionError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    orig = b.evaluate.side_effect

    def ev(js):
        if "innerText || c.textContent" in js:
            return types.SimpleNamespace(data="leftover")
        return orig(js)

    b.evaluate.side_effect = ev
    b.poll_timeout = 0.0
    b.poll_interval = 0.0
    b.sleeper = lambda x: None
    with pytest.raises(PreconditionError):
        send_message(b, "Alice", "hi", confirm=True)


def test_send_message_returns_verified_chat():
    from cli_anything.whatsapp.core import chat_list
    from cli_anything.whatsapp.core.actions import send_message

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    # force open_chat to report a different verified name
    orig_open = chat_list.open_chat
    chat_list.open_chat = lambda backend, name, exact=False, humanize=None, sleeper=None: {"chat": "Alice Verified", "verified": True}
    try:
        res = send_message(b, "Alice", "hi", confirm=True)
    finally:
        chat_list.open_chat = orig_open
    assert res["chat"] == "Alice Verified"


def test_send_message_default_confirm_refused():
    from cli_anything.whatsapp.core.actions import send_message
    from cli_anything.whatsapp.utils.errors import ActionRefusedError

    b = make_backend(chats=[chat("Alice", "list-item-0")], current="Alice")
    with pytest.raises(ActionRefusedError):
        send_message(b, "Alice", "hi")


def test_service_read_returns_target_chat_messages(monkeypatch):
    from cli_anything.whatsapp.core import chat_list, messages
    from cli_anything.whatsapp.core.service import WhatsAppService

    svc = WhatsAppService(backend=MagicMock(), brave=MagicMock())
    svc._bound = True
    monkeypatch.setattr(chat_list, "open_chat", lambda *a, **k: {"chat": "Alice", "verified": True})
    seen = {}

    def fake_read(backend, limit=20, chat_name=None):
        seen["chat_name"] = chat_name
        return [{"direction": "in", "sender": "Alice", "timestamp": "11:19", "text": "x"}]

    monkeypatch.setattr(messages, "read_messages", fake_read)
    res = svc.read("Alice", limit=5)
    assert seen["chat_name"] == "Alice"
    assert res[0]["text"] == "x"
