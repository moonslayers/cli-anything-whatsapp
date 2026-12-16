"""Integration tests for humanized typing in search/open_chat fallback."""

from cli_anything.whatsapp.core import chat_list, search
from cli_anything.whatsapp.core.humanize import is_humanize_enabled
from cli_anything.whatsapp.core.selectors import GLOBAL_SEARCH_INPUT, IN_CHAT_SEARCH_INPUT
from tests.test_search import FakeSearchBackend

GLOBAL = GLOBAL_SEARCH_INPUT
INCHAT = IN_CHAT_SEARCH_INPUT


class HBackend(FakeSearchBackend):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.type_text_calls = []
        self.sleeper_calls = []
        self.wait_calls = []

    def type_text(self, ch):
        self.calls.append(("type_text", ch))
        self.type_text_calls.append(ch)
        if getattr(self, "drawer_open", False):
            self.in_chat_value = (self.in_chat_value or "") + ch
        else:
            self.global_value = (self.global_value or "") + ch

    def click(self, selector):
        self.calls.append(("click", selector))
        if selector in (GLOBAL, INCHAT):
            return
        if selector.startswith('[data-testid="'):
            return
        super().click(selector)

    def evaluate(self, js):
        # Support the structural row lookup used by open_chat's CDP click.
        if "getAttribute('data-testid')" in js and "const name =" in js:
            return "list-item-0"
        return super().evaluate(js)

    def wait(self, seconds=None):
        self.wait_calls.append(seconds)


def _sleeper(rec):
    def sl(seconds):
        rec.append(seconds)

    return sl


def test_search_global_humanized():
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Alice", "snippet": "hi"}], global_no_results=True)
    rec = []
    sl = _sleeper(rec)
    search.search_global(b, "hi", timeout=0.5, interval=0.01, sleeper=sl, humanize=True)
    assert "".join(b.type_text_calls) == "hi"
    fills = [c for c in b.calls if c[0] == "fill" and len(c) == 3 and c[2] == "hi"]
    assert not fills
    assert ("fill", GLOBAL, "") in b.calls
    assert len(rec) > 0


def test_search_global_legacy():
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Alice", "snippet": "hi"}], global_no_results=True)
    rec = []
    sl = _sleeper(rec)
    search.search_global(b, "hi", timeout=0.5, interval=0.01, sleeper=sl, humanize=False)
    fills = [c for c in b.calls if c[0] == "fill" and len(c) == 3 and c[2] == "hi"]
    assert fills
    assert not b.type_text_calls


def test_search_in_chat_humanized():
    b = HBackend(in_chat_results=[{"sender": "A", "timestamp": "1", "snippet": "x"}], in_chat_no_results=True)
    rec = []
    sl = _sleeper(rec)
    search.search_in_chat(b, "hi", timeout=0.5, interval=0.01, sleeper=sl, humanize=True)
    assert "".join(b.type_text_calls) == "hi"
    assert ("fill", INCHAT, "") in b.calls
    fills_q = [c for c in b.calls if c[0] == "fill" and len(c) == 3 and c[2] == "hi"]
    assert not fills_q


def test_search_in_chat_legacy():
    b = HBackend(in_chat_results=[{"sender": "A", "timestamp": "1", "snippet": "x"}])
    search.search_in_chat(b, "hi", timeout=0.5, interval=0.01, sleeper=lambda s: None, humanize=False)
    assert not b.type_text_calls
    assert any(c[0] == "fill" and c[2] == "hi" for c in b.calls)


def test_open_chat_fallback_humanized():
    # Chat absent from rendered recents -> real global search fallback.
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Bob", "snippet": ""}], global_no_results=True)
    b.normal_rows = []
    b.active_title = "Bob"
    rec = []
    sl = _sleeper(rec)
    result = chat_list.open_chat(b, "Bob", sleeper=sl, humanize=True)
    assert result["opened"] is True
    assert result["chat"] == "Bob"
    assert result["verified"] is True
    assert "".join(b.type_text_calls) == "Bob"
    # Search row clicked and header verified, then sidebar search cleared.
    assert any(c[0] == "click" and c[1].startswith('[data-testid="') for c in b.calls)
    assert b.wait_calls  # header verification polled
    assert ("fill", GLOBAL, "") in b.calls


def test_open_chat_fallback_legacy():
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Bob", "snippet": ""}], global_no_results=True)
    b.normal_rows = []
    b.active_title = "Bob"
    result = chat_list.open_chat(b, "Bob", sleeper=lambda s: None, humanize=False)
    assert result["opened"] is True
    assert result["chat"] == "Bob"
    assert not b.type_text_calls


def test_fallback_to_fill_on_failure(capsys):
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Alice", "snippet": "hi"}])
    calls = {"t": []}

    def tt(ch):
        calls["t"].append(ch)
        raise RuntimeError("boom")

    b.type_text = tt
    b.type_text_calls = calls["t"]
    try:
        search.search_global(b, "zzz", timeout=0.5, interval=0.01, sleeper=lambda s: None, humanize=True)
    except Exception:
        pass
    fills = [c for c in b.calls if c[0] == "fill" and len(c) == 3 and c[2] == "zzz"]
    assert fills
    err = capsys.readouterr().err
    warn_lines = [line for line in err.splitlines() if "WARNING" in line]
    assert warn_lines
    assert all("zzz" not in line for line in warn_lines)


def test_fallback_clean_failure_propagates():
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Alice", "snippet": "hi"}])
    b.type_text = lambda ch: (_ for _ in ()).throw(RuntimeError("boom"))
    b.fill_errors = {(GLOBAL, ""): "clear blocked"}
    try:
        search.search_global(b, "hi", timeout=0.5, interval=0.01, sleeper=lambda s: None, humanize=True)
    except Exception as e:
        assert "clear blocked" in str(e)
    else:
        raise AssertionError("expected cleanup failure to propagate")


def test_fallback_fill_failure_propagates():
    b = HBackend(global_rows=[{"kind": "chat", "chat": "Alice", "snippet": "hi"}])
    b.type_text = lambda ch: (_ for _ in ()).throw(RuntimeError("boom"))
    b.fill_errors = {(GLOBAL, "hi"): "fill blocked"}
    try:
        search.search_global(b, "hi", timeout=0.5, interval=0.01, sleeper=lambda s: None, humanize=True)
    except Exception as e:
        assert "fill blocked" in str(e)
    else:
        raise AssertionError("expected fallback fill failure to propagate")


def test_override_respected():
    assert is_humanize_enabled(None) is True
    assert is_humanize_enabled(True) is True
    assert is_humanize_enabled(False) is False
