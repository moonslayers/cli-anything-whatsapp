import random

import pytest

from cli_anything.whatsapp.core.humanize import (
    char_delay,
    enter_text,
    final_enter_pause,
    is_humanize_enabled,
    segment_text,
    type_humanized,
    typing_delays,
)


class FakeRNG:
    def __init__(self, seq):
        self.seq = list(seq)
        self.i = 0

    def uniform(self, a, b):
        v = self.seq[self.i % len(self.seq)]
        self.i += 1
        return min(max(v, a), b)

    def random(self):
        v = self.seq[self.i % len(self.seq)]
        self.i += 1
        return v


def test_enabled_default(monkeypatch):
    monkeypatch.delenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", raising=False)
    assert is_humanize_enabled() is True


@pytest.mark.parametrize("val", ["0", "false", "False", "NO", "off", "  Off  "])
def test_env_disabled(val, monkeypatch):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", val)
    assert is_humanize_enabled() is False


def test_env_enabled_other(monkeypatch):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", "1")
    assert is_humanize_enabled() is True
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", "yes")
    assert is_humanize_enabled() is True


def test_override_precedence(monkeypatch):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", "0")
    assert is_humanize_enabled(override=True) is True
    assert is_humanize_enabled(override=False) is False


def test_empty_text_noop():
    delays = typing_delays("")
    assert delays == []

    # type_humanized no calls
    class Page:
        def __init__(self):
            self.calls = []
            self.sleeper = lambda x: self.calls.append(("sleep", x))

        def click(self, s):
            self.calls.append(("click", s))

        def type_text(self, t):
            self.calls.append(("type", t))

    p = Page()
    type_humanized(p, "", rng=random.Random(1))
    assert p.calls == []


def test_delays_bounds():
    rng = random.Random(42)
    delays = typing_delays("hello world!")
    assert len(delays) == len("hello world!")
    for d in delays:
        assert 0.025 <= d <= 0.7  # generous upper
    fp = final_enter_pause(rng)
    assert 0.100 <= fp <= 0.400


def test_micro_and_context():
    # space: base 0.05 + micro (random .01 < .05 -> 0.20) + context 0.075
    rng = FakeRNG([0.05, 0.01, 0.2, 0.075])
    d_space = char_delay(" ", rng)
    assert d_space == pytest.approx(0.325)
    # punctuation: base 0.05 + no micro (random .5) + context 0.15
    rng2 = FakeRNG([0.05, 0.5, 0.15])
    d_punct = char_delay(".", rng2)
    assert d_punct == pytest.approx(0.2)


def test_type_humanized_focused():
    class Page:
        def __init__(self):
            self.calls = []
            self.sleeper = lambda x: self.calls.append(("sleep", round(x, 3)))

        def type_text(self, t):
            self.calls.append(("type", t))

    p = Page()
    rng = random.Random(1)
    type_humanized(p, "ab", rng=rng)
    # two sleeps + two types, interleaved sleep before type
    types = [c for c in p.calls if c[0] == "type"]
    sleeps = [c for c in p.calls if c[0] == "sleep"]
    assert len(types) == 2
    assert len(sleeps) == 2
    assert p.calls[0][0] == "sleep"
    assert p.calls[1] == ("type", "a")


def test_type_humanized_selector():
    class Page:
        def __init__(self):
            self.calls = []
            self.sleeper = lambda x: self.calls.append(("sleep", x))

        def click(self, s):
            self.calls.append(("click", s))

        def type_text(self, t):
            self.calls.append(("type", t))

    p = Page()
    type_humanized(p, "x", selector="#search", rng=random.Random(1))
    assert p.calls[0] == ("click", "#search")
    assert any(c[0] == "type" for c in p.calls)


def test_error_propagated():
    class Page:
        def __init__(self):
            self.sleeper = lambda x: None

        def type_text(self, t):
            raise ValueError("boom")

    p = Page()
    with pytest.raises(ValueError):
        type_humanized(p, "a", rng=random.Random(1))


def test_disabled_no_calls():
    class Page:
        def __init__(self):
            self.calls = []
            self.sleeper = lambda x: self.calls.append("sleep")

        def type_text(self, t):
            self.calls.append("type")

    p = Page()
    enter_text(p, "a", humanize=False, rng=random.Random(1))
    assert p.calls == ["type"]
    assert is_humanize_enabled(override=False) is False


def test_segment_text_graphemes():
    assert segment_text("a\tb") == ["a", "\t", "b"]
    # combining mark stays with base letter
    assert segment_text("e\u0301") == ["e\u0301"]
    # skin tone modifier stays with emoji
    assert segment_text("\U0001f44d\U0001f3fd") == ["\U0001f44d\U0001f3fd"]
    # ZWJ family is one cluster
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
    assert segment_text(family) == [family]
    # regional indicator pair (flag) is one cluster
    flag = "\U0001f1fa\U0001f1f8"
    assert segment_text(flag) == [flag]


def test_segment_text_newlines():
    assert segment_text("a\nb") == ["a", "\n", "b"]
    assert segment_text("a\r\nb") == ["a", "\n", "b"]
    assert segment_text("a\rb") == ["a", "\n", "b"]


class KeyPage:
    def __init__(self):
        self.calls = []
        self.sleeper = lambda x: self.calls.append(("sleep", round(x, 4)))

    def click(self, s):
        self.calls.append(("click", s))

    def type_text(self, t):
        self.calls.append(("type", t))

    def keys(self, k):
        self.calls.append(("keys", k))


def test_type_humanized_newline_uses_shift_enter():
    p = KeyPage()
    type_humanized(p, "a\nb", rng=random.Random(1))
    assert p.calls[1] == ("type", "a")
    assert ("keys", "Shift+Enter") in p.calls
    assert ("type", "\n") not in p.calls
    assert [c for c in p.calls if c[0] == "keys"] == [("keys", "Shift+Enter")]
    assert [c[1] for c in p.calls if c[0] == "type"] == ["a", "b"]


def test_type_humanized_multiline_preserves_newline_count():
    p = KeyPage()
    type_humanized(p, "a\nb\r\nc", rng=random.Random(2))
    assert [c for c in p.calls if c[0] == "keys"] == [("keys", "Shift+Enter"), ("keys", "Shift+Enter")]


def test_type_humanized_emoji_single_call():
    p = KeyPage()
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
    flag = "\U0001f1fa\U0001f1f8"
    type_humanized(p, family + flag, rng=random.Random(3))
    types = [c[1] for c in p.calls if c[0] == "type"]
    assert types == [family, flag]


def test_type_humanized_tab_is_unit():
    p = KeyPage()
    type_humanized(p, "\t", rng=random.Random(4))
    assert [c[1] for c in p.calls if c[0] == "type"] == ["\t"]


def test_enter_text_cleans_and_inserts_once_on_partial_failure(capsys):
    class Page:
        def __init__(self):
            self.calls = []
            self.sleeper = lambda x: None
            self.n = 0

        def click(self, s):
            self.calls.append(("click", s))

        def type_text(self, t):
            self.n += 1
            self.calls.append(("type", t))
            if self.n == 2:
                raise RuntimeError("boom")

        def fill(self, s, v):
            self.calls.append(("fill", s, v))

    p = Page()
    enter_text(p, "abc", selector="#s", humanize=True)
    fills = [c for c in p.calls if c[0] == "fill"]
    # cleaned once then full text inserted exactly once
    assert fills == [("fill", "#s", ""), ("fill", "#s", "abc")]
    err = capsys.readouterr().err
    assert "WARNING" in err
    assert "abc" not in err


def test_enter_text_aborts_when_clean_fails():
    class Page:
        def __init__(self):
            self.sleeper = lambda x: None

        def click(self, s):
            pass

        def type_text(self, t):
            raise RuntimeError("boom")

        def fill(self, s, v):
            raise RuntimeError("clean blocked")

    with pytest.raises(RuntimeError, match="clean blocked"):
        enter_text(Page(), "abc", selector="#s", humanize=True)
