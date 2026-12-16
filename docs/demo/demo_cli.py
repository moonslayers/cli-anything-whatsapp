#!/usr/bin/env python3
"""Demo wrapper for cli-anything-whatsapp.

Runs the real Click CLI (same flags, output formatting, JSON envelope and exit
codes) against a small in-memory fake service with fictional data. No Brave,
WhatsApp Web or private chat content is touched. Used only to record
docs/demo.gif with VHS.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agent-harness"))

from cli_anything.whatsapp import whatsapp_cli  # noqa: E402
from cli_anything.whatsapp.utils.errors import PreconditionError  # noqa: E402

_CHATS = [
    {"index": 0, "name": "Alice", "last_message": "Perfect, see you there!", "unread": 0},
    {"index": 1, "name": "DevOps Alerts", "last_message": "deploy #4821 finished", "unread": 2},
    {"index": 2, "name": "Design Team", "last_message": "[media]", "unread": 0},
    {"index": 3, "name": "Mom", "last_message": "Call me when you can", "unread": 1},
]

_MESSAGES = {
    "alice": [
        {"direction": "in", "sender": "Alice", "timestamp": "11:12", "text": "Are we still on for lunch?"},
        {"direction": "out", "sender": "Jordan", "timestamp": "11:15", "text": "Yes! 13:00 at the usual place?"},
        {"direction": "in", "sender": "Alice", "timestamp": "11:16", "text": "Perfect, see you there!"},
        {"direction": "in", "sender": "Alice", "timestamp": "11:17", "text": "[media] menu.jpg"},
    ],
}

_SEARCH_RESULTS = {
    ("deploy", None): [
        {"chat": "DevOps Alerts", "snippet": "deploy #4821 finished in 2m 14s", "type": "message", "timestamp": "09:42"},
        {"chat": "DevOps Alerts", "snippet": "deploy #4821 finished", "type": "chat"},
        {"chat": "Deploy Notes", "snippet": "Runbook and rollback checklist", "type": "chat"},
    ],
    ("deploy", "devops alerts"): [
        {"chat": "DevOps Alerts", "snippet": "deploy #4821 finished in 2m 14s", "type": "message", "timestamp": "09:42", "sender": "CI Bot"},
        {"chat": "DevOps Alerts", "snippet": "deploy #4820 rolled back", "type": "message", "timestamp": "08:10", "sender": "CI Bot"},
    ],
}


class FakeService:
    def status(self):
        return {
            "brave_running": True,
            "bridge_ok": True,
            "whatsapp_tabs": 1,
            "whatsapp_tab_windows": [101],
            "windows_scanned": 2,
            "tabs_scanned": 5,
            "bound_session": False,
            "bound_url": None,
            "target": None,
            "ui_state": None,
        }

    def windows(self):
        return [
            {
                "index": 0,
                "window_id": 101,
                "focused": True,
                "last_focused": True,
                "type": "normal",
                "tab_count": 3,
                "whatsapp_tabs": 1,
                "active_tab_id": 11,
                "active_tab_title": "WhatsApp",
                "active_tab_url": "https://web.whatsapp.com/",
            },
            {
                "index": 1,
                "window_id": 102,
                "focused": False,
                "last_focused": False,
                "type": "normal",
                "tab_count": 2,
                "whatsapp_tabs": 0,
                "active_tab_id": 21,
                "active_tab_title": "Docs",
                "active_tab_url": "https://example.com/",
            },
        ]

    def ensure(self, window=None, new_window=False):
        if window is not None and new_window:
            raise PreconditionError("--window and --new-window are mutually exclusive.")
        return {
            "brave_was_running": True,
            "brave_launched": False,
            "windows_scanned": 2,
            "tabs_scanned": 5,
            "whatsapp_tabs_found": 1,
            "reused_existing": True,
            "created_new_tab": False,
            "created_new_window": False,
            "selection_mode": "new_window" if new_window else ("window" if window is not None else "default"),
            "requested_window": window,
            "target_window_id": 101,
            "target_tab_id": 11,
            "target_title": "WhatsApp",
            "target_url": "https://web.whatsapp.com/",
            "session": "whatsapp",
            "bound_url": "https://web.whatsapp.com/",
            "bound_verified": True,
            "extra": {"window_focused": True},
            "ui_state": "ready",
        }

    def chats(self, unread=False, limit=50):
        rows = [c for c in _CHATS if (c["unread"] > 0 or not unread)]
        return rows[: max(0, limit)]

    def read(self, chat, limit=20):
        key = (chat or "").strip().casefold()
        if key not in _MESSAGES:
            raise PreconditionError(f"Chat '{chat}' not found in visible chats.")
        return _MESSAGES[key][-limit:]

    def search(self, query, chat=None, limit=None, keep=False):
        key = (query.strip().casefold(), chat.strip().casefold() if chat else None)
        if key not in _SEARCH_RESULTS and chat:
            key = (query.strip().casefold(), None)
        rows = list(_SEARCH_RESULTS.get(key, []))
        if limit is not None:
            rows = rows[: max(0, limit)]
        return rows

    def clear_search(self):
        return {"cleared": True, "global_query": "", "drawer_open": False}

    def preview(self, chat, message):
        return {"sent": False, "confirmation_required": True, "chat": chat, "message": message}

    def send(self, chat, message, confirm=False):
        if not confirm:
            raise PreconditionError("Send requires --confirm. Preview only.")
        key = (chat or "").strip().casefold()
        if key not in _MESSAGES:
            raise PreconditionError(f"Chat '{chat}' not found in visible chats.")
        return {"sent": True, "chat": chat, "length": len(message)}


whatsapp_cli.get_service = lambda: FakeService()
whatsapp_cli.WhatsAppService = lambda *a, **k: FakeService()

if __name__ == "__main__":
    whatsapp_cli.main()
