"""Mocked tests for open_chat sidebar-search fallback + keep/clear-search."""

import pytest

from cli_anything.whatsapp.core import chat_list
from cli_anything.whatsapp.utils.errors import PreconditionError


class FakeBackend:
    def __init__(
        self,
        chats=None,
        active_title="",
        global_rows=None,
        global_no_results=False,
        fill_errors=None,
        click_errors=None,
    ):
        self.poll_timeout = 1.0
        self.poll_interval = 0.01
        self.sleeper = lambda x: None
        self.calls = []
        self.chats = chats if chats is not None else []
        self.active_title = active_title
        self.global_rows = global_rows or []
        self.global_no_results = global_no_results
        self.global_value = ""
        self.fill_errors = fill_errors or {}
        self.click_errors = click_errors or set()

    def evaluate(self, js):
        self.calls.append(("eval", js))
        if "cli-search-global-snapshot" in js:
            if not self.global_value:
                return {"has_input": True, "query": "", "no_results": False, "rows": []}
            return {
                "has_input": True,
                "query": self.global_value,
                "no_results": self.global_no_results,
                "rows": self.global_rows,
            }
        if "conversation-info-header-chat-title" in js:
            return self.active_title
        if "cell-frame-container" in js:
            return self.chats
        if 'data-testid^="list-item-' in js:
            for r in self.global_rows:
                chat = r.get("chat")
                if chat and chat in js:
                    return f"list-item-{chat}"
            return None
        if "qrcode" in js:
            return {"state": "ready", "host": "web.whatsapp.com", "ready_state": "complete"}
        return None

    def fill(self, selector, value):
        self.calls.append(("fill", selector, value))
        if selector in self.fill_errors:
            raise RuntimeError(self.fill_errors[selector])
        self.global_value = value

    def type_text(self, value):
        self.calls.append(("type_text", value))
        self.global_value = (self.global_value or "") + value

    def click(self, selector):
        self.calls.append(("click", selector))
        if selector in self.click_errors:
            raise RuntimeError("no element")
        if selector.startswith('[data-testid="chat-list-search') or selector.startswith('[data-testid="drawer-right"'):
            return
        for r in self.global_rows:
            chat = r.get("chat")
            if chat and selector and chat in selector:
                self.active_title = chat
                return

    def wait(self, seconds=None):
        self.calls.append(("wait", seconds))


def test_fallback_exact_match_opens():
    gb = FakeBackend(
        chats=[],
        active_title="",
        global_rows=[
            {"kind": "header", "chat": "", "snippet": ""},
            {"kind": "chat", "chat": "Bob", "snippet": ""},
        ],
    )
    res = chat_list.open_chat(gb, "Bob")
    assert res["chat"] == "Bob"
    assert res["opened"] is True


def test_fallback_zero_results_raises():
    gb = FakeBackend(chats=[], global_rows=[], global_no_results=True)
    with pytest.raises(PreconditionError):
        chat_list.open_chat(gb, "Nobody")


def test_fallback_ambiguous_raises():
    gb = FakeBackend(
        chats=[],
        global_rows=[
            {"kind": "chat", "chat": "Bob A", "snippet": ""},
            {"kind": "chat", "chat": "Bob B", "snippet": ""},
        ],
    )
    with pytest.raises(PreconditionError):
        chat_list.open_chat(gb, "Bob")


def test_open_chat_existing_recent():
    gb = FakeBackend(
        chats=[
            {
                "index": 0,
                "name": "Alice",
                "last_message": "",
                "unread": 0,
                "_archived": False,
                "_is_row": True,
                "_has_title": True,
            }
        ],
        active_title="Alice",
    )
    res = chat_list.open_chat(gb, "Alice")
    assert res["already_open"] is True
