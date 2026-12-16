# OpenCLI Bridge Contract

OpenCLI 2.1.0 + Browser Bridge extension + daemon. All browser control goes through `opencli browser chrome call <method> '<json-array-of-positional-args>'`, returning envelope `{ok,data,error}`.

Native API method shapes (args are JSON arrays of positional args):
- `windows.getAll '[{}]'`
- `tabs.query '[{"windowId":2}]'`
- `windows.update '[id,{"focused":true}]'`
- `tabs.update '[id,{"active":true}]'`
- `tabs.create '[{"url":"https://web.whatsapp.com/"}]'`
- `windows.create` for a new window

Session model: `bind --session <name>` selects the current active tab of `lastFocusedWindow`. Always verify bound URL after bind; unbind stale/wrong bindings. Scan ALL windows and all tabs before creating anything. A tab URL may live in `pendingUrl` while loading.

Discovery flow: enumerate windows/tabs, reuse matching WhatsApp Web tab, else create tab in chosen window (`--window <id|index>` reuses/creates there; `--new-window` uses `windows.create`). Never create duplicate tabs without scanning.

Wake-up: first call may need retry because daemon/bridge asleep. Brave process detection != bridge alive.

Path resolution: `opencli`/node may not be on PATH in non-interactive fnm shells; resolve binary location before invoking.

Port 9222 belongs to WhatsApp Desktop, unrelated to Brave/OpenCLI.
## Recent transport changes
- `OPENCLI_BIN` resolved on every call (not cached).
- fnm walk bounded: depth 6, max 2000 entries.
- rc!=0 preserves stdout/stderr in `OpenCLIError`; rc==0 with empty stdout raises `OpenCLIError`.
- Brave binary resolution: multi-channel (stable → beta → dev → nightly); see next section.
- `wake_bridge()` is public.
- Errors use `_safe_host` (host/state only, no content/full URLs).
- `_guard_origin` fail-closed on `_bound_url`; `_probe_mode` only for read-only status probe.

## Brave channel discovery & process detection (Linux)

Channel order: stable → beta → dev → nightly; canonical binaries `brave-browser[-beta|-dev|-nightly]` plus aliases `brave`, `brave-bin`, `brave-beta`, `brave-dev`, `brave-nightly`.

Resolution: `BRAVE_BIN`/`BRAVE_BINARY` always wins → existing absolute configured path (`brave_binary`) → first PATH binary by channel order → configured-path fallback. `ensure` reuses any running channel (no second launch); multiple running tie-break by channel order. Browser Bridge extension + WhatsApp Web login are per-profile prerequisites for the channel actually used.

Pitfalls:
- `pgrep -x` matches `/proc/<pid>/comm`, truncated to 15 chars: `brave-browser-nightly` (21), `-beta` (18), `-dev` (16) never match. Parse `/proc/<pid>/cmdline` (split on a real NUL byte, not a literal `\x00`) and classify by exact `argv[0]` basename.
- Use `comm` only when cmdline is empty/unreadable; map unique truncated prefixes `brave-browser-s/-b/-d/-n` to channels.
- Exclude zombies (`State` `Z` in `/proc/<pid>/stat`); tolerate vanished PIDs/`OSError`. Match basenames exactly, never substring: `brave-browser` would misclassify `brave-browser-nightly`, and `brave-browser-nightly2` must not match.
- Tests: `tests/test_brave_resolution.py` (precedence per channel), `tests/test_brave_channels.py` (fake `/proc` root parser, ensure launch/no-launch). `_default_process_check` delegates to `running_brave_channels`; `running_brave_channel` applies tie-break.
