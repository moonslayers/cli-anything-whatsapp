"""Service layer orchestrating Brave/OpenCLI backend + WhatsApp DOM adapter."""

from dataclasses import asdict, is_dataclass
from typing import Optional

from ..utils.diag import get_logger
from ..utils.errors import ActionRefusedError, PreconditionError
from ..utils.opencli_backend import OpenCLIBackend
from . import actions, chat_list, messages, search
from .brave import BraveManager, DiscoveryResult


class WhatsAppService:
    """Wires OpenCLIBackend (transport) -> BraveManager (page facade + session).

    DOM adapters receive ``self.brave`` (page-capable facade), never the raw
    transport backend.
    """

    def __init__(self, backend: Optional[OpenCLIBackend] = None, brave: Optional[BraveManager] = None, humanize: Optional[bool] = None):
        self.backend = backend or OpenCLIBackend()
        self.brave = brave or BraveManager(self.backend)
        self.humanize = humanize
        self._bound = False
        self._discovery: Optional[DiscoveryResult] = None

    def _to_dict(self, obj):
        if is_dataclass(obj):
            return asdict(obj)
        if isinstance(obj, dict):
            return obj
        return obj

    def _wake_bridge(self):
        if not self.brave.wake_bridge():
            raise PreconditionError("OpenCLI bridge unavailable.")
        return True

    def status(self):
        """Read-only preflight: no Brave launch, no tab/session mutations."""
        try:
            brave_running = bool(self.brave.process_check())
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            brave_running = False
        bridge_ok = False
        try:
            self._wake_bridge()
            bridge_ok = True
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            bridge_ok = False

        windows = []
        tabs = []
        scan_error = None
        if brave_running and bridge_ok:
            try:
                windows, tabs = self.brave.scan_windows_and_tabs()
            except Exception as e:
                scan_error = str(e)
        wa_tabs = [t for t in tabs if self.brave.is_whatsapp_tab(t)]

        binding = None
        binding_error = None
        if bridge_ok:
            try:
                binding = self.brave.get_binding()
            except Exception as e:
                binding_error = str(e)
        bound_valid = bool(binding and self.brave.is_whatsapp_url(binding.get("url") or ""))

        ui_state = None
        if bound_valid:
            # Audited read-only probe: _probe_mode allows evaluate without a
            # prior ensure/_bound_url, validated against the live binding URL.
            self.brave._probe_mode = True
            try:
                ui_state = chat_list.probe_state(self.brave).get("state")
            except Exception as e:
                ui_state = f"error: {e}"
            finally:
                self.brave._probe_mode = False

        out = {
            "brave_running": brave_running,
            "bridge_ok": bridge_ok,
            "whatsapp_tabs": len(wa_tabs),
            "whatsapp_tab_windows": [t.get("windowId") for t in wa_tabs],
            "windows_scanned": len(windows),
            "tabs_scanned": len(tabs),
            "bound_session": bound_valid,
            "bound_url": (binding or {}).get("url"),
            "target": self._to_dict(self._discovery) if self._discovery else None,
            "ui_state": ui_state,
        }
        if scan_error:
            out["scan_error"] = scan_error
        if binding_error:
            out["binding_error"] = binding_error
        return out

    def windows(self):
        """Read-only Brave window listing (index, id, focus, tab counts)."""
        return self.brave.list_windows()

    def ensure(self, window=None, new_window=False):
        if window is not None and new_window:
            raise PreconditionError("--window and --new-window are mutually exclusive.")
        disc = self.brave.ensure(window=window, new_window=new_window)
        # Wait through transient loading/redirect states instead of failing on
        # the first DOM probe right after a tab is opened or reused.
        ui_state = chat_list.detect_state(
            self.brave,
            wait=True,
            timeout=self.brave.poll_timeout,
            interval=self.brave.poll_interval,
            sleeper=self.brave.sleeper,
        )
        self._discovery = disc
        self._bound = True
        out = self._to_dict(disc)
        out["ui_state"] = ui_state
        return out

    def _ensure_bound(self):
        if not self._bound:
            self.ensure()

    def _validate_limit(self, limit):
        if limit is not None and limit < 0:
            raise PreconditionError("--limit must be >= 0.")

    def chats(self, unread=False, limit=50):
        self._validate_limit(limit)
        self._ensure_bound()
        chats = chat_list.list_chats(self.brave, unread_only=unread, limit=limit)
        return chat_list.public_chats(chats)

    def read(self, chat, limit=20):
        self._validate_limit(limit)
        self._ensure_bound()
        opened = chat_list.open_chat(self.brave, chat, humanize=self.humanize, sleeper=self.brave.sleeper)
        return messages.read_messages(self.brave, limit=limit, chat_name=opened.get("chat") or chat)

    def search(self, query, chat=None, limit=None, keep=False):
        self._validate_limit(limit)
        self._ensure_bound()
        if chat:
            opened = chat_list.open_chat(self.brave, chat, humanize=self.humanize, sleeper=self.brave.sleeper)
            res = search.search_in_chat(
                self.brave,
                query,
                chat_name=opened.get("chat") or chat,
                keep=keep,
                sleeper=self.brave.sleeper,
                humanize=self.humanize,
            )
        else:
            res = search.search_global(self.brave, query, keep=keep, sleeper=self.brave.sleeper, humanize=self.humanize)
        if limit is not None:
            res = res[:limit]
        return res

    def clear_search(self):
        self._ensure_bound()
        return search.clear_search(self.brave, sleeper=self.brave.sleeper)

    def send(self, chat, message, confirm=False):
        if not confirm:
            raise ActionRefusedError("Send requires --confirm. Preview only.")
        self._ensure_bound()
        return actions.send_message(self.brave, chat, message, confirm=True, humanize=self.humanize)

    def preview(self, chat, message):
        return {"sent": False, "confirmation_required": True, "chat": chat, "message": message}
