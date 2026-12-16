import subprocess
import sys

from click.testing import CliRunner

from cli_anything.whatsapp import __version__, whatsapp_cli


def test_version():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--version"])
    assert r.exit_code == 0
    assert __version__ in r.output


def test_subcommands_listed():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--help"])
    assert r.exit_code == 0
    for c in [
        "status",
        "ensure",
        "chats",
        "read",
        "search",
        "send",
        "reply",
        "windows",
        "clear-search",
    ]:
        assert c in r.output


def test_module_smoke():
    r = subprocess.run([sys.executable, "-m", "cli_anything.whatsapp", "--help"], capture_output=True, text=True)
    assert r.returncode == 0
    assert "Usage" in r.stdout or "usage" in r.stdout.lower()
