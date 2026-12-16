# Brave / KDE Wayland Quirks

On KDE Wayland, `windows.getAll.focused` can stay false even after a focus request. Treat focus as best-effort; verify active tab + bound URL instead of relying on focus flag. `lastFocusedWindow` vs `focused` distinction matters for bind selection.

Tab activation: set active tab via `tabs.update '[id,{"active":true}]'` and focus window via `windows.update '[id,{"focused":true}]'`, then verify.

Input: real CDP click/typing works for React/WhatsApp; JS `.click()` or setting values does not (React/WhatsApp ignores both). Always use CDP-level input. OpenCLI browser exposes high-level `type`/`fill`/`keys` subcommands. There is no raw CDP key dispatch and no per-character delay option in OpenCLI, so per-unit humanized typing is implemented as repeated `type` calls from the application layer. `keys` accepts keys/chords (e.g. `Control+a`, `Shift+Enter`).

UI states need bounded polling: loading / QR / ready / unknown. Stuck spinner yields actionable timeout, not hang.

Brave process detection vs bridge asleep: process present does not imply bridge responsive; wake-up retry required.

State invariants: scan all windows/tabs before mutating; tab URL may be `pendingUrl` while loading; verify bound target origin after bind; unbind stale/wrong bindings. Scope to WhatsApp Web origin only. WhatsApp Desktop uses port 9222 (not Brave/OpenCLI).