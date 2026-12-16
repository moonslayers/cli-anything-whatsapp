import os
import tempfile
from unittest.mock import MagicMock

from cli_anything.whatsapp.core.brave import BraveManager


def _make_proc(root, pids):
    os.makedirs(root, exist_ok=True)
    for pid, files in pids.items():
        d = os.path.join(root, str(pid))
        os.makedirs(d, exist_ok=True)
        for name, content in files.items():
            path = os.path.join(d, name)
            if isinstance(content, bytes):
                with open(path, "wb") as f:
                    f.write(content)
            else:
                with open(path, "w") as f:
                    f.write(content)


def _with_root(m, root):
    execs = m._running_process_executables(proc_root=root)
    m._running_process_executables = lambda proc_root="/proc": list(execs)
    return m


def test_cmdline_real_bytes_nightly():
    root = tempfile.mkdtemp()
    _make_proc(root, {"1": {"cmdline": b"/usr/bin/brave-browser-nightly\x00--type=renderer\x00", "stat": "1 (brave-browser-n) S ..."}})
    m = _with_root(BraveManager(backend=MagicMock()), root)
    assert m.running_brave_channel() == "nightly"


def test_comm_truncated_prefixes():
    for comm, ch in [("brave-browser-n", "nightly"), ("brave-browser-b", "beta"), ("brave-browser-d", "dev"), ("brave-browser-s", "stable")]:
        root = tempfile.mkdtemp()
        _make_proc(root, {"1": {"cmdline": b"", "comm": comm, "stat": "1 (x) S"}})
        m = _with_root(BraveManager(backend=MagicMock()), root)
        assert m.running_brave_channel() == ch, comm


def test_short_aliases():
    for exe in ["brave", "brave-nightly", "brave-beta", "brave-dev", "brave-bin"]:
        root = tempfile.mkdtemp()
        _make_proc(root, {"1": {"cmdline": exe.encode() + b"\x00", "stat": "1 (x) S"}})
        m = _with_root(BraveManager(backend=MagicMock()), root)
        assert m._running_process_executables() == [exe]


def test_cmdline_empty_comm_fallback_and_zombie():
    root = tempfile.mkdtemp()
    _make_proc(
        root,
        {
            "1": {"cmdline": b"", "comm": "brave-browser-n", "stat": "1 (x) S"},
            "2": {"cmdline": b"", "comm": "brave-browser-n", "stat": "2 (x) Z"},
        },
    )
    m = _with_root(BraveManager(backend=MagicMock()), root)
    assert m.running_brave_channel() == "nightly"


def test_impostor_not_match():
    root = tempfile.mkdtemp()
    _make_proc(root, {"1": {"cmdline": b"/usr/bin/brave-browser-nightly2\x00", "stat": "1 (x) S"}})
    m = _with_root(BraveManager(backend=MagicMock()), root)
    assert m.running_brave_channels() == []


def test_missing_pid_tolerated():
    root = tempfile.mkdtemp()
    _make_proc(root, {"1": {"cmdline": b"/usr/bin/brave\x00"}})
    import shutil

    shutil.rmtree(os.path.join(root, "1"))
    m = _with_root(BraveManager(backend=MagicMock()), root)
    assert m._running_process_executables() == []


def test_old_split_bug_would_fail():
    root = tempfile.mkdtemp()
    _make_proc(root, {"1": {"cmdline": b"/usr/bin/brave-browser-nightly\x00--type=renderer\x00", "stat": "1 (x) S"}})
    m = _with_root(BraveManager(backend=MagicMock()), root)
    assert m._running_process_executables() == ["brave-browser-nightly"]


def test_ensure_no_launch_when_running():
    m = BraveManager(backend=MagicMock())
    m._running_process_executables = lambda proc_root="/proc": ["brave-browser-nightly"]
    launched = {"n": 0}
    m.launcher = lambda: launched.__setitem__("n", launched["n"] + 1)
    m.scan_windows_and_tabs = lambda: ([], [])
    m._wake_bridge = lambda: None
    try:
        m.ensure()
    except Exception:
        pass
    assert launched["n"] == 0


def test_ensure_launches_when_none():
    from unittest.mock import patch

    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    m._running_process_executables = lambda proc_root="/proc": []
    which_map = {"brave-browser-nightly": "/usr/bin/brave-browser-nightly"}
    with patch("shutil.which", side_effect=lambda n: which_map.get(n)):
        launched = {"bin": None}

        def launcher():
            launched["bin"] = m._resolve_brave_binary()

        m.launcher = launcher
        m.scan_windows_and_tabs = lambda: ([], [])
        m._wake_bridge = lambda: None
        try:
            m.ensure()
        except Exception:
            pass
        assert launched["bin"] == "/usr/bin/brave-browser-nightly"
