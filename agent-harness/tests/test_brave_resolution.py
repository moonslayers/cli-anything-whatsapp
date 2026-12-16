import os
from unittest.mock import MagicMock, patch

from cli_anything.whatsapp.core.brave import BraveError, BraveManager


def test_brave_binary_env_override():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    with patch.dict(os.environ, {"BRAVE_BIN": "/env/brave"}, clear=False):
        assert m._resolve_brave_binary() == "/env/brave"


def test_brave_binary_path_resolution():
    m = BraveManager(backend=MagicMock(), brave_binary="/nope/brave")
    with (
        patch.dict(os.environ, {}, clear=True),
        patch("shutil.which", return_value="/usr/bin/brave"),
    ):
        assert m._resolve_brave_binary() == "/usr/bin/brave"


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
    with patch("subprocess.run") as run:
        run.return_value.returncode = 0
        # first call pgrep -x brave returns 0
        assert m._default_process_check() is True
        assert run.call_args_list[0].args[0] == ["pgrep", "-x", "brave"]
