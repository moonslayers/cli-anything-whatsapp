from click.testing import CliRunner

from cli_anything.whatsapp.whatsapp_cli import cli


def test_no_humanize_flag_visible_in_help():
    r = CliRunner().invoke(cli, ["--help"])
    assert r.exit_code == 0
    assert "--no-humanize" in r.output


def test_no_humanize_accepted_before_subcommand():
    r = CliRunner().invoke(cli, ["--no-humanize", "status"], standalone_mode=False)
    # status may fail backend; but parse accepted (not usage error 2 for unknown option)
    assert "no such option" not in (r.output or "").lower()


def test_service_override_with_flag(monkeypatch):
    monkeypatch.delenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", raising=False)
    runner = CliRunner()
    # invoke a command that constructs service; capture via monkeypatch of WhatsAppService
    import cli_anything.whatsapp.whatsapp_cli as mod

    created = {}

    class FakeSvc:
        def status(self):
            return {"ok": True}

    def factory(*a, **kw):
        created["kw"] = kw
        return FakeSvc()

    monkeypatch.setattr(mod, "WhatsAppService", factory)
    runner.invoke(cli, ["--no-humanize", "status"], standalone_mode=False)
    assert created.get("kw", {}).get("humanize") is False


def test_service_override_without_flag(monkeypatch):
    monkeypatch.delenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", raising=False)
    import cli_anything.whatsapp.whatsapp_cli as mod

    created = {}

    class FakeSvc:
        def status(self):
            return {"ok": True}

    def factory(*a, **kw):
        created["kw"] = kw
        return FakeSvc()

    monkeypatch.setattr(mod, "WhatsAppService", factory)
    CliRunner().invoke(cli, ["status"], standalone_mode=False)
    assert created.get("kw", {}).get("humanize") is None


def test_json_compatibility_valid(monkeypatch):
    import cli_anything.whatsapp.whatsapp_cli as mod

    class FakeSvc:
        def status(self):
            return {"ok": True}

    monkeypatch.setattr(mod, "WhatsAppService", lambda *a, **kw: FakeSvc())
    r = CliRunner().invoke(cli, ["--json", "--no-humanize", "status"], standalone_mode=False)
    assert r.exit_code == 0


def test_json_parse_error_envelope(monkeypatch):
    r = CliRunner().invoke(cli, ["--json", "--no-humanize", "frobnicate"], standalone_mode=False)
    assert r.exit_code == 2
    assert '"ok": false' in r.output.lower() or '"ok":false' in r.output.lower()


def test_flag_after_subcommand_fails():
    r = CliRunner().invoke(cli, ["status", "--no-humanize"], standalone_mode=False)
    assert r.exit_code != 0
    msg = (str(r.exception) if r.exception is not None else "") + (r.output or "")
    assert "no such option" in msg.lower() or "unknown" in msg.lower()


def test_env_precedence(monkeypatch):
    # env 0 + no flag -> override None, resolution disabled via env
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_HUMANIZE", "0")
    from cli_anything.whatsapp.core.humanize import is_humanize_enabled

    assert is_humanize_enabled(None) is False
    # flag -> False always
    assert is_humanize_enabled(False) is False
