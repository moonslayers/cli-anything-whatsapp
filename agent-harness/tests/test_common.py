import pytest

from cli_anything.whatsapp.core.common import poll_until


def test_poll_until_immediate_success():
    calls = {"n": 0}

    def factory():
        calls["n"] += 1
        return 42

    out = poll_until(factory, lambda v: v == 42)
    assert out == 42
    assert calls["n"] == 1


def test_poll_until_success_after_retries():
    state = {"n": 0}

    def factory():
        state["n"] += 1
        return state["n"]

    sleeper_calls = []

    def sleeper(x):
        sleeper_calls.append(x)

    out = poll_until(factory, lambda v: v >= 3, timeout=10.0, interval=0.25, sleeper=sleeper)
    assert out == 3
    assert len(sleeper_calls) == 2


def test_poll_until_timeout_with_error_factory():
    sleeper_calls = []

    def sleeper(x):
        sleeper_calls.append(x)

    def ef(last, timeout):
        raise ValueError(f"timeout {timeout} last={last}")

    with pytest.raises(ValueError, match="timeout"):
        poll_until(lambda: 1, lambda v: False, timeout=0.0, interval=0.1, sleeper=sleeper, error_factory=ef)
    # with timeout 0, deadline immediate; no sleep expected
    assert sleeper_calls == []


def test_poll_until_sleeper_invoked():
    state = {"n": 0}

    def factory():
        state["n"] += 1
        return state["n"]

    sleeper_calls = []

    def sleeper(x):
        sleeper_calls.append(x)

    out = poll_until(factory, lambda v: v >= 2, timeout=10.0, interval=0.5, sleeper=sleeper)
    assert out == 2
    assert sleeper_calls == [0.5]
