# TEST.md

## Strategy
Unit tests (mocked) cover CLI commands, backend, DOM adapter, real-UI search (global + in-chat, parsing/limits/cleanup/timeouts), entrypoint, scaffold, UI-state waiting, `windows` listing and `ensure --window/--new-window` selection. E2e tests are opt-in via `CLI_ANYTHING_WHATSAPP_E2E=1` and hit real Brave/OpenCLI/WhatsApp Web (read-only).

## Files
- test_scaffold.py, test_opencli_backend.py, test_whatsapp_dom.py, test_search.py, test_chat_fallback.py, test_cli_commands.py, test_entrypoint.py, test_repl.py (REPL), test_brave_resolution.py (Brave discovery/bind), test_t4_opencli.py (OpenCLI transport), test_common.py (shared primitives), test_diag.py (diagnostics) (unit)
- test_full_e2e.py (opt-in live)
- _helpers.py (shared)

## Run
```
uv run --with click --with pytest pytest tests/ -q --ignore=tests/test_full_e2e.py
# e2e:
CLI_ANYTHING_WHATSAPP_E2E=1 uv run --with click --with pytest pytest tests/test_full_e2e.py -q
```

## Safety
No sends in automated tests. E2e read-only. No private content persisted. Send covered by unit tests with --confirm guard; manual verification with consent.

## Limitations/risks
DOM selectors may break with UI changes; bridge wake-up flakiness; environment-specific Brave/OpenCLI.