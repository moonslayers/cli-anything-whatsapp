import json
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from cli_anything.whatsapp import whatsapp_cli
from cli_anything.whatsapp.core.brave import BraveError
from cli_anything.whatsapp.utils.opencli_backend import OpenCLIError


def mock_svc():
    s = MagicMock()
    s.status.return_value = {
        "brave_running": False,
        "bridge_ok": True,
        "whatsapp_tabs": 1,
        "ui_state": "ready",
    }
    s.ensure.return_value = {
        "brave_was_running": False,
        "brave_launched": True,
        "windows_scanned": 2,
        "tabs_scanned": 5,
        "whatsapp_tabs_found": 1,
        "reused_existing": True,
        "created_new_tab": False,
        "target_window_id": 1,
        "target_tab_id": 2,
        "target_title": "WhatsApp",
        "target_url": "https://web.whatsapp.com",
        "ui_state": "ready",
    }
    s.windows.return_value = [
        {"index": 0, "window_id": 1, "focused": True, "tab_count": 2, "whatsapp_tabs": 1},
    ]
    s.chats.return_value = [{"name": "Alice", "last_message": "hi", "unread": 1}]
    s.read.return_value = [{"direction": "in", "sender": "Alice", "timestamp": "10:00", "text": "hi"}]
    s.search.return_value = [{"chat": "Alice", "snippet": "hi", "type": "chat"}]
    s.clear_search.return_value = {"cleared": True, "global_query": "", "drawer_open": False}
    s.preview.return_value = {
        "sent": False,
        "confirmation_required": True,
        "chat": "Alice",
        "message": "hello",
    }
    s.send.return_value = {"sent": True, "chat": "Alice", "length": 5}
    return s


def test_status_json():
    runner = CliRunner()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=mock_svc()):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "status"])
    assert r.exit_code == 0
    data = json.loads(r.output)
    assert data["ok"] is True


def test_ensure_summary():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["ensure"])
    assert r.exit_code == 0
    assert "reused_existing" in r.output or "True" in r.output


def test_windows_command_json():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "windows"])
    assert r.exit_code == 0
    data = json.loads(r.output)["data"]
    assert data[0]["window_id"] == 1 and data[0]["whatsapp_tabs"] == 1


def test_ensure_window_option_passes_through():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["ensure", "--window", "2"])
    assert r.exit_code == 0
    svc.ensure.assert_called_with(window="2", new_window=False)


def test_ensure_new_window_option_passes_through():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["ensure", "--new-window"])
    assert r.exit_code == 0
    svc.ensure.assert_called_with(window=None, new_window=True)


def test_ensure_mutually_exclusive_flags_usage_error():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["ensure", "--window", "1", "--new-window"])
    assert r.exit_code == 2
    assert "mutually exclusive" in r.output


def test_ensure_mutually_exclusive_json_envelope():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "ensure", "--window", "1", "--new-window"])
    assert r.exit_code == 2
    data = json.loads(r.output)
    assert data["ok"] is False
    assert "mutually exclusive" in data["error"]


def test_brave_error_exit_code_human():
    runner = CliRunner()
    svc = mock_svc()
    svc.status.side_effect = BraveError("brave boom")
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["status"])
    assert r.exit_code == 1


def test_brave_error_exit_code_json():
    runner = CliRunner()
    svc = mock_svc()
    svc.status.side_effect = BraveError("brave boom")
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "status"])
    assert r.exit_code == 1
    data = json.loads(r.output)
    assert data["ok"] is False


def test_opencli_error_exit_code():
    runner = CliRunner()
    svc = mock_svc()
    svc.status.side_effect = OpenCLIError("opencli boom")
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "status"])
    assert r.exit_code == 1
    assert json.loads(r.output)["ok"] is False


def test_windows_subcommand_listed():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--help"])
    assert r.exit_code == 0 and "windows" in r.output


def test_chats_unread_limit():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["chats", "--unread", "--limit", "5"])
    assert r.exit_code == 0
    svc.chats.assert_called_with(unread=True, limit=5)


def test_read_limit():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["read", "Alice", "--limit", "3"])
    assert r.exit_code == 0
    svc.read.assert_called_with("Alice", limit=3)


def test_search_scoped():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["search", "hi", "--chat", "Alice", "--limit", "2"])
    assert r.exit_code == 0
    svc.search.assert_called_with("hi", chat="Alice", limit=2, keep=False)


def test_search_json_envelope():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "search", "hi", "--limit", "3"])
    assert r.exit_code == 0
    data = json.loads(r.output)
    assert data["ok"] is True
    assert data["data"][0] == {"chat": "Alice", "snippet": "hi", "type": "chat"}
    svc.search.assert_called_with("hi", chat=None, limit=3, keep=False)


def test_clear_search_cli():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "clear-search"])
    assert r.exit_code == 0
    data = json.loads(r.output)
    assert data["ok"] is True
    assert data["data"]["cleared"] is True
    svc.clear_search.assert_called_once()


def test_search_keep_flag():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "search", "hi", "--keep"])
    assert r.exit_code == 0
    svc.search.assert_called_with("hi", chat=None, limit=None, keep=True)


def test_send_preview_no_confirm():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["send", "Alice", "hello"])
    assert r.exit_code != 0
    svc.send.assert_not_called()


def test_send_json_no_confirm_single_envelope():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "send", "Alice", "hello"])
    assert r.exit_code == 3
    data = json.loads(r.output)
    assert data["ok"] is False
    assert "confirmation" in (data.get("error") or "").lower() or data.get("error")
    assert data.get("data", {}).get("confirmation_required") is True


def test_reply_json_no_confirm_single_envelope():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "reply", "Alice", "hello"])
    assert r.exit_code == 3
    data = json.loads(r.output)
    assert data["ok"] is False


def test_send_confirm():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["send", "Alice", "hello", "--confirm"])
    assert r.exit_code == 0
    svc.send.assert_called()


def test_reply_alias():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["reply", "Alice", "hello", "--confirm"])
    assert r.exit_code == 0


def test_help_no_backend():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--help"])
    assert r.exit_code == 0


def test_table_aligns_values_under_headers(capsys):
    from cli_anything.whatsapp.utils.output import print_table

    headers = ["direction", "sender", "timestamp", "text"]
    rows = [["in", "Alice", "11:19", "hello"], ["out", "Me", "11:20", "multi\nline"]]
    print_table(headers, rows)
    lines = capsys.readouterr().out.splitlines()
    header, first, second = lines[0], lines[2], lines[3]
    assert first.index("Alice") == header.index("sender")
    assert first.index("11:19") == header.index("timestamp")
    assert first.index("hello") == header.index("text")
    assert "multi\\nline" in second


def test_json_read_keeps_message_schema():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "read", "Alice", "--limit", "3"])
    assert r.exit_code == 0
    data = json.loads(r.output)
    msg = data["data"][0]
    assert set(msg) == {"direction", "sender", "timestamp", "text"}


def test_repl_skin_no_side_effects(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from cli_anything.whatsapp.utils.repl_skin import ReplSkin

    skin = ReplSkin("whatsapp", version="1.0.0")
    assert not (tmp_path / ".cli-anything-whatsapp").exists()
    assert skin.history_file is None


def test_repl_skin_banner_goodbye(capsys, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    from cli_anything.whatsapp.utils.repl_skin import ReplSkin

    skin = ReplSkin("whatsapp", version="1.0.0")
    skin.print_banner()
    skin.print_goodbye()
    out = capsys.readouterr().out
    assert "cli-anything" in out
    assert "Goodbye" in out


def test_json_read_missing_arg_envelope():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--json", "read"])
    assert r.exit_code == 2
    data = json.loads(r.output)
    assert data["ok"] is False


def test_json_chats_bad_limit_envelope():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--json", "chats", "--limit", "abc"])
    assert r.exit_code == 2
    data = json.loads(r.output)
    assert data["ok"] is False


def test_json_unknown_command_envelope():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--json", "comando-desconocido"])
    assert r.exit_code == 2
    data = json.loads(r.output)
    assert data["ok"] is False


def test_json_unknown_option_envelope():
    runner = CliRunner()
    svc = mock_svc()
    with patch("cli_anything.whatsapp.whatsapp_cli.get_service", return_value=svc):
        r = runner.invoke(whatsapp_cli.cli, ["--json", "status", "--bogus"])
    assert r.exit_code == 2
    data = json.loads(r.output)
    assert data["ok"] is False


def test_human_usage_error_exit_2():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["read"])
    assert r.exit_code == 2


def test_json_help_version_ok():
    runner = CliRunner()
    r = runner.invoke(whatsapp_cli.cli, ["--json", "--help"])
    assert r.exit_code == 0
    r2 = runner.invoke(whatsapp_cli.cli, ["--json", "--version"])
    assert r2.exit_code == 0
