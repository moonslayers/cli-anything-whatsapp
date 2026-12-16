"""Unit tests for the real-UI search adapter (global sidebar + in-chat).

No browser: a fake backend models the WhatsApp search inputs, the in-chat
drawer and the rendered result rows.
"""

import pytest

from cli_anything.whatsapp.core import search
from cli_anything.whatsapp.core.selectors import GLOBAL_SEARCH_INPUT, IN_CHAT_SEARCH_INPUT
from cli_anything.whatsapp.utils.errors import PreconditionError

SEARCH_BUTTON = '#main header button[aria-label="Search"]'


class FakeSearchBackend:
    """Small state machine for the WhatsApp search UI."""

    def __init__(
        self,
        active_title="Alice",
        drawer_opens=True,
        global_rows=None,
        global_no_results=False,
        normal_rows=None,
        global_highlights=0,
        in_chat_results=None,
        in_chat_no_results=False,
        fill_errors=None,
        click_errors=None,
        escape_closes_drawer=True,
        echo_query=True,
    ):
        self.poll_timeout = 1.0
        self.poll_interval = 0.01
        self.calls = []
        self.active_title = active_title
        self.drawer_opens = drawer_opens
        self.drawer_open = False
        self.global_value = ""
        self.in_chat_value = ""
        self.global_rows = global_rows or []
        self.normal_rows = (
            normal_rows
            if normal_rows is not None
            else [
                {"kind": "chat", "chat": "Zoe", "snippet": "previous"},
            ]
        )
        self.global_no_results = global_no_results
        self.global_highlights = global_highlights
        self.in_chat_results = in_chat_results or []
        self.in_chat_no_results = in_chat_no_results
        self.fill_errors = fill_errors or {}
        self.click_errors = click_errors or set()
        self.escape_closes_drawer = escape_closes_drawer
        self.echo_query = echo_query

    def evaluate(self, js):
        self.calls.append(("eval", js))
        if "qrcode" in js and "chat-list" in js:
            return {"state": "ready", "host": "web.whatsapp.com", "ready_state": "complete"}
        if "conversation-info-header-chat-title" in js:
            return self.active_title
        if "cli-search-global-snapshot" in js:
            if not self.global_value:
                return {
                    "has_input": True,
                    "query": "",
                    "no_results": False,
                    "rows": self.normal_rows,
                }
            return {
                "has_input": True,
                "query": self.global_value,
                "no_results": self.global_no_results,
                "highlights": self.global_highlights,
                "rows": self.global_rows,
            }
        if "cli-search-drawer-probe" in js:
            return {
                "drawer": self.drawer_open,
                "input": self.drawer_open,
                "query": self.in_chat_value,
            }
        if "cli-search-in-chat-snapshot" in js:
            return {
                "drawer": self.drawer_open,
                "input": self.drawer_open,
                "query": self.in_chat_value,
                "results": self.in_chat_results,
                "no_results": self.in_chat_no_results,
            }
        return None

    def click(self, selector):
        self.calls.append(("click", selector))
        if selector in self.click_errors:
            raise RuntimeError(f"no element: {selector}")
        if selector == SEARCH_BUTTON:
            if self.drawer_opens:
                self.drawer_open = True
            return
        if selector in (GLOBAL_SEARCH_INPUT, IN_CHAT_SEARCH_INPUT):
            return
        if selector.startswith('[data-testid="drawer-right"] button'):
            if self.drawer_open:
                self.drawer_open = False
                return
        raise RuntimeError(f"no element: {selector}")

    def fill(self, selector, value):
        self.calls.append(("fill", selector, value))
        if (selector, value) in self.fill_errors:
            raise RuntimeError(self.fill_errors[(selector, value)])
        if selector == GLOBAL_SEARCH_INPUT:
            self.global_value = value
        elif selector == IN_CHAT_SEARCH_INPUT:
            self.in_chat_value = value

    def type_text(self, value):
        self.calls.append(("type_text", value))
        if GLOBAL_SEARCH_INPUT in [c[1] for c in self.calls if c[0] == "click"] or True:
            pass
        # echo to whichever input is "active": prefer global if no drawer
        if self.drawer_open:
            self.in_chat_value = (self.in_chat_value or "") + value
        else:
            self.global_value = (self.global_value or "") + value

    def keys(self, key):
        self.calls.append(("keys", key))
        if key == "Escape" and self.escape_closes_drawer:
            self.drawer_open = False

    def fills(self):
        return [c for c in self.calls if c[0] == "fill"]

    def clicks(self):
        return [c for c in self.calls if c[0] == "click"]


def _run(fn, backend, *args, **kwargs):
    kwargs.setdefault("timeout", 0.5)
    kwargs.setdefault("interval", 0.01)
    kwargs.setdefault("sleeper", lambda seconds: None)
    return fn(backend, *args, **kwargs)


# ---- global search -------------------------------------------------------


def test_global_search_uses_sidebar_input_and_parses_all_result_kinds():
    # "zzz" matches nothing in the fake rows: results come from WhatsApp's UI,
    # not from local substring filtering of chat names.
    b = FakeSearchBackend(
        global_rows=[
            {"kind": "header"},
            {"kind": "chat", "chat": "Alice", "snippet": "hi"},
            {"kind": "message", "chat": "Bob", "snippet": "zzz there", "timestamp": "10:00"},
            {"kind": "contact", "chat": "Carol", "snippet": ""},
        ]
    )
    res = _run(search.search_global, b, "zzz", humanize=False)
    assert [r["type"] for r in res] == ["chat", "message", "contact"]
    assert res[0] == {"chat": "Alice", "snippet": "hi", "type": "chat"}
    assert res[1] == {
        "chat": "Bob",
        "snippet": "zzz there",
        "type": "message",
        "timestamp": "10:00",
    }
    assert res[2]["chat"] == "Carol"
    # typed into the real sidebar input, then cleared
    assert b.fills()[0] == ("fill", GLOBAL_SEARCH_INPUT, "zzz")
    assert b.fills()[-1] == ("fill", GLOBAL_SEARCH_INPUT, "")


def test_global_search_no_results_returns_empty_and_clears():
    b = FakeSearchBackend(global_no_results=True)
    res = _run(search.search_global, b, "nothing-matches", humanize=False)
    assert res == []
    assert b.fills()[0][2] == "nothing-matches"
    assert b.fills()[-1] == ("fill", GLOBAL_SEARCH_INPUT, "")


def test_global_search_times_out_actionably_and_clears():
    # Only plain chat rows (like the normal sidebar) -> never accepted.
    b = FakeSearchBackend(global_rows=[{"kind": "chat", "chat": "Alice", "snippet": "hi"}])
    with pytest.raises(PreconditionError, match="did not appear"):
        _run(search.search_global, b, "slow", timeout=0.05)
    assert b.fills()[-1] == ("fill", GLOBAL_SEARCH_INPUT, "")


def test_global_search_stuck_ui_not_mistaken_for_results():
    # A stuck WhatsApp search shows the section header but keeps the unfiltered
    # chat list: it must time out instead of returning every chat.
    b = FakeSearchBackend(
        global_rows=[
            {"kind": "header"},
            {"kind": "chat", "chat": "Zoe", "snippet": "previous"},
        ]
    )
    with pytest.raises(PreconditionError, match="did not appear"):
        _run(search.search_global, b, "ok", timeout=0.05)


def test_global_search_broad_query_with_highlights_is_accepted():
    # A broad query can match every visible chat (same names as before) while
    # WhatsApp still applied the search: match highlights prove it ran.
    b = FakeSearchBackend(
        global_rows=[
            {"kind": "header"},
            {"kind": "chat", "chat": "Zoe", "snippet": "previous"},
        ],
        global_highlights=3,
    )
    res = _run(search.search_global, b, "a")
    assert [r["chat"] for r in res] == ["Zoe"]


def test_global_search_clear_failure_is_actionable():
    b = FakeSearchBackend(
        global_no_results=True,
        fill_errors={(GLOBAL_SEARCH_INPUT, ""): "clear blocked"},
    )
    with pytest.raises(PreconditionError, match="[Cc]ould not clear"):
        _run(search.search_global, b, "q")


def test_global_search_special_characters_are_passed_to_input():
    query = 'he said "hi" 👋'
    b = FakeSearchBackend(global_rows=[{"kind": "header"}])
    _run(search.search_global, b, query, humanize=False)
    assert b.fills()[0] == ("fill", GLOBAL_SEARCH_INPUT, query)


def test_global_search_normalizes_newlines_and_tabs():
    b = FakeSearchBackend(global_rows=[{"kind": "header"}])
    _run(search.search_global, b, "hello\n\tworld", humanize=False)
    assert b.fills()[0] == ("fill", GLOBAL_SEARCH_INPUT, "hello world")


@pytest.mark.parametrize("query", ["", "   ", "\n\t", None, 42])
def test_empty_or_invalid_query_rejected_without_touching_page(query):
    b = FakeSearchBackend()
    with pytest.raises(PreconditionError, match="query"):
        _run(search.search_global, b, query)
    assert b.calls == []


# ---- in-chat search ------------------------------------------------------


def test_in_chat_search_opens_drawer_types_query_and_parses_results():
    b = FakeSearchBackend(
        in_chat_results=[
            {"sender": "", "timestamp": "10:00", "snippet": "hello"},
            {"sender": "Bob", "timestamp": "10:01", "snippet": "hello again"},
        ]
    )
    res = _run(search.search_in_chat, b, "hello", "Alice", humanize=False)
    assert [r["type"] for r in res] == ["message", "message"]
    assert all(r["chat"] == "Alice" for r in res)
    assert res[0]["snippet"] == "hello" and res[0]["timestamp"] == "10:00"
    assert "sender" not in res[0]
    assert res[1]["sender"] == "Bob"
    assert ("click", SEARCH_BUTTON) in b.clicks()
    assert ("fill", IN_CHAT_SEARCH_INPUT, "hello") in b.calls
    # drawer restored: query cleared + closed
    assert ("fill", IN_CHAT_SEARCH_INPUT, "") in b.calls
    assert b.drawer_open is False


def test_in_chat_search_no_results_returns_empty_and_closes():
    b = FakeSearchBackend(in_chat_no_results=True)
    res = _run(search.search_in_chat, b, "nothing", "Alice")
    assert res == []
    assert b.drawer_open is False


def test_in_chat_search_timeout_closes_drawer_and_raises():
    b = FakeSearchBackend()
    with pytest.raises(PreconditionError, match="did not appear"):
        _run(search.search_in_chat, b, "slow", "Alice", timeout=0.05)
    assert b.drawer_open is False


def test_in_chat_search_button_missing_is_actionable():
    b = FakeSearchBackend(click_errors={SEARCH_BUTTON})
    with pytest.raises(PreconditionError, match="in-chat search button"):
        _run(search.search_in_chat, b, "q", "Alice")


def test_in_chat_search_drawer_never_opens_times_out():
    b = FakeSearchBackend(drawer_opens=False)
    with pytest.raises(PreconditionError, match="did not open"):
        _run(search.search_in_chat, b, "q", "Alice", timeout=0.05)


def test_in_chat_search_close_failure_is_actionable():
    b = FakeSearchBackend(
        escape_closes_drawer=False,
        click_errors={f'[data-testid="drawer-right"] button[aria-label="{label}"]' for label in ("Close", "Cerrar")} | {'[data-testid="drawer-right"] button'},
    )
    with pytest.raises(PreconditionError, match="[Cc]ould not close"):
        _run(search.search_in_chat, b, "q", "Alice", timeout=0.05)


def test_in_chat_search_uses_active_chat_title_when_not_given():
    b = FakeSearchBackend(active_title="Alice", in_chat_results=[{"snippet": "x"}])
    res = _run(search.search_in_chat, b, "x")
    assert res[0]["chat"] == "Alice"


def test_in_chat_search_without_open_chat_is_actionable():
    b = FakeSearchBackend(active_title="")
    with pytest.raises(PreconditionError, match="open chat"):
        _run(search.search_in_chat, b, "x")


def test_in_chat_search_refuses_mismatched_open_chat():
    b = FakeSearchBackend(active_title="Alice")
    with pytest.raises(PreconditionError, match="does not match"):
        _run(search.search_in_chat, b, "x", "Bob")
    assert not [c for c in b.calls if c[0] == "click"]


def test_search_never_touches_composer_or_send():
    b = FakeSearchBackend(global_rows=[{"kind": "header"}], in_chat_results=[{"snippet": "x"}])
    _run(search.search_global, b, "q")
    _run(search.search_in_chat, b, "q", "Alice")
    selectors = [c[1] for c in b.calls if c[0] in ("click", "fill")]
    assert all("compose" not in s and "send" not in s.lower() for s in selectors)


# ---- service wiring ------------------------------------------------------


def _bound_service():
    from cli_anything.whatsapp.core.service import WhatsAppService

    svc = WhatsAppService()
    svc._bound = True
    return svc


def test_service_global_search_uses_real_ui_and_applies_limit(monkeypatch):
    svc = _bound_service()
    seen = {}

    def fake_global(backend, query, **kwargs):
        seen["args"] = (backend, query)
        return [{"chat": "A"}, {"chat": "B"}, {"chat": "C"}]

    monkeypatch.setattr(search, "search_global", fake_global)
    res = svc.search("q", limit=2)
    assert res == [{"chat": "A"}, {"chat": "B"}]
    assert seen["args"] == (svc.brave, "q")


def test_service_scoped_search_opens_chat_and_passes_verified_name(monkeypatch):
    svc = _bound_service()
    seen = {}

    def fake_open(backend, name, humanize=None, sleeper=None):
        return {"opened": True, "verified": True, "chat": "Alice Verified"}

    def fake_in_chat(backend, query, chat_name=None, **kwargs):
        seen["args"] = (backend, query, chat_name)
        return [{"chat": chat_name, "snippet": "x", "type": "message"}]

    monkeypatch.setattr("cli_anything.whatsapp.core.chat_list.open_chat", fake_open)
    monkeypatch.setattr(search, "search_in_chat", fake_in_chat)
    res = svc.search("x", chat="Alice", limit=5)
    assert res == [{"chat": "Alice Verified", "snippet": "x", "type": "message"}]
    assert seen["args"] == (svc.brave, "x", "Alice Verified")


def test_service_rejects_negative_limit():
    svc = _bound_service()
    with pytest.raises(PreconditionError, match="limit"):
        svc.search("q", limit=-1)


def test_clear_search_adapter():
    b = FakeSearchBackend()
    b.global_value = "hi"
    # simulate clear by making fill reset value
    orig_fill = b.fill

    def fill(sel, val):
        if val == "":
            b.global_value = ""
        orig_fill(sel, val)

    b.fill = fill
    res = search.clear_search(b)
    assert res["cleared"] is True
    assert res["global_query"] == ""
    assert res["drawer_open"] is False
