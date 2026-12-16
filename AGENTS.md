# AGENTS.md

## Project snapshot
- `cli-anything-whatsapp`: Python Click CLI + REPL for WhatsApp Web in Brave via OpenCLI 2.1.0 + Browser Bridge extension. Not generic browser automation; WhatsApp Desktop/port 9222 is unrelated.
- Package root is `agent-harness/` (setuptools `setup.py` only; no pyproject/CI, but ruff config exists at `agent-harness/ruff.toml`: target py310, line-length 200, rules E/F/I). Entrypoint: `cli-anything-whatsapp=cli_anything.whatsapp.whatsapp_cli:main`; running with no subcommand enters the REPL (same for `python -m cli_anything.whatsapp`).
- Layering (do not bypass): `whatsapp_cli.py` -> `core/service.py` (`WhatsAppService`, lazy bind) -> `core/brave.py` (`BraveManager` page facade + discovery/bind) + DOM adapters `core/{chat_list,messages,search,actions,selectors}.py` -> `utils/opencli_backend.py` (subprocess transport only). Shared primitives in `core/common.py`; typed contracts (`PageFacade` Protocol + raw TypedDicts) in `core/types.py`; optional diagnostic logging to stderr in `utils/diag.py`; humanized typing in `core/humanize.py` (active by default; override via `--no-humanize`/env). DOM adapters receive the `BraveManager` page facade, never the raw backend.
- Global `--json` must come before the subcommand. Output is an `{ok, data|error}` envelope from `utils/output.py`.

## Commands (run from `agent-harness/`)
- Unit tests (mocked, no browser needed):
  `uv run --with click --with pytest pytest tests/ -q --ignore=tests/test_full_e2e.py` (currently 235 passed)
- Ruff (from `agent-harness/`): `uv run --with ruff ruff check cli_anything tests setup.py` and `uv run --with ruff ruff format --check cli_anything tests`.
- Focused test: append `tests/test_search.py::test_name` to the pytest invocation.
- `test_scaffold.py` is duplicated at `cli_anything/whatsapp/tests/test_scaffold.py`; that copy is not collected by the command above.
- Opt-in live e2e (read-only, no sends; self-skips without `CLI_ANYTHING_WHATSAPP_E2E=1` or an existing WhatsApp tab):
  `CLI_ANYTHING_WHATSAPP_E2E=1 uv run --with click --with pytest pytest tests/test_full_e2e.py -q`
- Editable install: `uv pip install -e .` from `agent-harness/` (or `uv tool install --editable agent-harness`). Runtime deps are only Python >=3.10 and `click>=8.1,<9.0`.

## Invariants and gotchas
- Only act on `https://web.whatsapp.com`. `status` and `windows` are read-only (no Brave launch, no tab/session mutation). `send`/`reply` without `--confirm` print a preview then fail with `ActionRefusedError` (exit 3); never send in tests.
- `ensure`: scan ALL Brave windows/tabs before creating (match committed `url` or `pendingUrl`); reuse an existing tab unless `--window` or `--new-window` (mutually exclusive); unbind stale/wrong sessions; activate the target and verify the bind target before binding; OpenCLI bind targets the active tab of Chrome's `lastFocusedWindow`; verify committed WhatsApp URL, then poll UI (`ready`/QR/loading/unknown) through transient states. Never close tabs or windows.
- OpenCLI browser calls use `opencli browser chrome call <method> '<json-array-of-positional-args>'` returning `{ok,data,error}`; args MUST be a JSON array (e.g. `windows.getAll '[{}]'`). First call may need retry for bridge wake-up. `opencli` is often missing from non-interactive fnm PATH; resolution checks `OPENCLI_BIN`, known paths, then fnm dirs.
- KDE Wayland Brave focus flags are unreliable: window focus is best-effort (`extra.window_focused`), while tab activation and bind-target verification are hard requirements.
- Chat switching requires a real CDP click on the `list-item-*` row (JS `.click()` does not switch chats) plus conversation-header verification; mismatch raises `PreconditionError` instead of returning another chat's messages. If the chat is absent from rendered recents, `open_chat` falls back to real global sidebar search (exact/best match, ignores message results), clicks, verifies the header, and clears the sidebar; ambiguity or no match is an error.
- Search must drive WhatsApp's real UI (sidebar input or in-chat `drawer-right`), never local DOM filtering; enter queries via page input commands (never interpolate into JS), parse rendered rows in Python, and clear/close unless `--keep`. An unfiltered/stuck result list times out with an actionable `PreconditionError`, never returned as hits.
- Prefer structural selectors (`data-testid`/ARIA/roles) in `core/selectors.py` over localized text; chat rows exclude archived/section entries structurally. Message direction derives from bubble alignment (`flow-start`/`flow-end`) plus `tail-in`/`tail-out` and id fallbacks; quoted replies/link previews are excluded; normalization runs in Python over raw structural facts for unit testability.
- Exit codes: 1 unexpected/backend, 2 precondition/usage, 3 action refused (no exit 4; `ConfigurationError` removed). With `--json`, parse/usage errors also emit a single JSON envelope (exit 2, via `_JsonAwareGroup`); human mode keeps Click usage text.
- All page ops go through `page_op`: `_guard_origin` is fail-closed (`PreconditionError`) if `_bound_url` is not `https://web.whatsapp.com`; sole audited exception is the read-only `status` probe (`_probe_mode`, restored via try/finally).
- `actions.send_message`: `confirm=False` default, rejects empty text, verifies empty composer via `poll_until` (facade timeout/interval/sleeper), returns chat verified by `open_chat`.
- `core/selectors.py` is single source of selectors in adapters (only dynamic row-id extraction / JS cleanup may contain literal `data-testid`).
- Brave binary: env `BRAVE_BIN`/`BRAVE_BINARY` always wins; then existing configured path; otherwise first installed channel in order stable → beta → dev → nightly (with current fallback). If any Brave channel is running, reuse it (no new channel launched); if multiple channels run, deterministic tie-break stable → beta → dev → nightly. `OPENCLI_BIN` evaluated per call. `CLI_ANYTHING_WHATSAPP_DEBUG=1` enables safe diagnostic logs to stderr (host/state only, never content or full URLs). Browser Bridge extension + WhatsApp Web login are per-profile prerequisites for the channel actually used; not automated by the CLI.
- Never put real chat names or message content in tests/fixtures. `tests/_helpers.py:_resolve_cli()` prefers the installed `cli-anything-whatsapp`, falling back to `python -m cli_anything.whatsapp`.
## Docs and internal skills
- Usage: `agent-harness/README.md`; DOM contract: `agent-harness/WHATSAPP.md`; test notes: `agent-harness/tests/TEST.md`.
- Packaged usage skill is duplicated at `agent-harness/skills/cli-anything-whatsapp/SKILL.md` and `agent-harness/cli_anything/whatsapp/skills/SKILL.md`; keep them identical.
- Internal dev skills: `.agents/skills/whatsapp-cli-harness/` (DOM/search internals) and `.agents/skills/brave-opencli-control/` (OpenCLI/Brave transport quirks).
