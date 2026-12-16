from unittest.mock import patch

from click.testing import CliRunner

from cli_anything.whatsapp import whatsapp_cli


def test_repl_quoting_spaces():
    inputs = iter(['read "Alice Smith"', "exit"])
    captured = []
    with (
        patch("builtins.input", side_effect=inputs),
        patch("cli_anything.whatsapp.whatsapp_cli.cli.main") as m,
    ):
        m.side_effect = lambda args, standalone_mode=False: captured.append(list(args))
        whatsapp_cli.repl()
    assert ["read", "Alice Smith"] in captured


def test_repl_exit_quit_eof():
    for term in (["exit"], ["quit"]):
        inputs = iter(term)
        with (
            patch("builtins.input", side_effect=inputs),
            patch("cli_anything.whatsapp.whatsapp_cli.cli.main") as m,
        ):
            runner = CliRunner()
            r = runner.invoke(whatsapp_cli.cli, [])
            assert r.exit_code == 0
    # EOF terminates without processing further input
    inputs = iter(["read x", "read y"])
    with (
        patch("builtins.input", side_effect=EOFError),
        patch("cli_anything.whatsapp.whatsapp_cli.cli.main") as m,
    ):
        whatsapp_cli.repl()
    assert m.call_count == 0


def test_repl_recovery_after_error():
    inputs = iter(["boguscmd", "exit"])
    with (
        patch("builtins.input", side_effect=inputs),
        patch("cli_anything.whatsapp.whatsapp_cli.cli.main", side_effect=[Exception("boom")]) as m,
    ):
        whatsapp_cli.repl()
    assert m.call_count == 1
    assert m.call_args.args[0] == ["boguscmd"]


def test_repl_unclosed_quote():
    inputs = iter(['read "Alice', "exit"])
    with (
        patch("builtins.input", side_effect=inputs),
        patch("cli_anything.whatsapp.whatsapp_cli.cli.main") as m,
    ):
        whatsapp_cli.repl()
    assert m.call_count == 0


def test_repl_no_nested_on_empty():
    # invoking with only flags inside repl should not nest
    inputs = iter(["--json", "exit"])
    with (
        patch("builtins.input", side_effect=inputs),
        patch("cli_anything.whatsapp.whatsapp_cli.cli.main") as m,
    ):
        whatsapp_cli.repl()
    assert m.call_count == 0


def test_repl_launch_no_humanize_persists(monkeypatch):
    monkeypatch.delenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", raising=False)
    seen = []

    class FakeSvc:
        def status(self):
            return {"ok": True}

    def factory(*a, **kw):
        seen.append(kw.get("humanize", "MISSING"))
        return FakeSvc()

    monkeypatch.setattr(whatsapp_cli, "WhatsAppService", factory)
    inputs = iter(["status", "status", "exit"])
    with patch("builtins.input", side_effect=inputs):
        r = CliRunner().invoke(whatsapp_cli.cli, ["--no-humanize"])
    assert r.exit_code == 0
    assert seen == [False, False]
    assert whatsapp_cli._repl_humanize_override is None


def test_repl_per_line_no_humanize(monkeypatch):
    monkeypatch.delenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", raising=False)
    seen = []

    class FakeSvc:
        def status(self):
            return {"ok": True}

    def factory(*a, **kw):
        seen.append(kw.get("humanize", "MISSING"))
        return FakeSvc()

    monkeypatch.setattr(whatsapp_cli, "WhatsAppService", factory)
    inputs = iter(["--no-humanize status", "status", "exit"])
    with patch("builtins.input", side_effect=inputs):
        r = CliRunner().invoke(whatsapp_cli.cli, [])
    assert r.exit_code == 0
    # per-line override affects that line; without launch flag next line stays None (env-resolved)
    assert seen == [False, None]


def test_repl_launch_without_flag_respects_env(monkeypatch):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", "0")
    from cli_anything.whatsapp.core.humanize import is_humanize_enabled

    seen = []

    class FakeSvc:
        def status(self):
            return {"ok": True}

    def factory(*a, **kw):
        seen.append(kw.get("humanize", "MISSING"))
        return FakeSvc()

    monkeypatch.setattr(whatsapp_cli, "WhatsAppService", factory)
    inputs = iter(["status", "exit"])
    with patch("builtins.input", side_effect=inputs):
        r = CliRunner().invoke(whatsapp_cli.cli, [])
    assert r.exit_code == 0
    assert seen == [None]
    assert is_humanize_enabled(None) is False
