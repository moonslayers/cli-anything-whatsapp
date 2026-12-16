import logging

from cli_anything.whatsapp.utils import diag


def _reset_logger():
    lg = logging.getLogger(diag.LOGGER_NAME)
    for h in list(lg.handlers):
        lg.removeHandler(h)
    return lg


def test_debug_off_no_stderr(monkeypatch, capsys):
    monkeypatch.delenv("CLI_ANYTHING_WHATSAPP_DEBUG", raising=False)
    _reset_logger()
    lg = diag.get_logger()
    assert not diag.is_debug()
    lg.debug("secret content should not appear")
    captured = capsys.readouterr()
    assert captured.err == ""


def test_debug_on_emits_stderr(monkeypatch, capsys):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_DEBUG", "1")
    _reset_logger()
    lg = diag.get_logger()
    assert diag.is_debug()
    lg.debug("diag probe %s", "ok")
    captured = capsys.readouterr()
    assert "diag probe" in captured.err


def test_swallowed_exception_logs_in_debug(monkeypatch, capsys):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_DEBUG", "1")
    _reset_logger()
    from cli_anything.whatsapp.core import actions

    # force fill to raise, type_text to succeed
    class B:
        def fill(self, *a, **k):
            raise RuntimeError("boom")

        def type_text(self, *a, **k):
            return None

        def evaluate(self, *a, **k):
            return None

    # call send path up to fill; open_chat not needed if we monkeypatch
    import cli_anything.whatsapp.core.chat_list as cl

    monkeypatch.setattr(cl, "open_chat", lambda *a, **k: None)
    try:
        actions.send_message(B(), "chat", "hi", confirm=True, humanize=False)
    except Exception:
        pass
    captured = capsys.readouterr()
    assert "swallowed exception" in captured.err
    assert "RuntimeError" in captured.err


def test_privacy_no_full_url(monkeypatch, capsys):
    monkeypatch.setenv("CLI_ANYTHING_WHATSAPP_DEBUG", "1")
    _reset_logger()
    diag.get_logger().debug("swallowed exception: %s", "ValueError")
    captured = capsys.readouterr()
    assert "https://" not in captured.err
