# cli-anything-whatsapp

CLI harness for WhatsApp Web via Brave (stable/beta/dev/nightly) + OpenCLI 2.1.0.

## Architecture
CLI-Anything harness -> Python service (`core/service.py`) -> Brave/OpenCLI backend (`utils/opencli_backend.py`, `core/brave.py`) + WhatsApp DOM adapter (`core/*.py`).

## Requirements
- Brave (stable/beta/dev/nightly) running, with Browser Bridge extension installed in that channel's profile and logged into web.whatsapp.com
- OpenCLI 2.1.0 + Browser Bridge extension 1.0.28
- Node.js >=20.18.1, Python 3.10+, `click>=8.1,<9.0`
- uv (install/dev only; not runtime)

## Install (uv)
```
cd agent-harness
uv pip install -e .
# or: uv tool install .
```
Ensure `cli-anything-whatsapp` on PATH (uv tool bin dir).

## Quick start
```
cli-anything-whatsapp --json status
cli-anything-whatsapp --json ensure
cli-anything-whatsapp --json chats --limit 5
cli-anything-whatsapp --json read "Alice" --limit 10
cli-anything-whatsapp --json search "hello" --chat "Alice"
```
REPL: run with no subcommand.

## Command reference
- `status` — read-only preflight JSON: brave_running, bridge_ok, whatsapp_tabs, whatsapp_tab_windows, windows_scanned, tabs_scanned, bound_session, bound_url, target, ui_state (plus scan_error/binding_error if applicable). Counts WhatsApp tabs by committed URL or Chrome `pendingUrl`, so a tab that is still opening is not reported as zero. Never launches Brave or mutates tabs/sessions.
- `windows` — read-only Brave window listing to choose where WhatsApp should live. Each row: `index` (0-based), `window_id`, `focused`, `last_focused`, `type`, `tab_count`, `whatsapp_tabs`, `active_tab_id`, `active_tab_title`, `active_tab_url`. Use `--json` for machine output.
- `ensure [--window ID_OR_INDEX] [--new-window]` — scan ALL windows/tabs, reuse existing WhatsApp tab if present (reused_existing=true, created_new_tab=false); create exactly one new tab only if zero matches; unbind stale/wrong binding, focus/activate chosen tab, bind session and verify bound URL is web.whatsapp.com; returns windows_scanned, tabs_scanned, whatsapp_tabs_found, selection_mode, created_new_window, target_* and bound_url/bound_verified. Window focus is best-effort (e.g. KDE Wayland may not reflect `focused=true`; reported as `extra.window_focused`); the target tab must be active and the bind target (active tab of Chrome's last-focused window) is verified before binding. After binding it polls the WhatsApp UI through transient loading/redirect states (bounded by `poll_timeout`) and only then reports `ui_state` (`ready`, or an actionable QR/login/unknown error). Raises a BraveError if activation or bind verification fails.
  - `--window ID_OR_INDEX` operates only in that Brave window: reuses its WhatsApp tab if present, otherwise opens a WhatsApp tab there (even if WhatsApp exists in another window). The argument is matched as an exact window id first; otherwise it is the 0-based index printed by `windows`. Invalid values list the available windows/indexes.
  - `--new-window` always creates a new Brave window containing WhatsApp Web (even if WhatsApp tabs exist elsewhere), then activates/binds/verifies it. It never closes any window.
  - `--window` and `--new-window` are mutually exclusive. Plain `ensure` keeps the default: reuse WhatsApp anywhere, else open one tab in the last-focused/first existing window (never a new window).
- `chats [--unread] [--limit N]` — real conversation rows only; the archived-chats entry and section headers are excluded structurally, and `--limit`/`--unread` apply to actual chats. Each row has `index`, `name`, `last_message`, `unread`.
- `read CHAT [--limit N]` — opens CHAT (verified against the conversation header) and returns messages with `direction` (`in`/`out`), `sender`, `timestamp` (time, e.g. `11:19`) and `text` (link/media/system content is kept in `text`; media without caption is `[media]`, non-message rows are `[system]`). Raises instead of returning another chat's messages if CHAT cannot be opened or verified.
- `search QUERY [--chat CHAT] [--limit N] [--keep]` — searches through WhatsApp's own search UI, never by filtering a locally read chat list. `--keep` leaves query/results visible (global) or drawer open (scoped); default clears/closes. Without `--chat` it types QUERY into the sidebar search box (matching chats, contacts and messages as WhatsApp renders them); with `--chat` it first opens/verifies CHAT, then types QUERY into the in-chat search drawer. Each item is `{chat, snippet, type}` where `type` is `chat`, `message` or `contact` (message items also carry `timestamp`, and in-chat items may carry `sender`). For message results `chat` is the conversation name and `snippet` is the matched message preview. `--limit` applies to the parsed result list (WhatsApp decides matching and may virtualize long result lists). The sidebar input is cleared after a global search and the drawer is closed after an in-chat search; a search UI that cannot be opened/cleared raises an actionable error instead of returning wrong-chat or unfiltered results.
- `send CHAT MESSAGE [--confirm]` — without --confirm prints preview only; with --confirm sends.
- `reply CHAT MESSAGE [--confirm]` — alias of send.
- `clear-search [--json]` — clears sidebar search input and closes in-chat drawer; idempotent; preserves conversation/composer.

## Behavior
- Scans all windows and all tabs before opening a new tab; reuses any existing web.whatsapp.com tab even in non-active window. Tabs are matched by host (any path/query/trailing slash) and by `pendingUrl` while navigating.
- Explicit window choice (`--window`, `--new-window`) wins over reuse elsewhere; nothing is ever closed by `ensure`.
- UI state detection distinguishes ready, login/QR, loading and unknown; transient loading/redirect states are polled for a bounded timeout instead of failing on the first probe.
- Page operations run through the BraveManager facade bound to the verified WhatsApp session; OpenCLIBackend is transport-only.
- Chat rows are ARIA `list-item-*` rows; archived/section entries are excluded by structure (never by UI language). Chat opening uses a real click on the row and verifies the conversation header before reading/sending.
- Search uses WhatsApp's real search UI: the sidebar `<input role="textbox">` inside `[data-testid="chat-list-search-container"]` for global search, and the conversation-header search button (matched by accessible label, EN/ES fallback) plus the `[data-testid="drawer-right"]` input for in-chat search. Queries are entered with the page input commands (never interpolated into JS), results are polled from WhatsApp's rendered rows (`cell-frame-container` chats/contacts, `chatlist-message-*` message rows, `chat-search-message-list` in-chat rows), and the UI is cleared/closed afterwards.
- A global search only counts as applied when WhatsApp renders match highlights / message rows / a no-results container; an unfiltered or stuck result list is never returned as search hits (it times out with an actionable error).
- Message direction comes from bubble alignment (`flow-start`/`flow-end`) with `tail-in`/`tail-out` and message-id fallbacks; sender/timestamp come from `data-pre-plain-text` (`[time, date] Sender: `) and `msg-meta`; quoted-message text and link-preview titles are not merged into the message text.
- Only acts on https://web.whatsapp.com origin.
- send/reply require --confirm; preview otherwise.

## Security/privacy
Unofficial WhatsApp Web automation. Read-only by default. No messages sent without --confirm. Do not log/store private chat content. Risk of account restrictions. 0 risk is not guaranteed.

## Humanized typing
Active by default. Humanizes message bodies and search/open_chat queries: base 25-90 ms per typing unit (grapheme cluster), extra 30-120 ms for spaces and 80-220 ms for punctuation, occasional 120-300 ms micro-pauses (~5%), plus a final 100-400 ms pause before Enter; duration scales with length. Newlines are typed as real Shift+Enter line breaks, emoji/ZWJ/flags as single clusters, tabs as their own unit; cleanup operations are instant. If humanized typing fails mid-way, a visible WARNING is printed to stderr (exception type only, never text/content), the target is cleared with an instant `fill("")` and the full text is inserted instantly as a one-off degradation; if clearing or insertion fails the command errors instead of sending duplicated/corrupt text. Disable via global flag `--no-humanize` before the subcommand or `CLI_ANYTHING_WHATSAPP_HUMANIZE` set to `0`/`false`/`no`/`off`. Precedence: flag > env > default. Reduces behavioral signals but does not eliminate ban risk.

## Troubleshooting
- Extension wake-up: first call may retry; bridge unavailable -> ensure extension installed/connected.
- Brave not running: harness may launch; ensure logged in.
- QR/logout: scan QR in Brave.
- `ensure` says WhatsApp is loading: the tab is still starting; retry in a moment. If it persists, check the tab in Brave.
- Wrong Brave window targeted: run `windows` and pass `ensure --window <id>` (exact id preferred) or `ensure --new-window`.
- opencli not found/non-interactive fnm PATH: add fnm to PATH.
- Selectors/UI changes: DOM-based; may need updates.
- WhatsApp Desktop on 9222 irrelevant (uses Brave).

## Limitations
DOM-based; media/attachments/audio not supported in MVP; no generic browser control. Search results are whatever WhatsApp's UI renders (virtualized lists may not expose every match) and the WhatsApp search index can occasionally get stuck (an actionable timeout is raised; reloading the WhatsApp Web tab recovers it).

## Development/Tests
Tests live under `tests/` plus `cli_anything/whatsapp/tests/`. Run unit suite:
```
uv run --with click --with pytest pytest tests/ -q --ignore=tests/test_full_e2e.py
```
Expected: all unit tests pass (suite 235 tests, excluding opt-in E2E). Opt-in read-only E2E:
```
CLI_ANYTHING_WHATSAPP_E2E=1 uv run --with click --with pytest pytest tests/test_full_e2e.py -q
```
See `tests/TEST.md`. No real private data or sends in tests.

## Troubleshooting (addendum)
- Stuck search spinner: command times out with actionable error; reload WhatsApp Web tab and retry; `clear-search` if UI left dirty.
## Auto-search fallback / search --keep / clear-search
Chats not in rendered recents are opened via real WhatsApp sidebar search. `search --keep` leaves query/results; `clear-search` clears/closes.
