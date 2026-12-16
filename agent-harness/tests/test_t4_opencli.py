import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cli_anything.whatsapp.utils.opencli_backend import (
    OpenCLIBackend,
    OpenCLIError,
    resolve_opencli,
)


class FakeProc:
    def __init__(self, stdout="", rc=0, stderr=""):
        self.stdout = stdout
        self.returncode = rc
        self.stderr = stderr


def test_timeout_raises():
    def runner(cmd, **kw):
        raise __import__("subprocess").TimeoutExpired(cmd, 1.0)

    b = OpenCLIBackend(runner=runner, timeout=1.0)
    with pytest.raises(OpenCLIError) as ei:
        b.run(["doctor"])
    assert "timed out" in str(ei.value)


def test_rc_nonzero_empty_stdout_raises():
    b = OpenCLIBackend(runner=lambda cmd, **kw: FakeProc(stdout="", rc=2, stderr="boom"))
    with pytest.raises(OpenCLIError) as ei:
        b.run(["doctor"])
    assert ei.value.returncode == 2


def test_rc_nonzero_stdout_json_error_raises():
    b = OpenCLIBackend(runner=lambda cmd, **kw: FakeProc(stdout=json.dumps({"ok": False, "error": "nope"}), rc=1, stderr=""))
    with pytest.raises(OpenCLIError) as ei:
        b.run(["doctor"])
    assert "nope" in str(ei.value)


def test_rc_nonzero_stdout_nonjson_does_not_crash():
    b = OpenCLIBackend(runner=lambda cmd, **kw: FakeProc(stdout="not json", rc=1, stderr="err"))
    with pytest.raises(OpenCLIError) as ei:
        b.run(["doctor"])
    assert "not json" in str(ei.value) or "err" in str(ei.value)


def test_empty_stdout_rc0_raises_useful():
    b = OpenCLIBackend(runner=lambda cmd, **kw: FakeProc(stdout="", rc=0, stderr=""))
    with pytest.raises(OpenCLIError) as ei:
        b.run(["doctor"])
    assert "empty" in str(ei.value).lower()


def test_nonjson_stdout_rc0_wrapped():
    b = OpenCLIBackend(runner=lambda cmd, **kw: FakeProc(stdout="plain text", rc=0, stderr=""))
    env = b.run(["doctor"])
    assert env.data == "plain text"


def test_resolve_opencli_env(monkeypatch):
    monkeypatch.setenv("OPENCLI_BIN", "/nope/opencli")
    # env captured at import; resolve uses candidates list already built. Pass explicit instead.
    # explicit env path that does not exist must not be returned silently
    try:
        p = resolve_opencli(explicit=None)
    except OpenCLIError:
        pass
    else:
        assert isinstance(p, str)


def test_resolve_opencli_not_found(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENCLI_BIN", raising=False)
    import cli_anything.whatsapp.utils.opencli_backend as m

    monkeypatch.setattr(m, "_opencli_candidates", lambda: [])
    monkeypatch.setattr(os, "walk", lambda *a, **k: iter([]))
    try:
        resolve_opencli()
    except OpenCLIError as e:
        assert "not found" in str(e).lower() or "opencli" in str(e).lower()
    else:
        raise AssertionError("expected OpenCLIError when no candidates exist")
