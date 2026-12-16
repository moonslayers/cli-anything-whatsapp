import os
from unittest.mock import MagicMock, patch

from cli_anything.whatsapp.core.brave import BraveError, BraveManager


def test_brave_binary_env_override():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    with patch.dict(os.environ, {"BRAVE_BIN": "/env/brave"}, clear=False):
        assert m._resolve_brave_binary() == "/env/brave"


def test_brave_binary_path_resolution():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    which_map = {"brave": "/usr/bin/brave"}
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("shutil.which", side_effect=lambda n: which_map.get(n)),
    ):
        assert m._resolve_brave_binary() == "/usr/bin/brave"


def test_nightly_only_resolution():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    which_map = {"brave-browser-nightly": "/usr/bin/brave-browser-nightly"}
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("shutil.which", side_effect=lambda n: which_map.get(n)),
    ):
        assert m._resolve_brave_binary() == "/usr/bin/brave-browser-nightly"


def test_beta_dev_resolution():
    for cand in ["brave-browser-beta", "brave-browser-dev"]:
        m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
        which_map = {cand: "/usr/bin/" + cand}
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("shutil.which", side_effect=lambda n: which_map.get(n)),
        ):
            assert m._resolve_brave_binary() == "/usr/bin/" + cand


def test_priority_order():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    which_map = {
        "brave-browser-nightly": "/n/nightly",
        "brave-browser-dev": "/d/dev",
        "brave-browser-beta": "/b/beta",
        "brave": "/s/stable",
    }
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("shutil.which", side_effect=lambda n: which_map.get(n)),
    ):
        assert m._resolve_brave_binary() == "/s/stable"


def test_brave_binary_env_var_only():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    with patch.dict(os.environ, {"BRAVE_BINARY": "/env/brave"}, clear=True):
        assert m._resolve_brave_binary() == "/env/brave"


def test_configured_path_precedence(tmp_path):
    p = tmp_path / "brave"
    p.write_text("x")
    m = BraveManager(backend=MagicMock(), brave_binary=str(p))
    with patch.dict(os.environ, {}, clear=True):
        assert m._resolve_brave_binary() == str(p)


def test_fallback_to_configured():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("shutil.which", return_value=None),
    ):
        assert m._resolve_brave_binary() == "/nope/brave"


def test_brave_binary_file_not_found():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave", launcher=None)
    # force launcher default
    m.launcher = m._default_launcher
    m.brave_binary = "/nope/brave"
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("shutil.which", return_value=None),
        patch("subprocess.Popen", side_effect=FileNotFoundError),
    ):
        try:
            m._default_launcher()
            raised = False
        except BraveError:
            raised = True
        assert raised


def test_process_check_scoped():
    m = BraveManager(backend=MagicMock())
    m._running_process_executables = lambda: ["brave"]
    assert m._default_process_check() is True
