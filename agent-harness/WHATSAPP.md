# WHATSAPP.md

## App/domain
WhatsApp Web (https://web.whatsapp.com) is a browser-based client of WhatsApp. DOM-driven; no official API in MVP.

## UI structure
Chat list (left pane), conversation (right pane), search box, message input. Selectors in `core/selectors.py`.

Current DOM facts used by the adapters (all structural, language independent):
- Chat rows are `#pane-side [role="row"][data-testid^="list-item-"]`; real entries contain `[data-testid="cell-frame-container"]`. The archived-chats entry lives under `[data-testid*="archived"]` and is not a list-item row, so it is never treated as a chat.
- Global search input is the real `<input role="textbox">` inside `[data-testid="chat-list-search-container"]` (its placeholder/aria label is localized). Typing there makes WhatsApp render grouped results in `#pane-side [data-testid="chat-list"]`: chat/contact rows use `cell-frame-container` (chats carry `chat-list-timestamp`, contacts do not), message rows contain `[data-testid^="chatlist-message-"]` with the conversation name in `cell-frame-title`, time in `cell-frame-primary-detail` and the preview in `last-msg-status`; matches are wrapped in `[data-testid="text-highlight"]`. An empty result set renders `[data-testid="search-no-chats-or-contacts-container"]`.
- In-chat search is a right drawer: `[data-testid="drawer-right"] input[role="textbox"]`, opened from a conversation-header button that currently has no `data-testid` (accessible label "Search"/"Buscar"). Results render in `[data-testid="chat-search-message-list"]` as `[role="listitem"]` rows with `cell-frame-primary-detail` (time) and `last-msg-status` (matched text); no matches render `[data-testid="search-no-messages-container"]`. Escape (or the drawer close button) closes it.
- The active conversation is identified by `header [data-testid="conversation-info-header-chat-title"]` (plus `-chat-title-name`).
- Message bubbles are `[data-testid="msg-container"]` inside `[data-testid^="conv-msg-"]` rows. Direction is derived from the bubble wrapper's computed `align-items` (`flow-start` = incoming, `flow-end` = outgoing), with `tail-in`/`tail-out` and message-id prefix fallbacks. Sender/time metadata is in `[data-pre-plain-text]` (`[11:19, 12/15/2026] Sender: `) and `[data-testid="msg-meta"]`.
- Quoted replies (`[data-testid="quoted-message"]`) and link previews (`link-preview-title`, `url-element`) are excluded from the message text.

## Command mapping
- status -> Brave process + OpenCLI bridge + all-window/tab discovery + session binding state (read-only, no mutations). Note: `status.target` is always `null` in one-shot invocations; it is only populated after `ensure` within the same process.
- windows -> read-only Brave window listing (index, window id, focus flags, tab/WhatsApp counts, active tab) for choosing a target
- ensure [--window ID_OR_INDEX] [--new-window] -> window/tab scan + reuse/create + stale-binding cleanup + focus/activate + bind + bound-URL verification + origin validation + UI-state polling
- chats -> chat list extraction
- read -> open chat + message extraction
- search -> global or in-chat search
- clear-search -> clear/close global search input and any in-chat drawer search (no results)
- send/reply -> type + send (confirm gated)

## State/edge cases
- Multiple windows/tabs: scan all; deterministic selection by active/lastAccessed.
- No WhatsApp tab: create one (only in ensure), in the last-focused/first existing window; never a new window unless `--new-window`.
- `--window` targets one window only (exact id first, then 0-based index from `windows`); `--new-window` always creates a window+tab; both are mutually exclusive and override reuse elsewhere.
- Newly created/navigating tabs may only have Chrome `pendingUrl`; host matching uses `url` or `pendingUrl`, but binding waits for a committed web.whatsapp.com URL.
- Logged out/QR, loading splash and unknown UI states are distinguished; `ensure` polls transient states up to `poll_timeout`, then raises an actionable error including state and URL host.
- Bridge wake-up retries.

## Exit codes
- 1 — unexpected error (WhatsAppError)
- 2 — precondition not met (PreconditionError)
- 3 — action refused (ActionRefusedError, e.g. missing --confirm)

## Security guardrails
- Origin validation (web.whatsapp.com only).
- --confirm required for send/reply; preview otherwise.
- No generic browser control; no media support.

## Design decisions
- Reuse existing tab to avoid duplicates and mutations; explicit window choice deliberately overrides reuse.
- Window selection uses `windows.create`/`tabs.create` with `windowId` (verified available through `opencli browser chrome describe`); ensure never removes windows or tabs.
- UI state probing returns structural flags only (never page text) and `ensure` waits for `ready` instead of treating the first loading/redirect frame as an error.
- Page facade (`BraveManager`): evaluate/click/fill/type_text/keys/wait bound to session; wait uses OpenCLI `wait selector <sel>` / `wait time <sec>`.
- Chat switching uses a real CDP click on the target `list-item-*` row (JS `.click()` does not switch WhatsApp chats) and then polls the conversation header until it matches the requested chat; mismatch raises an actionable `PreconditionError` instead of returning another chat's messages.
- Chat-list and message normalization run in Python over raw structural facts collected in the page, so they are unit-testable without a browser and do not depend on English labels.
- Search drives WhatsApp's own search UI (sidebar input, or in-chat drawer after `open_chat` verifies the target). Queries are entered via per-unit humanized typing through page input commands by default (newlines via `Shift+Enter`; instant `fill` cleanup), with an instant `fill` fallback on typing failure; input is never interpolated into JS. Results are parsed structurally: chats/contacts from `cell-frame-container` rows (timestamp => chat, no timestamp => contact), global message hits from `chatlist-message-*` rows, in-chat hits from `chat-search-message-list` list items. `--limit` applies to parsed items; `chat` is always the conversation name for message hits. The sidebar input is cleared (verified empty) and the in-chat drawer closed (verified) afterwards. A result list identical to the pre-search sidebar with no highlights/messages/no-results is treated as a stuck search (bounded timeout + actionable error) rather than returned as hits.
- `opencli browser bind` targets the active tab of Chrome's last-focused window; ensure activates the WhatsApp tab, requests window focus (best-effort on compositors that do not reflect it), and verifies that bind would select that tab before binding, then verifies the bound URL.
- uv-based install, no global/system pip.
- Read-only e2e; sends only manual.

## Dependencies
Brave, OpenCLI 2.1.0, Browser Bridge ext, Node, Python, uv, click.
## Auto-search fallback / search --keep / clear-search
See SKILL.md.

## Diagnostics
- `CLI_ANYTHING_WHATSAPP_DEBUG=1` enables diagnostic logging to stderr (off by default); no sensitive data.

## T9 decision
- `brave.py` not split now (~700 lines; page facade ~62 methods, shared mutable state `_bound_url`/attrs used by tests); revisit if >~900 lines or a feature touches discovery separately. Logical sections: imports/constants, BraveError, BraveManager init/process, origin validation, page facade (evaluate/click/fill/type_text/keys/wait), discovery/bind, wake_bridge, unbind.
