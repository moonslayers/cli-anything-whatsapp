"""Brave/WhatsApp Web discovery and OpenCLI session binding.

Public page-backend facade (passed by WhatsAppService to the DOM adapters):
    evaluate(js, url=None)
    click(selector, url=None)
    fill(selector, value, url=None)
    type_text(text, url=None)
    keys(keys, url=None)
    wait(selector=None, *, seconds=None, timeout_ms=None, url=None)
Each returns the OpenCLI ``Envelope`` (``.data`` holds the page result).
All page operations are scoped to the verified WhatsApp session.
"""

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from cli_anything.whatsapp.core.common import poll_until
from cli_anything.whatsapp.utils.diag import get_logger
from cli_anything.whatsapp.utils.errors import PreconditionError, WhatsAppError

WHATSAPP_HOST = "web.whatsapp.com"
WHATSAPP_URL = "https://web.whatsapp.com/"
DEFAULT_SESSION = "whatsapp-cli"

# Brave release channels in priority order (stable -> beta -> dev -> nightly).
BRAVE_CHANNELS = [
    ("stable", ["brave", "brave-browser", "brave-bin", "brave-browser-stable"]),
    ("beta", ["brave-browser-beta", "brave-beta"]),
    ("dev", ["brave-browser-dev", "brave-dev"]),
    ("nightly", ["brave-browser-nightly", "brave-nightly"]),
]
BRAVE_CHANNEL_ORDER = [name for name, _ in BRAVE_CHANNELS]
BRAVE_CHANNEL_CANDIDATES = {name: list(cands) for name, cands in BRAVE_CHANNELS}


@dataclass
class DiscoveryResult:
    brave_was_running: bool = False
    brave_launched: bool = False
    windows_scanned: int = 0
    tabs_scanned: int = 0
    whatsapp_tabs_found: int = 0
    reused_existing: bool = False
    created_new_tab: bool = False
    created_new_window: bool = False
    selection_mode: str = "default"  # default | window | new_window
    requested_window: Optional[Any] = None
    target_window_id: Optional[Any] = None
    target_tab_id: Optional[Any] = None
    target_title: Optional[str] = None
    target_url: Optional[str] = None
    session: str = DEFAULT_SESSION
    bound_url: Optional[str] = None
    bound_verified: bool = False
    extra: dict = field(default_factory=dict)


class BraveError(WhatsAppError):
    pass


class BraveManager:
    def __init__(
        self,
        backend,
        session: str = DEFAULT_SESSION,
        brave_binary: str = "/opt/brave-bin/brave",
        process_check: Optional[Callable] = None,
        launcher: Optional[Callable] = None,
        sleeper: Callable = time.sleep,
        poll_interval: float = 0.5,
        poll_timeout: float = 10.0,
        default_wait_seconds: float = 1.0,
    ):
        self.backend = backend
        self.session = session
        self.brave_binary = brave_binary
        self.process_check = process_check or self._default_process_check
        self.launcher = launcher or self._default_launcher
        self.sleeper = sleeper
        self.poll_interval = poll_interval
        self.poll_timeout = poll_timeout
        self.default_wait_seconds = default_wait_seconds
        self._bound_url: Optional[str] = None

    # comm is truncated to 15 chars by the kernel; map the unique prefixes.
    _COMM_TRUNCATED = {
        "brave-browser-s": "stable",
        "brave-browser-b": "beta",
        "brave-browser-d": "dev",
        "brave-browser-n": "nightly",
    }

    def _is_zombie(self, base: str) -> bool:
        try:
            with open(base + "/stat", "r", encoding="utf-8", errors="replace") as f:
                stat = f.read()
        except OSError:
            return False
        idx = stat.rfind(")")
        if idx == -1:
            return False
        parts = stat[idx + 1 :].split()
        return bool(parts) and parts[0] == "Z"

    def _running_process_executables(self, proc_root: str = "/proc") -> list:
        """Return executable identifiers for running processes.

        Prefer the non-truncated basename of argv[0] from cmdline. Fall back to
        comm (with 15-char truncation mapping) only when cmdline is empty or
        unreadable. Zombies are ignored. Missing PIDs are tolerated.
        """
        names = []
        try:
            pid_dirs = os.listdir(proc_root)
        except OSError as e:
            get_logger().debug("process scan failed: %s", type(e).__name__)
            return names
        for pid_dir in pid_dirs:
            if not pid_dir.isdigit():
                continue
            base = os.path.join(proc_root, pid_dir)
            if self._is_zombie(base):
                continue
            added = False
            try:
                with open(os.path.join(base, "cmdline"), "rb") as f:
                    data = f.read()
                if data:
                    argv0 = data.split(b"\x00", 1)[0]
                    if argv0:
                        names.append(os.path.basename(argv0.decode("utf-8", "replace")))
                        added = True
            except OSError:
                pass
            if not added:
                try:
                    with open(os.path.join(base, "comm"), "r", encoding="utf-8", errors="replace") as f:
                        comm = f.read().strip()
                except OSError:
                    comm = ""
                if comm:
                    if comm in self._COMM_TRUNCATED:
                        # map truncated comm back to a canonical candidate name
                        names.append(
                            {
                                "stable": "brave-browser-stable",
                                "beta": "brave-browser-beta",
                                "dev": "brave-browser-dev",
                                "nightly": "brave-browser-nightly",
                            }[self._COMM_TRUNCATED[comm]]
                        )
                    else:
                        names.append(comm)
        return names

    def running_brave_channels(self) -> list:
        """Return running Brave channels in priority order (stable->...->nightly)."""
        execs = set(self._running_process_executables())
        running = set()
        for channel, cands in BRAVE_CHANNELS:
            if any(cand in execs for cand in cands):
                running.add(channel)
        return [c for c in BRAVE_CHANNEL_ORDER if c in running]

    def running_brave_channel(self) -> Optional[str]:
        channels = self.running_brave_channels()
        return channels[0] if channels else None

    def _default_process_check(self) -> bool:
        return bool(self.running_brave_channels())

    def _resolve_brave_binary(self) -> str:
        env = os.environ.get("BRAVE_BIN") or os.environ.get("BRAVE_BINARY")
        if env:
            return env
        if self.brave_binary and os.path.isabs(self.brave_binary) and os.path.exists(self.brave_binary):
            return self.brave_binary
        for channel in BRAVE_CHANNEL_ORDER:
            for cand in BRAVE_CHANNEL_CANDIDATES[channel]:
                found = shutil.which(cand)
                if found:
                    return found
        if self.brave_binary:
            return self.brave_binary
        raise BraveError("Brave binary not found; set BRAVE_BIN or install Brave.")

    def _default_launcher(self):
        binary = self._resolve_brave_binary()
        try:
            subprocess.Popen(
                [binary],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except FileNotFoundError as e:
            raise BraveError(f"Brave binary not found or not executable: {binary}") from e

    def is_whatsapp_url(self, url: str) -> bool:
        return self._is_whatsapp_url(url)

    def _is_whatsapp_url(self, url: str) -> bool:
        if not url:
            return False
        try:
            from urllib.parse import urlparse

            p = urlparse(url)
            return p.scheme == "https" and p.hostname == WHATSAPP_HOST
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            return False

    @staticmethod
    def _safe_host(url: Optional[str]) -> str:
        """Host-only, privacy-safe description of a URL for error messages."""
        if not url:
            return "unknown"
        try:
            from urllib.parse import urlparse

            return urlparse(url).hostname or "unknown"
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            return "unknown"

    @staticmethod
    def _tab_url(tab) -> str:
        """Committed URL when available, otherwise Chrome's pendingUrl."""
        if not isinstance(tab, dict):
            return ""
        return tab.get("url") or tab.get("pendingUrl") or ""

    def is_whatsapp_tab(self, tab) -> bool:
        return self._is_whatsapp_tab(tab)

    def _is_whatsapp_tab(self, tab) -> bool:
        """Match a WhatsApp tab even while it is still navigating.

        A freshly created tab often has an empty/old ``url`` and the target in
        ``pendingUrl``; both are considered so scans never report zero tabs for
        a tab that is merely loading.
        """
        if not isinstance(tab, dict):
            return False
        return any(self._is_whatsapp_url(u or "") for u in (tab.get("url"), tab.get("pendingUrl")))

    # ---- OpenCLI low-level helpers -------------------------------------
    def _chrome_call(self, method: str, args: Optional[list] = None):
        """Call opencli browser chrome call <method> '<json-array>'."""
        payload = json.dumps(args if args is not None else [])
        return self.backend.browser_cmd("chrome", "call", method, payload)

    @staticmethod
    def _as_list(data, key: Optional[str] = None) -> list:
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if isinstance(data, dict):
            if key and isinstance(data.get(key), list):
                return [x for x in data[key] if isinstance(x, dict)]
            for k in ("items", "results", "tabs", "windows"):
                if isinstance(data.get(k), list):
                    return [x for x in data[k] if isinstance(x, dict)]
        return []

    def _get_windows(self) -> list:
        env = self._chrome_call("windows.getAll", [{}])
        return self._as_list(getattr(env, "data", None), "windows")

    def _get_tabs_all(self) -> list:
        env = self._chrome_call("tabs.query", [{}])
        return self._as_list(getattr(env, "data", None), "tabs")

    def scan_windows_and_tabs(self):
        """Read-only: enumerate all Brave windows and all tabs of every window.

        Returns (windows, tabs). Raises BraveError if enumeration cannot be
        completed reliably (so callers never mistake a failure for "zero tabs").
        """
        try:
            windows = self._get_windows()
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            raise BraveError(f"Could not enumerate Brave windows via OpenCLI chrome call: {e}") from e
        all_tabs = []
        per_window_failed = False
        for w in windows:
            wid = w.get("id")
            try:
                env = self._chrome_call("tabs.query", [{"windowId": wid}])
                tabs = self._as_list(getattr(env, "data", None), "tabs")
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                per_window_failed = True
                break
            for t in tabs:
                if t.get("windowId") is None:
                    t["windowId"] = wid
            all_tabs.extend(tabs)
        if per_window_failed:
            # fallback: one global query, never leak a partial scan as complete
            try:
                all_tabs = self._get_tabs_all()
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                raise BraveError(f"Could not enumerate Brave tabs via OpenCLI chrome call: {e}") from e
        return windows, all_tabs

    def list_windows(self) -> list:
        """Read-only window listing to help the user choose a target window."""
        windows, tabs = self.scan_windows_and_tabs()
        try:
            last_focused_tab = self._get_last_focused_active_tab()
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            last_focused_tab = None
        last_focused_wid = (last_focused_tab or {}).get("windowId")
        rows = []
        for index, w in enumerate(windows):
            wid = w.get("id")
            wtabs = [t for t in tabs if t.get("windowId") == wid]
            active = next((t for t in wtabs if t.get("active")), None)
            rows.append(
                {
                    "index": index,
                    "window_id": wid,
                    "focused": bool(w.get("focused")),
                    "last_focused": wid == last_focused_wid,
                    "type": w.get("type"),
                    "tab_count": len(wtabs),
                    "whatsapp_tabs": len([t for t in wtabs if self._is_whatsapp_tab(t)]),
                    "active_tab_id": (active or {}).get("id"),
                    "active_tab_title": (active or {}).get("title"),
                    "active_tab_url": self._tab_url(active) if active else None,
                }
            )
        return rows

    def _resolve_window(self, value, windows) -> dict:
        """Resolve a window argument: exact window id first, then listing index."""
        text = str(value).strip()
        for w in windows:
            if str(w.get("id")) == text:
                return w
        try:
            idx = int(text)
        except (TypeError, ValueError):
            idx = None
        if idx is not None and 0 <= idx < len(windows):
            return windows[idx]
        available = ", ".join(f"{i}:{w.get('id')}" for i, w in enumerate(windows)) or "none"
        raise BraveError(f"Window '{value}' not found. Available windows (index:window_id): {available}. Run `windows` to list them; pass an exact window id (preferred) or its 0-based index.")

    def _default_target_window_id(self, windows) -> Optional[Any]:
        """Window used when ensure has to open a tab in an existing window."""
        try:
            tab = self._get_last_focused_active_tab()
            if tab and tab.get("windowId") is not None:
                return tab["windowId"]
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            pass
        for w in windows:
            if w.get("focused"):
                return w.get("id")
        return windows[0].get("id") if windows else None

    def _wait_for_whatsapp_tab(
        self,
        tab_id: Optional[Any],
        window_id: Optional[Any] = None,
        timeout: Optional[float] = None,
    ) -> dict:
        """Wait until the opened tab has a committed WhatsApp URL.

        ``pendingUrl`` alone is not enough for binding: OpenCLI bind reads the
        tab's committed URL. Polls all windows/tabs until the tab is visible and
        committed, then returns its live tab dict.
        """
        timeout = self.poll_timeout if timeout is None else timeout
        observed = {"value": None}

        def factory():
            _, tabs = self.scan_windows_and_tabs()
            tab = None
            if tab_id is not None:
                tab = next((t for t in tabs if t.get("id") == tab_id), None)
            if tab is None and window_id is not None:
                candidates = [t for t in tabs if t.get("windowId") == window_id and self._is_whatsapp_tab(t)]
                if candidates:
                    tab = self._select_whatsapp_tab(candidates, tabs)
            if tab is not None and self._is_whatsapp_url(tab.get("url") or ""):
                return tab
            if tab is not None:
                observed["value"] = self._tab_url(tab)
            return None

        def error_factory(last, t):
            host = self._safe_host(observed["value"]) if observed["value"] else "no WhatsApp tab visible yet"
            raise BraveError(
                f"WhatsApp Web tab did not finish opening within {t:.1f}s "
                f"(window={window_id}, observed host={host}). It may still be loading: "
                "retry `ensure`, or open https://web.whatsapp.com/ manually in Brave."
            )

        return poll_until(factory, lambda r: r is not None, timeout=timeout, interval=self.poll_interval, sleeper=self.sleeper, error_factory=error_factory)

    def _create_whatsapp_tab(self, window_id: Optional[Any] = None) -> dict:
        props = {"url": WHATSAPP_URL}
        if window_id is not None:
            props["windowId"] = window_id
        try:
            cenv = self._chrome_call("tabs.create", [props])
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            raise BraveError(f"Failed to create WhatsApp Web tab: {e}") from e
        cdata = getattr(cenv, "data", None)
        created = cdata if isinstance(cdata, dict) else {}
        tid = created.get("id")
        wid = created.get("windowId", window_id)
        if tid is None:
            return self._wait_for_whatsapp_tab(None, wid)
        return self._wait_for_whatsapp_tab(tid, wid)

    def _create_whatsapp_window(self, known_window_ids=None) -> dict:
        known = set(known_window_ids or [])
        try:
            cenv = self._chrome_call("windows.create", [{"url": WHATSAPP_URL}])
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            raise BraveError(f"Failed to create Brave window with WhatsApp Web: {e}") from e
        cdata = getattr(cenv, "data", None)
        created = cdata if isinstance(cdata, dict) else {}
        wid = created.get("id")
        tabs = created.get("tabs")
        if wid is None:
            windows, _ = self.scan_windows_and_tabs()
            new_windows = [w for w in windows if w.get("id") not in known]
            if not new_windows:
                raise BraveError("windows.create returned no window id and no new Brave window appeared.")
            wid = new_windows[0].get("id")
        tab = None
        if isinstance(tabs, list):
            wa = [t for t in tabs if isinstance(t, dict) and self._is_whatsapp_tab(t)]
            if wa:
                tab = wa[0]
        if tab is not None and self._is_whatsapp_url(tab.get("url") or ""):
            return tab
        return self._wait_for_whatsapp_tab(None, wid)

    def get_binding(self) -> Optional[dict]:
        """Read-only: inspect OpenCLI session list for our bound session."""
        env = self.backend.browser_cmd("session", "list")
        data = getattr(env, "data", None)
        sessions = data.get("sessions") if isinstance(data, dict) else data
        if not isinstance(sessions, list):
            return None
        for s in sessions:
            if isinstance(s, dict) and s.get("session") == self.session:
                tabs = s.get("tabs") or []
                first = tabs[0] if tabs and isinstance(tabs[0], dict) else {}
                return {
                    "bound": True,
                    "window_id": s.get("windowId") or first.get("windowId"),
                    "url": first.get("url"),
                    "title": first.get("title"),
                    "page": first.get("page"),
                    "kind": s.get("kind"),
                }
        return None

    def unbind(self):
        """Detach our session. Raises BraveError if OpenCLI rejects it."""
        try:
            env = self.backend.browser_cmd("unbind", session=self.session)
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            raise BraveError(f"Failed to unbind stale session '{self.session}': {e}") from e
        data = getattr(env, "data", None)
        if isinstance(data, dict) and data.get("unbound") is False:
            raise BraveError(f"OpenCLI refused to unbind session '{self.session}': {data}")

    def wake_bridge(self):
        for delay in (0.2, 0.5, 1.0):
            try:
                self.backend.doctor()
                return True
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                self.sleeper(delay)
        try:
            self.backend.doctor()
            return True
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            return False

    def _wake_bridge(self):
        return self.wake_bridge()

    # ---- discovery / bind ----------------------------------------------
    def _select_whatsapp_tab(self, wa_tabs, all_tabs):
        def key(t):
            active = 0 if t.get("active") else 1
            la = t.get("lastAccessed") or t.get("last_accessed") or 0
            try:
                la = -float(la)
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                la = 0
            try:
                idx = all_tabs.index(t)
            except ValueError:
                idx = 0
            return (active, la, idx)

        return sorted(wa_tabs, key=key)[0]

    def _get_last_focused_active_tab(self) -> Optional[dict]:
        """Read-only: the active tab OpenCLI ``bind`` would select."""
        env = self._chrome_call("tabs.query", [{"active": True, "lastFocusedWindow": True}])
        tabs = self._as_list(getattr(env, "data", None), "tabs")
        return tabs[0] if tabs else None

    def _activate_tab(self, wid, tid) -> bool:
        """Activate the target tab and make its window Chrome's last-focused.

        Window-manager ``focused`` flags in windows.getAll are not reliable on
        all compositors (e.g. KDE Wayland). Only the target tab being active is
        a hard precondition; window focus is best-effort. OpenCLI bind selects
        the active tab of Chrome's last-focused window, which is verified
        separately before bind. Returns whether the window focused flag was
        reflected (informational only).
        """
        last_err = None
        for attempt in range(2):
            errs = []
            if wid is not None:
                try:
                    self._chrome_call("windows.update", [wid, {"focused": True}])
                except Exception as e:
                    get_logger().debug("swallowed exception: %s", type(e).__name__)
                    errs.append(f"windows.update: {e}")
            if tid is not None:
                try:
                    self._chrome_call("tabs.update", [tid, {"active": True}])
                except Exception as e:
                    get_logger().debug("swallowed exception: %s", type(e).__name__)
                    errs.append(f"tabs.update: {e}")
            if errs:
                last_err = "; ".join(errs)
            try:
                windows, tabs = self.scan_windows_and_tabs()
                target = next((t for t in tabs if t.get("id") == tid), None)
                win = next((w for w in windows if w.get("id") == wid), None)
                active_ok = bool(target and target.get("active"))
                focus_ok = bool(win is None or win.get("focused"))
                if active_ok:
                    return focus_ok
                last_err = last_err or (f"target tab {tid} active={bool(target and target.get('active'))}")
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                last_err = str(e)
            if attempt == 0:
                self.sleeper(min(self.poll_interval, 0.2))
        raise BraveError(f"Failed to activate WhatsApp tab (window={wid}, tab={tid}): {last_err}")

    def _verify_bind_target(self, wid, tid) -> None:
        """Ensure OpenCLI bind (active tab of last-focused window) targets us."""
        last = None
        for attempt in range(2):
            try:
                tab = self._get_last_focused_active_tab()
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                last = f"last-focused tab query failed: {e}"
                tab = None
            if tab:
                same_tab = tab.get("id") == tid
                same_win = wid is None or tab.get("windowId") == wid
                if same_tab or (same_win and self._is_whatsapp_tab(tab)):
                    return
                last = f"bind would target tab {tab.get('id')} in window {tab.get('windowId')} (host={self._safe_host(self._tab_url(tab))}), expected WhatsApp tab {tid} in window {wid}"
            elif tab is None and last is None:
                last = "no active tab found in last-focused window"
            if attempt == 0:
                if wid is not None:
                    try:
                        self._chrome_call("windows.update", [wid, {"focused": True}])
                    except Exception as e:
                        get_logger().debug("swallowed exception: %s", type(e).__name__)
                        pass
                try:
                    self._chrome_call("tabs.update", [tid, {"active": True}])
                except Exception as e:
                    get_logger().debug("swallowed exception: %s", type(e).__name__)
                    pass
                self.sleeper(min(self.poll_interval, 0.2))
        raise BraveError(f"OpenCLI bind would select the wrong tab (window={wid}, tab={tid}): {last}. Focus the WhatsApp Web window/tab in Brave and retry ensure.")

    def _verify_binding(self, target_url: Optional[str], target_wid: Optional[Any] = None) -> dict:
        last = None
        attempts = 3
        for attempt in range(attempts):
            try:
                binding = self.get_binding()
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                last = f"session list failed: {e}"
                binding = None
            if binding:
                url = binding.get("url") or ""
                if self._is_whatsapp_url(url):
                    bw = binding.get("window_id")
                    if target_wid is None or bw is None or bw == target_wid:
                        return binding
                    last = f"session '{self.session}' bound to window {bw} (host={self._safe_host(url)}), expected window {target_wid}"
                else:
                    last = f"session '{self.session}' bound to non-WhatsApp URL: host={self._safe_host(url)}"
            elif binding is None and last is None:
                last = f"session '{self.session}' not present after bind"
            if attempt < attempts - 1:
                self.sleeper(min(self.poll_interval, 0.2))
        raise BraveError(
            f"Session bind verification failed for '{self.session}': {last or 'no binding found'}. Ensure Brave is focused on the WhatsApp Web tab and the Browser Bridge extension is connected."  # noqa: E501
        )

    def ensure(self, window: Optional[Any] = None, new_window: bool = False) -> DiscoveryResult:
        if window is not None and new_window:
            raise BraveError("--window and --new-window are mutually exclusive.")
        res = DiscoveryResult(session=self.session)
        running = self.process_check()
        res.brave_was_running = running
        if not running:
            self.launcher()
            res.brave_launched = True
            self.sleeper(1.0)
        self._wake_bridge()

        windows, all_tabs = self.scan_windows_and_tabs()
        res.windows_scanned = len(windows)
        res.tabs_scanned = len(all_tabs)

        wa_tabs = [t for t in all_tabs if self._is_whatsapp_tab(t)]
        res.whatsapp_tabs_found = len(wa_tabs)

        if new_window:
            # Explicit user choice: always a fresh window with WhatsApp Web,
            # even if WhatsApp tabs already exist elsewhere. Nothing is closed.
            res.selection_mode = "new_window"
            chosen = self._create_whatsapp_window({w.get("id") for w in windows})
            res.created_new_window = True
            res.created_new_tab = True
        elif window is not None:
            # Explicit user choice: operate only in the requested window.
            res.selection_mode = "window"
            res.requested_window = window
            win = self._resolve_window(window, windows)
            wid = win.get("id")
            wa_in_window = [t for t in all_tabs if t.get("windowId") == wid and self._is_whatsapp_tab(t)]
            res.whatsapp_tabs_found = len(wa_in_window)
            if wa_in_window:
                chosen = self._select_whatsapp_tab(wa_in_window, all_tabs)
                res.reused_existing = True
            else:
                chosen = self._create_whatsapp_tab(wid)
                res.created_new_tab = True
        elif wa_tabs:
            chosen = self._select_whatsapp_tab(wa_tabs, all_tabs)
            res.reused_existing = True
        else:
            # Default: one tab in a sensible existing window; never a new window.
            target_wid = self._default_target_window_id(windows)
            chosen = self._create_whatsapp_tab(target_wid)
            res.created_new_tab = True

        wid = chosen.get("windowId") if chosen.get("windowId") is not None else chosen.get("_windowId")
        tid = chosen.get("id")
        url = chosen.get("url")
        title = chosen.get("title")
        if tid is None:
            raise BraveError("No Brave tab id for the WhatsApp target; refusing page operations.")
        if not self._is_whatsapp_url(url or ""):
            if not self._is_whatsapp_tab(chosen):
                raise BraveError(f"Target is not WhatsApp Web origin; refusing page operations (tab={tid}, host={self._safe_host(url)}).")
            # Reused tab still navigating (only pendingUrl matched): wait for
            # the committed WhatsApp URL before binding.
            chosen = self._wait_for_whatsapp_tab(tid, wid)
            wid = chosen.get("windowId", wid)
            tid = chosen.get("id", tid)
            url = chosen.get("url")
            title = chosen.get("title")

        # Handle stale/wrong binding before touching focus/bind state.
        pre_binding = None
        try:
            pre_binding = self.get_binding()
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            pre_binding = None
        if pre_binding:
            wrong = not self._is_whatsapp_url(pre_binding.get("url") or "") or (wid is not None and pre_binding.get("window_id") is not None and pre_binding.get("window_id") != wid)
            if wrong:
                self.unbind()
                pre_binding = None
                res.extra["unbound_stale_session"] = True

        # Focus window (best effort) + activate tab (hard requirement).
        win_focused = self._activate_tab(wid, tid)
        res.extra["window_focused"] = win_focused

        # Bind only if not already correctly bound; verify bound URL either way.
        if pre_binding is None:
            # OpenCLI bind uses the active tab of Chrome's last-focused window.
            self._verify_bind_target(wid, tid)
            try:
                self.backend.browser_cmd("bind", session=self.session)
            except Exception as e:
                get_logger().debug("swallowed exception: %s", type(e).__name__)
                raise BraveError(f"Failed to bind session '{self.session}' to WhatsApp tab: {e}") from e
        binding = self._verify_binding(url, wid)
        bound_url = binding.get("url")
        res.bound_url = bound_url
        res.bound_verified = True

        # Refresh authoritative target fields (prefer live values).
        res.target_window_id = binding.get("window_id") if binding.get("window_id") is not None else wid
        res.target_tab_id = tid
        res.target_title = binding.get("title") or title
        res.target_url = bound_url or url
        self._bound_url = res.target_url

        if not self._is_whatsapp_url(res.target_url or ""):
            raise BraveError(f"Bound target is not WhatsApp Web origin: {self._safe_host(res.target_url)}")
        return res

    def validate_origin(self, url: str):
        if not self._is_whatsapp_url(url):
            raise BraveError(f"Invalid origin: {self._safe_host(url)}; expected https://web.whatsapp.com/")

    def page_op(self, *args, **kwargs):
        url = kwargs.pop("url", None)
        self._guard_origin(url)
        return self.backend.browser_cmd(*args, session=self.session)

    # ---- page-backend facade methods used by DOM adapters --------------
    def _guard_origin(self, url: Optional[str] = None):
        origin = url if url is not None else self._bound_url
        # Audited read-only probe exception for `status`: when `_probe_mode` is
        # explicitly enabled, validate against the live binding URL (via
        # get_binding()/is_whatsapp_url) instead of requiring _bound_url. This is
        # safe: only reads DOM state, never mutates tabs/session, and degrades
        # gracefully (status captures the error). All other page ops are
        # fail-closed.
        if getattr(self, "_probe_mode", False):
            if origin is None:
                try:
                    binding = self.get_binding()
                except Exception as e:
                    get_logger().debug("swallowed exception: %s", type(e).__name__)
                    binding = None
                origin = (binding or {}).get("url") if isinstance(binding, dict) else None
            if not self._is_whatsapp_url(origin or ""):
                raise PreconditionError(f"Page probe refused: binding is not a verified WhatsApp origin (host={self._safe_host(origin)}).")
            return
        if origin is None or not self._is_whatsapp_url(origin):
            raise PreconditionError(f"Page operation refused: no verified WhatsApp origin (host={self._safe_host(origin)}). Run `ensure` first.")
        self.validate_origin(origin)

    def evaluate(self, js: str, url: Optional[str] = None):
        return self.page_op("eval", js, url=url)

    def click(self, selector: str, url: Optional[str] = None):
        return self.page_op("click", selector, url=url)

    def fill(self, selector: str, value: str, url: Optional[str] = None):
        return self.page_op("fill", selector, value, url=url)

    def type_text(self, text: str, url: Optional[str] = None):
        return self.page_op("type", text, url=url)

    def keys(self, keys: str, url: Optional[str] = None):
        return self.page_op("keys", keys, url=url)

    def wait(
        self,
        selector: Optional[str] = None,
        *,
        seconds: Optional[float] = None,
        timeout_ms: Optional[int] = None,
        url: Optional[str] = None,
    ):
        if selector:
            args = ["wait", "selector", selector]
        else:
            secs = self.default_wait_seconds if seconds is None else seconds
            args = ["wait", "time", str(secs)]
        if timeout_ms is not None:
            args += ["--timeout", str(timeout_ms)]
        return self.page_op(*args, url=url)
