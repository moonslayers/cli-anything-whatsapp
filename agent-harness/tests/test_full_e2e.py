"""Opt-in live e2e tests. Gated by CLI_ANYTHING_WHATSAPP_E2E=1. Read-only; no sends."""

import json
import subprocess

import pytest

from tests._helpers import _resolve_cli, e2e_enabled

pytestmark = pytest.mark.skipif(not e2e_enabled(), reason="Set CLI_ANYTHING_WHATSAPP_E2E=1 to run live e2e")


def _run(args):
    cmd = _resolve_cli() + args
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120)


def test_preflight_status_json():
    r = _run(["--json", "status"])
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data.get("ok") is True
    assert "whatsapp_tabs" in data.get("data", {})


def test_ensure_reuses_existing_tab():
    # pre-check WhatsApp tab existence via status
    r0 = _run(["--json", "status"])
    assert r0.returncode == 0, r0.stderr
    d0 = json.loads(r0.stdout)["data"]
    if d0.get("whatsapp_tabs", 0) < 1:
        pytest.skip("No existing WhatsApp Web tab; refusing to create one in e2e")
    r = _run(["--json", "ensure"])
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)["data"]
    assert d.get("reused_existing") is True
    assert d.get("created_new_tab") is False
    assert d.get("windows_scanned", 0) >= 1
    assert d.get("tabs_scanned", 0) >= 1  # at least the WhatsApp tab itself


def test_chats_shape():
    r = _run(["--json", "chats", "--limit", "3"])
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)["data"]
    assert isinstance(data, list)
    if data:
        assert isinstance(data[0], dict)


def test_read_first_chat_shape():
    r = _run(["--json", "chats", "--limit", "1"])
    assert r.returncode == 0, r.stderr
    chats = json.loads(r.stdout)["data"]
    if not chats:
        pytest.skip("No chats available")
    name = chats[0].get("name") or chats[0].get("title")
    if not name:
        pytest.skip("Could not determine chat name")
    r2 = _run(["--json", "read", str(name), "--limit", "1"])
    assert r2.returncode == 0, r2.stderr
    msgs = json.loads(r2.stdout)["data"]
    assert isinstance(msgs, list)
