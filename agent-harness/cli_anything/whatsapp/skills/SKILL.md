---
name: cli-anything-whatsapp
description: CLI harness for WhatsApp Web via Brave/OpenCLI; read chats, search, send with confirmation.
---

# cli-anything-whatsapp

## When to use
Use when user wants to interact with WhatsApp Web (chats, read, search, send) via CLI.

## Preconditions
- Brave (stable/beta/dev/nightly) running, with Browser Bridge extension installed in that channel's profile and logged into web.whatsapp.com
- OpenCLI 2.1.0 + Browser Bridge extension connected
- CLI installed (`cli-anything-whatsapp` on PATH)

## Ensure first
Run `ensure` before other commands to bind session and reuse existing tab. It waits through transient WhatsApp loading states before reporting `ui_state`.

## Command decision table
| Task | Command |
|---|---|
| Preflight | `--json status` |
| List Brave windows | `--json windows` |
| Bind session | `--json ensure` |
| Target a window | `--json ensure --window ID_OR_INDEX` |
| New window + WhatsApp | `--json ensure --new-window` |
| List chats | `--json chats [--unread] [--limit N]` |
| Read messages | `--json read CHAT [--limit N]` |
| Search | `--json search QUERY [--chat CHAT] [--limit N] [--keep]` |
| Clear search | `--json clear-search` |
| Send (preview) | `send CHAT MSG` |
| Send (execute) | `send CHAT MSG --confirm` |
| Reply | `reply CHAT MSG [--confirm]` |

## JSON usage
Add `--json` before the subcommand for structured output; parse `data` field.

`windows` returns `{index, window_id, focused, last_focused, type, tab_count, whatsapp_tabs, active_tab_id, active_tab_title, active_tab_url}` per Brave window. `ensure --window` takes an exact window id (preferred) or the 0-based index from `windows`; `--new-window` always opens a new Brave window with WhatsApp Web. They are mutually exclusive. Plain `ensure` reuses WhatsApp anywhere, else opens one tab in an existing window.

`chats` returns real conversation rows only (`index`, `name`, `last_message`, `unread`) — the archived-chats entry and section headers are excluded structurally, and limits/unread filters apply to real chats.

`read CHAT` opens CHAT with a real click and verifies the conversation header before reading; if CHAT cannot be opened it errors instead of returning another chat's messages. Each message is `{direction: "in"|"out", sender, timestamp, text}`; media without caption is `[media]`, non-message rows are `[system]`.

`search QUERY [--chat CHAT] [--limit N] [--keep]` uses WhatsApp's real search UI (never local substring filtering). Global search types into the sidebar search box and returns `{chat, snippet, type}` with `type` `chat`, `message` or `contact` (message hits include `timestamp` and set `chat` to the conversation name). With `--chat`, it opens/verifies CHAT, uses the in-chat search drawer, and returns `type: "message"` items whose `chat` is CHAT (optional `sender`/`timestamp`). `--limit` applies to parsed results; WhatsApp controls matching and may virtualize long lists. The input is cleared / drawer closed after each search; if the search UI cannot be opened or cleared the command errors instead of returning unfiltered or wrong-chat results.

## Confirmation policy
send/reply require `--confirm`; otherwise preview only. Never send without explicit user consent.

## Scope/security
Only web.whatsapp.com origin. Read-only by default. No media/attachments/audio. Unofficial automation risk (0 risk not guaranteed). Humanized typing is ON by default: base 25-90ms per typing unit (grapheme cluster), extra 30-120ms for spaces and 80-220ms for punctuation, occasional 120-300ms micro-pauses (~5%), plus a final 100-400ms pause before Enter; scales with length. Newlines use real Shift+Enter, emoji/ZWJ/flags are single clusters, tabs their own unit; instant for cleanup. If humanized typing fails mid-way, a visible stderr WARNING (exception type only, no content) is printed, the target is cleared with `fill("")` and full text inserted instantly (one-off degradation; if clearing/inserting fails the command errors). Disable with global `--no-humanize` before subcommand or `CLI_ANYTHING_WHATSAPP_HUMANIZE` set to `0`/`false`/`no`/`off` (flag > env > default). Reduces behavioral signals but does not eliminate ban risk.

## Troubleshooting
- Bridge unavailable: retry; check extension.
- No tab: ensure creates one (only ensure).
- Stale/wrong bound session: ensure unbinds, focuses WhatsApp tab, rebinds and verifies bound URL.
- Window focus flag not reflected (KDE Wayland): non-fatal; ensure verifies tab active + bind target + bound URL.
- Wrong window: run `windows`, then `ensure --window <id>`; use `ensure --new-window` for a fresh window.
- `ensure` reports loading/unknown UI state: it already waited; retry shortly or check the WhatsApp tab (QR/login needs a scan).
- Selectors changed: update DOM adapter.
- opencli not found: fix PATH (fnm).

## Limitations
DOM-based; no media support; no generic browser control.
## Auto-search fallback for chats not in recents
`open_chat` first checks rendered recent sidebar; if absent, uses real WhatsApp global sidebar search, picks exact/best chat/contact match (ignores message results), CDP-clicks result row, verifies header, clears sidebar search, leaves conversation open. Zero/ambiguous/verify failures raise actionable errors.

## search --keep / clear-search
`search --keep` leaves global sidebar query/results visible (scoped leaves in-chat drawer open). Default clears/closes and returns results. `clear-search [--json]` clears sidebar input and closes drawer (idempotent), preserves conversation/composer.
