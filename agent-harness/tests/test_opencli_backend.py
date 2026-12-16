"""Tests for OpenCLI transport, BraveManager, and WhatsAppService integration.

Uses a fake subprocess runner that mimics OpenCLI's real contract:
``opencli browser chrome call <method> '<json-array>'`` and
``opencli browser --session <name> <page-command>``.
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cli_anything.whatsapp.core.brave import BraveError, BraveManager
from cli_anything.whatsapp.core.service import WhatsAppService
from cli_anything.whatsapp.utils.errors import ActionRefusedError, PreconditionError
from cli_anything.whatsapp.utils.opencli_backend import (
    OpenCLIBackend,
    OpenCLIError,
    resolve_opencli,
)


class FakeProc:
    def __init__(self, stdout="", rc=0, stderr=""):
        self.stdout = stdout
        self.returncode = rc
        self.stderr = stderr


class FakeBrowser:
    """Stateful fake OpenCLI daemon: Brave windows/tabs + bound session + page."""

    def __init__(
        self,
        windows=None,
        tabs=None,
        bound=None,
        session="whatsapp-cli",
        wm_reflects_focus=True,
        focus_update_ignored=False,
        tabs_update_ignored=False,
    ):
        # windows: list of {"id": .., "focused": bool}
        self.session = session
        self.windows = (
            windows
            if windows is not None
            else [
                {"id": 1, "focused": True},
                {"id": 2, "focused": False},
            ]
        )
        # Chrome's notion of the last-focused window (used by bind and
        # tabs.query {lastFocusedWindow:true}); can diverge from the WM
        # focused flag reported by windows.getAll (e.g. KDE Wayland).
        self.last_focused_window_id = next(
            (w["id"] for w in self.windows if w.get("focused")),
            self.windows[0]["id"] if self.windows else None,
        )
        self.wm_reflects_focus = wm_reflects_focus
        self.focus_update_ignored = focus_update_ignored
        self.tabs_update_ignored = tabs_update_ignored
        self.tabs = (
            tabs
            if tabs is not None
            else [
                {
                    "id": 10,
                    "windowId": 1,
                    "url": "https://www.netflix.com/",
                    "active": True,
                    "title": "Netflix",
                },
                {
                    "id": 20,
                    "windowId": 2,
                    "url": "https://web.whatsapp.com/",
                    "active": True,
                    "title": "WhatsApp",
                },
            ]
        )
        self.bound = bound  # None or {"windowId":..,"url":..,"title":..}
        self.calls = []  # raw argv lists
        self.mutations = []  # semantic mutation labels
        self.page_ops = []  # (kind, args)
        self.doctor_failures = 0
        self.fail_scan = False
        self.bind_noop = False
        self.tabs_create_error = False
        self.window_create_error = False
        self.pending_tab_rounds = 0
        self._pending_tabs = {}
        self.page_state_sequence = []
        self.next_tab_id = 100
        self.next_window_id = max([w["id"] for w in self.windows] or [0]) + 1
        self.page = {
            "state": "ready",
            "chats": [
                {
                    "index": 0,
                    "name": "Alice",
                    "last_message": "hi",
                    "unread": 2,
                    "_row": "list-item-0",
                    "_is_row": True,
                    "_archived": False,
                    "_has_title": True,
                },
                {
                    "index": 1,
                    "name": "Bob",
                    "last_message": "yo",
                    "unread": 0,
                    "_row": "list-item-1",
                    "_is_row": True,
                    "_archived": False,
                    "_has_title": True,
                },
            ],
            "current": "",
            "messages": [
                {
                    "pre": "[10:00, 12/15/2026] Alice: ",
                    "metaText": "10:00",
                    "align": "flex-start",
                    "tail": "in",
                    "idPrefix": "3A11",
                    "rightAligned": False,
                    "texts": ["hello"],
                    "emojis": [],
                    "hasMedia": False,
                },
                {
                    "pre": "[10:01, 12/15/2026] Me: ",
                    "metaText": "10:01",
                    "align": "flex-end",
                    "tail": "out",
                    "idPrefix": "3EB0",
                    "rightAligned": True,
                    "texts": ["hi"],
                    "emojis": [],
                    "hasMedia": False,
                },
            ],
            "clicked": None,
        }

    def _ok(self, data=None):
        return FakeProc(json.dumps({"ok": True, "data": data}), 0)

    def _err(self, msg, rc=1):
        return FakeProc(json.dumps({"ok": False, "error": msg}), rc, msg)

    def _active_tab(self, wid):
        tabs = [t for t in self.tabs if t["windowId"] == wid]
        active = [t for t in tabs if t.get("active")]
        return active[0] if active else (tabs[0] if tabs else None)

    def _new_tab(self, url, wid):
        for t in self.tabs:
            if t["windowId"] == wid:
                t["active"] = False
        tab = {
            "id": self.next_tab_id,
            "windowId": wid,
            "url": url,
            "title": "WhatsApp",
            "active": True,
            "status": "complete",
        }
        self.next_tab_id += 1
        if self.pending_tab_rounds > 0:
            tab["url"] = ""
            tab["pendingUrl"] = url
            tab["status"] = "loading"
            self._pending_tabs[tab["id"]] = self.pending_tab_rounds
        self.tabs.append(tab)
        return tab

    def _settle_pending(self):
        for t in self.tabs:
            remaining = self._pending_tabs.get(t["id"])
            if remaining is None:
                continue
            remaining -= 1
            if remaining <= 0:
                t["url"] = t.pop("pendingUrl", t.get("url"))
                t["status"] = "complete"
                del self._pending_tabs[t["id"]]
            else:
                self._pending_tabs[t["id"]] = remaining

    def _bound_session_dict(self):
        if not self.bound:
            return None
        return {
            "session": self.session,
            "surface": "browser",
            "kind": "bound",
            "windowId": self.bound.get("windowId"),
            "tabs": [{"url": self.bound.get("url"), "title": self.bound.get("title"), "active": True}],
        }

    def runner(self, cmd, capture_output=True, text=True, timeout=None):
        # strip opencli binary
        args = list(cmd)[1:]
        self.calls.append(args)
        if args == ["doctor"]:
            if self.doctor_failures > 0:
                self.doctor_failures -= 1
                return self._err("extension not connected")
            return self._ok({"daemonRunning": True, "extensionConnected": True})

        if args and args[0] == "browser":
            rest = args[1:]
            session = None
            if "--session" in rest:
                i = rest.index("--session")
                session = rest[i + 1]
                del rest[i : i + 2]
            if not rest:
                return self._err("missing browser subcommand")

            if rest[0] == "chrome":
                return self._chrome(rest[1:])
            if rest[0] == "bind":
                if self.bind_noop:
                    return self._ok({"bound": True})
                self.mutations.append("bind")
                wid = self.last_focused_window_id
                if wid is None:
                    return self._err("no window")
                tab = self._active_tab(wid)
                if not tab:
                    return self._err("no active tab")
                self.bound = {
                    "windowId": wid,
                    "url": tab.get("url"),
                    "title": tab.get("title"),
                }
                return self._ok({"bound": True})
            if rest[0] == "unbind":
                self.mutations.append("unbind")
                self.bound = None
                return self._ok({"unbound": True})
            if rest[0] == "session" and len(rest) > 1 and rest[1] == "list":
                s = self._bound_session_dict()
                return self._ok(
                    {
                        "daemonRunning": True,
                        "extensionConnected": True,
                        "sessions": [s] if s else [],
                    }
                )
            return self._page(rest, session)

        return self._err("unknown command")

    def _chrome(self, rest):
        # browser chrome call <method> <json-array>
        if len(rest) < 2 or rest[0] != "call":
            return self._err("chrome expects call")
        method = rest[1]
        raw = rest[2] if len(rest) > 2 else "[]"
        try:
            payload = json.loads(raw)
        except Exception:
            return self._err("args must be JSON")
        if not isinstance(payload, list):
            return self._err("args must be JSON array")
        if method == "windows.getAll":
            if not payload or not isinstance(payload[0], dict):
                return self._err("No matching signature: windows.getAll(options: object)")
            return self._ok([dict(w) for w in self.windows])
        if method == "tabs.query":
            if not payload or not isinstance(payload[0], dict):
                return self._err("No matching signature: tabs.query(queryInfo: object)")
            q = payload[0]
            if self.fail_scan:
                return self._err("chrome call failed")
            self._settle_pending()
            tabs = [dict(t) for t in self.tabs]
            if q.get("lastFocusedWindow"):
                tabs = [t for t in tabs if t["windowId"] == self.last_focused_window_id]
            if "windowId" in q:
                tabs = [t for t in tabs if t["windowId"] == q["windowId"]]
            if q.get("active"):
                tabs = [t for t in tabs if t.get("active")]
            return self._ok(tabs)
        if method == "windows.update":
            if len(payload) < 2 or not isinstance(payload[0], int) or not isinstance(payload[1], dict):
                return self._err("No matching signature: windows.update(windowId:number, updateInfo:object)")
            wid, info = payload[0], payload[1]
            self.mutations.append(f"windows.update:{wid}")
            if "focused" in info and info["focused"]:
                if not self.focus_update_ignored:
                    self.last_focused_window_id = wid
                if self.wm_reflects_focus:
                    for w in self.windows:
                        w["focused"] = w["id"] == wid
            w = next((w for w in self.windows if w["id"] == wid), None)
            return self._ok(w or {})
        if method == "tabs.update":
            if len(payload) < 2 or not isinstance(payload[0], int) or not isinstance(payload[1], dict):
                return self._err("No matching signature: tabs.update(tabId:number, updateProperties:object)")
            tid, info = payload[0], payload[1]
            self.mutations.append(f"tabs.update:{tid}")
            tab = next((t for t in self.tabs if t["id"] == tid), None)
            if tab and info.get("active") and not self.tabs_update_ignored:
                for t in self.tabs:
                    if t["windowId"] == tab["windowId"]:
                        t["active"] = t["id"] == tid
            return self._ok(tab or {})
        if method == "tabs.create":
            if self.tabs_create_error:
                return self._err("tabs.create failed")
            if not payload or not isinstance(payload[0], dict):
                return self._err("No matching signature: tabs.create(createProperties: object)")
            props = payload[0]
            self.mutations.append("tabs.create")
            wid = props.get("windowId", self.last_focused_window_id)
            tab = self._new_tab(props.get("url", ""), wid)
            return self._ok(dict(tab))
        if method == "windows.create":
            if self.window_create_error:
                return self._err("windows.create failed")
            if not payload or not isinstance(payload[0], dict):
                return self._err("No matching signature: windows.create(createData: object)")
            props = payload[0]
            self.mutations.append("windows.create")
            wid = self.next_window_id
            self.next_window_id += 1
            for w in self.windows:
                w["focused"] = False
            self.windows.append({"id": wid, "focused": True, "type": "normal"})
            self.last_focused_window_id = wid
            tab = self._new_tab(props.get("url", ""), wid)
            return self._ok({"id": wid, "focused": True, "tabs": [dict(tab)]})
        return self._err(f"unknown chrome method {method}")

    def _page(self, rest, session):
        if session != self.session:
            return self._err(f"unknown session {session}")
        cmd = rest[0]
        if not self.bound:
            return self._err(f"session {self.session} has no bound tab")
        if "web.whatsapp.com" not in (self.bound.get("url") or ""):
            return self._err("bound tab is not WhatsApp")
        self.page_ops.append((cmd, rest[1:]))
        if cmd == "eval":
            js = rest[1] if len(rest) > 1 else ""
            if "qrcode" in js and "chat-list" in js:
                if self.page_state_sequence:
                    return self._ok(self.page_state_sequence.pop(0))
                return self._ok(self.page["state"])
            if "cell-frame-container" in js and "last-message" in js:
                return self._ok(self.page["chats"])
            if "conversation-info-header-chat-title" in js:
                return self._ok(self.page["current"])
            if "msg-container" in js:
                return self._ok(self.page["messages"])
            return self._ok(None)
        if cmd == "wait":
            if len(rest) < 2 or rest[1] not in ("selector", "text", "time", "xhr", "download"):
                return self._err("Unknown wait type")
            return self._ok({"waited": True})
        if cmd == "click":
            sel = rest[1] if len(rest) > 1 else ""
            for c in self.page["chats"]:
                if c.get("_row") and c["_row"] in sel:
                    self.page["current"] = c["name"]
            return self._ok({"ok": True})
        if cmd in ("fill", "type", "keys"):
            return self._ok({"ok": True})
        return self._err(f"unknown page command {cmd}")


def make_backend(fake):
    b = OpenCLIBackend(runner=fake.runner)
    b._resolved = "/usr/bin/opencli"
    return b


def make_service(fake, running=True):
    backend = make_backend(fake)
    brave = BraveManager(backend, process_check=lambda: running, sleeper=lambda x: None)
    brave._bound_url = "https://web.whatsapp.com/"
    return WhatsAppService(backend=backend, brave=brave), brave


# ---- transport-level tests ------------------------------------------------


def test_opencli_missing():
    import shutil

    orig_which = shutil.which
    orig_walk = os.walk
    shutil.which = lambda x: None
    os.walk = lambda p: iter([])
    try:
        try:
            resolve_opencli("/nonexistent/opencli")
            assert False
        except OpenCLIError as e:
            assert "not found" in str(e)
    finally:
        shutil.which = orig_which
        os.walk = orig_walk


def test_backend_parses_envelope():
    fake = FakeBrowser()
    b = make_backend(fake)
    env = b.run(["doctor"])
    assert env.ok and env.data["daemonRunning"] is True


def test_backend_error_envelope():
    fake = FakeBrowser()
    fake.doctor_failures = 1
    b = make_backend(fake)
    with pytest.raises(OpenCLIError) as ei:
        b.run(["doctor"])
    assert "extension not connected" in str(ei.value)


def test_chrome_call_json_array_contract():
    fake = FakeBrowser()
    b = make_backend(fake)
    bm = BraveManager(b, process_check=lambda: True, sleeper=lambda x: None)
    windows, tabs = bm.scan_windows_and_tabs()
    assert len(windows) == 2 and len(tabs) == 2
    chrome_calls = [c for c in fake.calls if "chrome" in c]
    assert chrome_calls
    for c in chrome_calls:
        i = c.index("call")
        method = c[i + 1]
        payload = json.loads(c[i + 2])
        assert isinstance(payload, list)
        if method == "windows.getAll":
            assert isinstance(payload[0], dict)
        if method == "tabs.query":
            assert isinstance(payload[0], dict)


def test_old_string_args_rejected_by_fake():
    # sanity: fake enforces real OpenCLI JSON-array requirement
    fake = FakeBrowser()
    proc = fake.runner(["opencli", "browser", "chrome", "call", "tabs.query", "[]"])
    assert proc.returncode != 0
    proc = fake.runner(["opencli", "browser", "chrome", "call", "tabs.query", "windowId=1"])
    assert proc.returncode != 0


def test_wait_uses_supported_opencli_syntax():
    fake = FakeBrowser(bound={"windowId": 2, "url": "https://web.whatsapp.com/", "title": "WA"})
    b = make_backend(fake)
    bm = BraveManager(b, sleeper=lambda x: None)
    bm._bound_url = "https://web.whatsapp.com/"
    bm.wait()
    assert fake.page_ops[-1] == ("wait", ["time", "1.0"])
    bm.wait(selector=".loaded")
    assert fake.page_ops[-1] == ("wait", ["selector", ".loaded"])
    bm.wait(seconds=2, timeout_ms=5000)
    assert fake.page_ops[-1] == ("wait", ["time", "2", "--timeout", "5000"])


def test_bridge_retry():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[{"id": 1, "windowId": 1, "url": "https://web.whatsapp.com/", "active": True}],
    )
    fake.doctor_failures = 1
    svc, brave = make_service(fake)
    calls = {"n": 0}
    orig = brave.backend.doctor

    def doctor():
        calls["n"] += 1
        return orig()

    brave.backend.doctor = doctor
    res = brave.ensure()
    assert calls["n"] >= 2
    assert res.bound_verified is True


def test_invalid_origin_rejected():
    fake = FakeBrowser()
    b = make_backend(fake)
    bm = BraveManager(b, process_check=lambda: True, sleeper=lambda x: None)
    with pytest.raises(BraveError):
        bm.validate_origin("https://evil.com/")
    with pytest.raises(PreconditionError):
        bm.page_op("eval", "1", url="https://evil.com/")
    # fail-closed without bound url
    bm2 = BraveManager(b, process_check=lambda: True, sleeper=lambda x: None)
    with pytest.raises(PreconditionError):
        bm2.evaluate("1")


# ---- ensure / bind integration -------------------------------------------


def test_ensure_two_windows_reuses_existing_and_rebinds_stale():
    # Netflix active+focused in win 1; WhatsApp in win 2; stale binding to Netflix.
    fake = FakeBrowser(bound={"windowId": 1, "url": "https://www.netflix.com/", "title": "Netflix"})
    svc, brave = make_service(fake)
    out = svc.ensure()
    assert out["brave_was_running"] is True
    assert out["brave_launched"] is False
    assert out["windows_scanned"] == 2
    assert out["tabs_scanned"] == 2
    assert out["whatsapp_tabs_found"] == 1
    assert out["reused_existing"] is True
    assert out["created_new_tab"] is False
    assert out["target_window_id"] == 2
    assert out["target_tab_id"] == 20
    assert out["bound_verified"] is True
    assert out["bound_url"].startswith("https://web.whatsapp.com")
    assert out["target_url"].startswith("https://web.whatsapp.com")
    assert out["ui_state"] == "ready"
    # No tab creation, but unbind stale, focus window, activate tab, bind
    assert "tabs.create" not in fake.mutations
    assert "unbind" in fake.mutations
    assert "bind" in fake.mutations
    assert "windows.update:2" in fake.mutations
    assert "tabs.update:20" in fake.mutations
    assert fake.bound["windowId"] == 2
    assert fake.bound["url"] == "https://web.whatsapp.com/"
    # session list call used for verification
    assert any(c[:3] == ["browser", "session", "list"] for c in fake.calls)


def test_ensure_zero_tabs_creates_exactly_one():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[
            {
                "id": 10,
                "windowId": 1,
                "url": "https://www.netflix.com/",
                "active": True,
                "title": "Netflix",
            }
        ],
        bound=None,
    )
    svc, _ = make_service(fake)
    out = svc.ensure()
    assert out["whatsapp_tabs_found"] == 0
    assert out["reused_existing"] is False
    assert out["created_new_tab"] is True
    assert fake.mutations.count("tabs.create") == 1
    assert out["target_url"].startswith("https://web.whatsapp.com")
    assert out["bound_verified"] is True
    assert out["ui_state"] == "ready"


def test_ensure_never_creates_when_scan_fails():
    fake = FakeBrowser(windows=[{"id": 1, "focused": True}], tabs=[], bound=None)
    fake.fail_scan = True
    svc, _ = make_service(fake)
    with pytest.raises(BraveError) as ei:
        svc.ensure()
    assert "enumerate" in str(ei.value).lower() or "tabs" in str(ei.value).lower()
    assert "tabs.create" not in fake.mutations


def test_ensure_brave_not_running_launches_once():
    launches = {"n": 0}

    def launcher():
        launches["n"] += 1

    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[{"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True}],
        bound=None,
    )
    backend = make_backend(fake)
    brave = BraveManager(backend, process_check=lambda: False, launcher=launcher, sleeper=lambda x: None)
    res = brave.ensure()
    assert res.brave_was_running is False
    assert res.brave_launched is True
    assert launches["n"] == 1
    assert res.created_new_tab is True
    assert res.bound_verified is True


def test_ensure_multiple_wa_tabs_deterministic():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": False}, {"id": 2, "focused": True}],
        tabs=[
            {
                "id": 11,
                "windowId": 1,
                "url": "https://web.whatsapp.com/",
                "active": False,
                "lastAccessed": 100,
            },
            {
                "id": 12,
                "windowId": 2,
                "url": "https://web.whatsapp.com/",
                "active": True,
                "lastAccessed": 50,
            },
        ],
        bound=None,
    )
    svc, _ = make_service(fake)
    out = svc.ensure()
    assert out["whatsapp_tabs_found"] == 2
    assert out["target_tab_id"] == 12  # active preferred


def test_ensure_succeeds_when_window_focus_not_reflected():
    # KDE Plasma Wayland: windows.update focused=true does not make
    # windows.getAll report focused=True. Target tab active + verified bind
    # must still succeed.
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": False}, {"id": 2, "focused": False}],
        tabs=[
            {"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True},
            {
                "id": 20,
                "windowId": 2,
                "url": "https://web.whatsapp.com/",
                "active": True,
                "title": "WhatsApp",
            },
        ],
        bound=None,
        wm_reflects_focus=False,
    )
    svc, _ = make_service(fake)
    out = svc.ensure()
    assert out["extra"]["window_focused"] is False
    assert out["bound_verified"] is True
    assert out["bound_url"].startswith("https://web.whatsapp.com")
    assert out["target_window_id"] == 2
    assert out["target_tab_id"] == 20
    assert out["ui_state"] == "ready"
    assert fake.bound["url"] == "https://web.whatsapp.com/"
    assert "tabs.create" not in fake.mutations


def test_ensure_fails_actionably_when_bind_would_target_wrong_tab():
    # Focus request ignored: bind would select Netflix active tab in win 1.
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}, {"id": 2, "focused": False}],
        tabs=[
            {"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True},
            {"id": 20, "windowId": 2, "url": "https://web.whatsapp.com/", "active": True},
        ],
        bound=None,
        focus_update_ignored=True,
    )
    svc, _ = make_service(fake)
    with pytest.raises(BraveError) as ei:
        svc.ensure()
    msg = str(ei.value)
    assert "bind would select the wrong tab" in msg
    assert "netflix.com" in msg
    assert "Focus the WhatsApp Web window/tab" in msg
    assert "bind" not in fake.mutations
    assert fake.bound is None


def test_ensure_fails_when_target_tab_cannot_be_activated():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}, {"id": 2, "focused": False}],
        tabs=[
            {"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True},
            {"id": 20, "windowId": 2, "url": "https://web.whatsapp.com/", "active": False},
        ],
        bound=None,
        tabs_update_ignored=True,
    )
    svc, _ = make_service(fake)
    with pytest.raises(BraveError) as ei:
        svc.ensure()
    assert "Failed to activate WhatsApp tab" in str(ei.value)
    assert "bind" not in fake.mutations


def test_ensure_bind_verification_failure_actionable():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[{"id": 10, "windowId": 1, "url": "https://web.whatsapp.com/", "active": True}],
        bound=None,
    )
    fake.bind_noop = True  # bind returns ok but session stays unbound
    svc, _ = make_service(fake)
    with pytest.raises(BraveError) as ei:
        svc.ensure()
    msg = str(ei.value)
    assert "verification failed" in msg.lower()
    assert "whatsapp-cli" in msg
    assert svc._bound is False
    assert svc._discovery is None


def test_ensure_verification_wrong_url_fails():
    fake = FakeBrowser(bound={"windowId": 1, "url": "https://www.netflix.com/", "title": "Netflix"})
    # Make bind silently attach to Netflix (simulating wrong active tab race).
    orig_runner = fake.runner

    def runner(cmd, capture_output=True, text=True, timeout=None):
        args = list(cmd)[1:]
        if args and args[0] == "browser" and "bind" in args:
            fake.bound = {"windowId": 1, "url": "https://www.netflix.com/", "title": "Netflix"}
            return FakeProc(json.dumps({"ok": True, "data": {"bound": True}}), 0)
        return orig_runner(cmd, capture_output=True, text=True, timeout=timeout)

    backend = OpenCLIBackend(runner=runner)
    backend._resolved = "/usr/bin/opencli"
    brave = BraveManager(backend, process_check=lambda: True, sleeper=lambda x: None)
    svc = WhatsAppService(backend=backend, brave=brave)
    with pytest.raises(BraveError) as ei:
        svc.ensure()
    assert "non-whatsapp" in str(ei.value).lower() or "verification failed" in str(ei.value).lower()


def test_ensure_unbind_failure_reported():
    fake = FakeBrowser(bound={"windowId": 1, "url": "https://www.netflix.com/", "title": "Netflix"})
    orig_runner = fake.runner

    def runner(cmd, capture_output=True, text=True, timeout=None):
        args = list(cmd)[1:]
        if args and args[0] == "browser" and "unbind" in args:
            return FakeProc(json.dumps({"ok": False, "error": "cannot unbind"}), 1, "cannot unbind")
        return orig_runner(cmd, capture_output=True, text=True, timeout=timeout)

    backend = OpenCLIBackend(runner=runner)
    backend._resolved = "/usr/bin/opencli"
    brave = BraveManager(backend, process_check=lambda: True, sleeper=lambda x: None)
    svc = WhatsAppService(backend=backend, brave=brave)
    with pytest.raises(BraveError) as ei:
        svc.ensure()
    assert "unbind" in str(ei.value).lower()


# ---- status ---------------------------------------------------------------


def test_status_counts_whatsapp_tabs_read_only_with_stale_binding():
    fake = FakeBrowser(bound={"windowId": 1, "url": "https://www.netflix.com/", "title": "Netflix"})
    svc, _ = make_service(fake)
    st = svc.status()
    assert st["brave_running"] is True
    assert st["bridge_ok"] is True
    assert st["whatsapp_tabs"] == 1
    assert st["whatsapp_tab_windows"] == [2]
    assert st["windows_scanned"] == 2
    assert st["tabs_scanned"] == 2
    assert st["bound_session"] is False
    assert st["ui_state"] is None
    # read-only: no mutations, no page eval
    assert fake.mutations == []
    assert fake.page_ops == []


def test_status_with_valid_bound_reports_ui_state_read_only():
    fake = FakeBrowser(bound={"windowId": 2, "url": "https://web.whatsapp.com/", "title": "WhatsApp"})
    svc, _ = make_service(fake)
    st = svc.status()
    assert st["bound_session"] is True
    assert st["bound_url"] == "https://web.whatsapp.com/"
    assert st["ui_state"] == "ready"
    assert st["whatsapp_tabs"] == 1
    assert fake.mutations == []


def test_status_counts_pending_and_redirected_whatsapp_tabs():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[
            {"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True},
            {
                "id": 11,
                "windowId": 1,
                "url": "https://web.whatsapp.com/some/path?x=1",
                "active": False,
            },
            {
                "id": 12,
                "windowId": 1,
                "url": "",
                "pendingUrl": "https://web.whatsapp.com/",
                "active": False,
                "status": "loading",
            },
            {"id": 13, "windowId": 1, "url": "https://web.whatsapp.com", "active": False},
        ],
        bound=None,
    )
    svc, _ = make_service(fake)
    st = svc.status()
    assert st["whatsapp_tabs"] == 3
    assert st["windows_scanned"] == 1 and st["tabs_scanned"] == 4
    assert st["bound_session"] is False


def test_status_correct_chrome_call_used_not_tabs_alias():
    fake = FakeBrowser(bound=None)
    svc, _ = make_service(fake)
    svc.status()
    # no "tabs" legacy alias called
    assert not any(c[:2] == ["browser", "tabs"] for c in fake.calls)
    method_calls = [c for c in fake.calls if "chrome" in c]
    methods = [c[c.index("call") + 1] for c in method_calls]
    assert "windows.getAll" in methods
    assert "tabs.query" in methods


# ---- UI state detection ---------------------------------------------------


def _bound_fake(**kwargs):
    return FakeBrowser(bound={"windowId": 2, "url": "https://web.whatsapp.com/", "title": "WhatsApp"}, **kwargs)


def _bound_facade(**kwargs):
    fake = _bound_fake(**kwargs)
    facade = BraveManager(make_backend(fake), process_check=lambda: True, sleeper=lambda x: None)
    facade._bound_url = "https://web.whatsapp.com/"
    return fake, facade


def test_detect_state_waits_through_transient_states():
    from cli_anything.whatsapp.core.chat_list import detect_state

    fake, facade = _bound_facade()
    fake.page_state_sequence = ["loading", "unknown", "ready"]
    assert detect_state(facade, wait=True, timeout=5, sleeper=lambda x: None) == "ready"


def test_detect_state_unknown_timeout_actionable():
    from cli_anything.whatsapp.core.chat_list import detect_state

    fake, facade = _bound_facade()
    fake.page["state"] = {"state": "unknown", "host": "web.whatsapp.com", "ready_state": "complete"}
    with pytest.raises(PreconditionError) as ei:
        detect_state(facade, wait=True, timeout=0, sleeper=lambda x: None)
    msg = str(ei.value)
    assert "Unexpected WhatsApp UI state" in msg
    assert "state=unknown" in msg
    assert "host=web.whatsapp.com" in msg


def test_detect_state_loading_timeout_actionable():
    from cli_anything.whatsapp.core.chat_list import detect_state

    fake, facade = _bound_facade()
    fake.page["state"] = "loading"
    with pytest.raises(PreconditionError) as ei:
        detect_state(facade, wait=True, timeout=0, sleeper=lambda x: None)
    assert "still loading" in str(ei.value)


def test_detect_state_blocked_dialog_actionable():
    from cli_anything.whatsapp.core.chat_list import detect_state

    fake, facade = _bound_facade()
    fake.page["state"] = {
        "state": "blocked",
        "host": "web.whatsapp.com",
        "ready_state": "complete",
        "has_dialog": True,
        "has_app": False,
    }
    with pytest.raises(PreconditionError) as ei:
        detect_state(facade)
    msg = str(ei.value)
    assert "blocked by a dialog" in msg
    assert "has_dialog=1" in msg


def test_detect_state_qr_actionable():
    from cli_anything.whatsapp.core.chat_list import detect_state

    fake, facade = _bound_facade()
    fake.page["state"] = "qr"
    with pytest.raises(PreconditionError, match="not logged in"):
        detect_state(facade)


def test_ensure_polls_loading_state_until_ready():
    fake = _bound_fake()
    fake.page_state_sequence = ["loading", "ready"]
    svc, _ = make_service(fake)
    out = svc.ensure()
    assert out["ui_state"] == "ready"
    assert out["bound_verified"] is True


def test_ensure_unknown_state_timeout_actionable():
    fake = _bound_fake()
    fake.page["state"] = "unknown"
    svc, brave = make_service(fake)
    brave.poll_timeout = 0
    with pytest.raises(PreconditionError) as ei:
        svc.ensure()
    assert "state=unknown" in str(ei.value)
    assert svc._bound is False and svc._discovery is None


# ---- window listing / selection ------------------------------------------


def test_windows_listing_reports_counts_and_active_tab():
    fake = FakeBrowser(windows=[{"id": 1, "focused": False}, {"id": 2, "focused": True}])
    svc, _ = make_service(fake)
    rows = svc.windows()
    assert [r["index"] for r in rows] == [0, 1]
    assert [r["window_id"] for r in rows] == [1, 2]
    assert rows[0]["tab_count"] == 1 and rows[0]["whatsapp_tabs"] == 0
    assert rows[1]["tab_count"] == 1 and rows[1]["whatsapp_tabs"] == 1
    assert rows[1]["focused"] is True and rows[1]["last_focused"] is True
    assert rows[1]["active_tab_url"] == "https://web.whatsapp.com/"


def test_ensure_window_reuses_existing_whatsapp_in_that_window():
    fake = FakeBrowser()
    svc, _ = make_service(fake)
    out = svc.ensure(window="2")
    assert out["selection_mode"] == "window"
    assert out["requested_window"] == "2"
    assert out["target_window_id"] == 2
    assert out["target_tab_id"] == 20
    assert out["reused_existing"] is True
    assert out["created_new_tab"] is False
    assert "tabs.create" not in fake.mutations


def test_ensure_window_index_resolves_listing_order():
    fake = FakeBrowser(
        windows=[{"id": 101, "focused": True}, {"id": 202, "focused": False}],
        tabs=[
            {"id": 10, "windowId": 101, "url": "https://www.netflix.com/", "active": True},
            {"id": 20, "windowId": 202, "url": "https://web.whatsapp.com/", "active": True},
        ],
        bound=None,
    )
    svc, _ = make_service(fake)
    out = svc.ensure(window="1")  # index 1 -> second listed window (202)
    assert out["target_window_id"] == 202
    assert out["reused_existing"] is True


def test_ensure_window_exact_id_wins_over_index():
    fake = FakeBrowser()  # window ids 1,2
    svc, _ = make_service(fake)
    out = svc.ensure(window="1")  # exact id 1, not index 1 (which is window 2)
    assert out["target_window_id"] == 1
    assert out["created_new_tab"] is True


def test_ensure_window_creates_tab_in_chosen_window_even_if_whatsapp_elsewhere():
    fake = FakeBrowser()  # WhatsApp exists in window 2 only
    svc, _ = make_service(fake)
    out = svc.ensure(window="1")
    assert out["target_window_id"] == 1
    assert out["created_new_tab"] is True
    assert out["reused_existing"] is False
    created = next(t for t in fake.tabs if t["id"] == out["target_tab_id"])
    assert created["windowId"] == 1


def test_ensure_invalid_window_actionable():
    fake = FakeBrowser()
    svc, _ = make_service(fake)
    with pytest.raises(BraveError) as ei:
        svc.ensure(window="99")
    msg = str(ei.value)
    assert "Window '99' not found" in msg
    assert "windows" in msg
    assert "tabs.create" not in fake.mutations


def test_ensure_new_window_creates_window_and_tab_even_if_whatsapp_exists():
    fake = FakeBrowser()  # WhatsApp already exists in window 2
    svc, _ = make_service(fake)
    before = len(fake.windows)
    out = svc.ensure(new_window=True)
    assert out["selection_mode"] == "new_window"
    assert out["created_new_window"] is True
    assert out["created_new_tab"] is True
    assert out["reused_existing"] is False
    assert "windows.create" in fake.mutations
    assert len(fake.windows) == before + 1
    assert out["target_window_id"] == fake.windows[-1]["id"]


def test_ensure_window_and_new_window_mutually_exclusive():
    fake = FakeBrowser()
    svc, _ = make_service(fake)
    with pytest.raises(PreconditionError, match="mutually exclusive"):
        svc.ensure(window="1", new_window=True)
    assert fake.mutations == []


def test_ensure_new_window_error_actionable():
    fake = FakeBrowser()
    fake.window_create_error = True
    svc, _ = make_service(fake)
    with pytest.raises(BraveError, match="Failed to create Brave window"):
        svc.ensure(new_window=True)


def test_ensure_waits_for_created_tab_committed_url_before_binding():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[{"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True}],
        bound=None,
    )
    fake.pending_tab_rounds = 2
    svc, _ = make_service(fake)
    out = svc.ensure()
    assert out["created_new_tab"] is True
    assert out["bound_verified"] is True
    assert out["bound_url"].startswith("https://web.whatsapp.com")


def test_ensure_waits_for_reused_pending_tab_committed_url():
    fake = FakeBrowser(
        tabs=[
            {
                "id": 20,
                "windowId": 2,
                "url": "",
                "pendingUrl": "https://web.whatsapp.com/",
                "active": True,
                "status": "loading",
            }
        ],
        bound=None,
    )
    fake._pending_tabs[20] = 2
    svc, _ = make_service(fake)
    out = svc.ensure()
    assert out["reused_existing"] is True
    assert out["created_new_tab"] is False
    assert out["bound_verified"] is True
    assert fake.tabs[0]["url"] == "https://web.whatsapp.com/"


def test_ensure_created_tab_not_committed_times_out_actionable():
    fake = FakeBrowser(
        windows=[{"id": 1, "focused": True}],
        tabs=[{"id": 10, "windowId": 1, "url": "https://www.netflix.com/", "active": True}],
        bound=None,
    )
    fake.pending_tab_rounds = 10**9
    svc, brave = make_service(fake)
    brave.poll_timeout = 0
    with pytest.raises(BraveError, match="did not finish opening"):
        svc.ensure()
    assert "bind" not in fake.mutations


# ---- DOM commands through wired facade -----------------------------------


def _bound_service_with_page(fake_page=None):
    fake = FakeBrowser(bound={"windowId": 2, "url": "https://web.whatsapp.com/", "title": "WhatsApp"})
    if fake_page:
        fake.page.update(fake_page)
    svc, brave = make_service(fake)
    svc._bound = True
    return svc, brave, fake


def test_chats_dispatch_through_facade():
    svc, brave, fake = _bound_service_with_page()
    chats = svc.chats(unread=True, limit=5)
    assert len(chats) == 1 and chats[0]["name"] == "Alice"
    assert any(op[0] == "eval" for op in fake.page_ops)
    # page commands carry our session
    assert any("--session" in c and "whatsapp-cli" in c for c in fake.calls)


def test_read_opens_chat_and_dispatches():
    svc, brave, fake = _bound_service_with_page()
    msgs = svc.read("Alice", limit=20)
    assert len(msgs) == 2 and msgs[0]["text"] == "hello"
    # open_chat used a supported wait command
    wait_ops = [op for op in fake.page_ops if op[0] == "wait"]
    assert wait_ops and wait_ops[0][1][0] == "time"


def test_search_dispatch_through_facade(monkeypatch):
    svc, brave, fake = _bound_service_with_page()
    from cli_anything.whatsapp.core import search as search_mod

    seen = {}

    def fake_global(backend, query, **kwargs):
        seen["global"] = (backend, query)
        return [{"chat": "Alice", "snippet": "hi", "type": "chat"}]

    def fake_in_chat(backend, query, chat_name=None, **kwargs):
        seen["chat"] = (backend, query, chat_name)
        return [{"chat": chat_name, "snippet": "hello", "type": "message"}]

    monkeypatch.setattr(search_mod, "search_global", fake_global)
    monkeypatch.setattr(search_mod, "search_in_chat", fake_in_chat)
    res = svc.search("alice")
    assert res and res[0]["chat"] == "Alice"
    assert seen["global"] == (brave, "alice")
    res2 = svc.search("hello", chat="Alice")
    assert res2 and res2[0]["chat"] == "Alice"
    assert seen["chat"] == (brave, "hello", "Alice")


def test_chats_triggers_ensure_and_uses_facade_when_unbound():
    fake = FakeBrowser(bound=None)  # stale none; whatsapp tab in win2
    svc, brave = make_service(fake)
    chats = svc.chats()
    assert len(chats) == 2
    assert svc._bound is True
    assert fake.bound["url"] == "https://web.whatsapp.com/"


def test_send_without_confirm_never_invokes_page():
    svc, brave, fake = _bound_service_with_page()
    with pytest.raises(ActionRefusedError):
        svc.send("Alice", "hello")
    assert fake.page_ops == []
    assert fake.mutations == []


def test_send_with_confirm_invokes_mock_page_only():
    svc, brave, fake = _bound_service_with_page()
    res = svc.send("Alice", "hello", confirm=True)
    assert res == {"sent": True, "chat": "Alice", "length": 5}
    kinds = [op[0] for op in fake.page_ops]
    assert "fill" in kinds
    assert "keys" in kinds
    # runner was fake; still no real mutations beyond page eval/fill/keys
    assert fake.mutations == []


def test_preview_never_touches_backend():
    svc, brave, fake = _bound_service_with_page()
    pv = svc.preview("Alice", "hello")
    assert pv["sent"] is False and pv["confirmation_required"] is True
    assert fake.calls == []
