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
- Brave binary resolution: env `BRAVE_BIN`/`BRAVE_BINARY` → existing configured path → PATH.
- `wake_bridge()` is public.
- Errors use `_safe_host` (host/state only, no content/full URLs).
- `_guard_origin` fail-closed on `_bound_url`; `_probe_mode` only for read-only status probe.
