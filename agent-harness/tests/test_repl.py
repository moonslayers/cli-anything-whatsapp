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
