---
name: brave-opencli-control
description: Use when developing or maintaining the OpenCLI/Browser Bridge integration for Brave/Chromium control; covers sessions, binding, native API calls, Wayland quirks, input and polling invariants.
---

# brave-opencli-control (dev)

Mental model: OpenCLI 2.1.0 + Browser Bridge extension + daemon control Brave/Chromium via Chrome native APIs. `opencli browser chrome call <method> '<json-array-of-positional-args>'` returns `{ok,data,error}`. Sessions bind to the active tab of `lastFocusedWindow`; binding must be verified against target URL/origin. Brave runs on KDE Wayland with unreliable focus flags.

Rules that always apply:
- Args MUST be a JSON array of positional args (e.g. `windows.getAll '[{}]'`).
- Scan ALL windows and tabs before creating/mutating; never assume single window.
- Verify bound tab URL/origin after `bind`; unbind stale/wrong bindings.
- Use real CDP click/typing for React/WhatsApp; JS `.click()`/value set does not work.
- Poll UI states with bounded timeouts (loading/QR/ready/unknown).
- Retry first call for daemon/bridge wake-up.
- Scope guard: only WhatsApp Web origin; never expose generic Brave control.
- `opencli`/node may be absent from PATH in non-interactive fnm shells; resolve path.
- `OPENCLI_BIN` evaluated per call; fnm walk bounded (depth 6, max 2000); rc!=0 keeps stdout/stderr in `OpenCLIError`; rc==0 empty stdout raises `OpenCLIError`.
- Brave binary: env `BRAVE_BIN`/`BRAVE_BINARY` always wins; then existing configured path; otherwise first installed channel stable → beta → dev → nightly (with current fallback). If any Brave channel is running, reuse it (no new channel launched); if multiple run, tie-break stable → beta → dev → nightly. Browser Bridge extension + WhatsApp Web login are per-profile prerequisites for the channel actually used.
- `wake_bridge()` public; `_safe_host` in errors; `_guard_origin` fail-closed + `_probe_mode` only for status.- Port 9222 belongs to WhatsApp Desktop, unrelated.

| Read when | File |
|-----------|------|
| Command/envelope contract, native API method/arg shapes, sessions/bind/unbind, window/tab discovery, pendingUrl, windows.create, path resolution, wake-up retry, Brave channel resolution & Linux process detection pitfalls | `references/opencli-bridge.md` |
| KDE Wayland focus unreliability, lastFocusedWindow vs focused, active-tab activation, CDP vs JS input, polling states, Brave launch vs bridge asleep, port 9222, state invariants | `references/brave-wayland-quirks.md` |

Sibling dev skill: `whatsapp-cli-harness` (DOM/search internals). Not the packaged usage skill `cli-anything-whatsapp`.