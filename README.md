# cli-anything-whatsapp

CLI-Anything harness for WhatsApp Web in Brave via OpenCLI. Read chats, search, send/reply with confirmation. JSON output + REPL.

![cli-anything-whatsapp demo](docs/demo.gif)

> Demo recorded with fictional data through a fake service wrapper (`docs/demo/`); no real chats are shown.

## Overview
- Targets WhatsApp Web (`https://web.whatsapp.com`) in Brave (stable/beta/dev/nightly channels; one channel reused if running).
- Not generic Brave control; not WhatsApp Desktop/Firefox; unofficial automation (account risk).

## Features
- Window/tab discovery across all Brave windows; `ensure` launch/reuse/create; `--window <id|index>`; `--new-window`.
- Real WhatsApp UI search global/in-chat; `--keep`/`clear-search`; auto-search fallback for chats absent from recents.
- Read messages: direction/sender/timestamp/text + media/system placeholders.
- chats/unread; send/reply with `--confirm` guard; JSON output; REPL; UI-state polling/bind verification.

## Requirements
- Brave (stable/beta/dev/nightly) with Browser Bridge extension installed in that channel's profile and a logged-in WhatsApp Web session.
- OpenCLI 2.1.0 (`@jackwener/opencli`), Node.js >=20.18.1 (tested Node 26).
- OpenCLI Browser Bridge extension in Brave (tested v1.0.28).
- Python >=3.10 + `click>=8.1,<9.0`.
- `uv` for install/dev (not runtime).
- Tested: KDE/Linux on Wayland.
- Not required: Firefox, DOMShell, Playwright/Selenium, WhatsApp Desktop, MCP, CLI-Anything repo, uv at runtime, pytest for users.

## Installation
Local:
```
uv tool install --editable ./agent-harness
# or: cd agent-harness && uv pip install -e .
which cli-anything-whatsapp
```
Add `~/.local/bin` to PATH if needed.
Published (placeholder URL):
```
uv tool install git+https://github.com/moonslayers/cli-anything-whatsapp.git#subdirectory=agent-harness
# or pip install git+https://github.com/moonslayers/cli-anything-whatsapp.git#subdirectory=agent-harness
```

## One-time setup
Install OpenCLI + extension; log into WhatsApp Web; first call may retry extension wake-up; `opencli doctor` optional.

## Quick start
```
cli-anything-whatsapp --json status
cli-anything-whatsapp --json ensure
cli-anything-whatsapp --json chats --limit 5
cli-anything-whatsapp --json read "Alice" --limit 10
cli-anything-whatsapp --json search "hello" --chat "Alice"
```
REPL: `cli-anything-whatsapp`.

## Command reference
See `agent-harness/README.md` for full details. Summary:
- `status`, `windows`, `ensure [--window ID_OR_INDEX] [--new-window]`, `chats [--unread] [--limit N]`, `read CHAT [--limit N]`, `search QUERY [--chat CHAT] [--limit N] [--keep]`, `send/reply CHAT MSG [--confirm]`, `clear-search`.

## Behavior/Invariants
Scans all windows/tabs before create; reuse default; explicit window semantics; bind verification/origin scope; real search UI; auto-search fallback exact/ambiguous; `--keep` vs clear; `clear-search` idempotent; UI polling; send confirm guard.

## Security/Privacy/Risks/Limitations
Unofficial automation/account risk; extension/OpenCLI permissions but harness scoped to WhatsApp; DOM selectors/UI changes; virtualized lists; stuck search spinner timeout/recovery; time-only timestamps; ambiguous group media sender; no media/attachments/audio.

## Troubleshooting
Extension wake-up; Brave launch/login; QR/logout; Wayland focused flag expected; stale binding; OpenCLI PATH; stuck spinner; chat not found/ambiguity; `clear-search`; port 9222 not used.

## Development/Testing
Tests under `agent-harness/tests/`. Unit:
```
cd agent-harness && uv run --with click --with pytest pytest tests/ -q --ignore=tests/test_full_e2e.py
```
(116 tests). E2E opt-in:
```
CLI_ANYTHING_WHATSAPP_E2E=1 uv run --with click --with pytest pytest tests/test_full_e2e.py -q
```
See `agent-harness/tests/TEST.md`.

## Project structure
```
whatsapp-cli/
  README.md
  agent-harness/
    README.md
    WHATSAPP.md
    setup.py
    cli_anything/whatsapp/...
    skills/cli-anything-whatsapp/SKILL.md
    tests/
```