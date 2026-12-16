---
name: whatsapp-cli-harness
description: Use when developing or maintaining whatsapp-cli internals; covers layer flow, DOM selectors, search/open_chat fallback, humanized typing, invariants, extension points. Dev-facing, not usage docs.
---

# whatsapp-cli-harness (dev)

Mental model: `whatsapp_cli.py` → `core/service.py` → `core/brave.py` (BraveManager page facade over OpenCLI) + DOM modules `core/chat_list.py`, `messages.py`, `search.py`, `actions.py`, `humanize.py`, `selectors.py` → `utils/opencli_backend.py` transport; `utils/output.py`, `utils/errors.py`, `repl_skin.py`. Shared primitives `core/common.py` (`_data`, `poll_until`, `CLEAN_NODE_JS`, `_norm`, `_titles_match`, `_wait_header_match`); typed contracts `core/types.py` (`PageFacade`, raw TypedDicts); optional diag `utils/diag.py`. Packaged `skills/cli-anything-whatsapp/SKILL.md` and `cli_anything/whatsapp/skills/SKILL.md` are identical USAGE docs; do not duplicate.
Rules that always apply:
- Scan/reuse/bind/verify before mutating; origin scope WhatsApp Web only.
- `send`/`reply` require `--confirm` guard.
- `status` is read-only.
- Search uses real sidebar/in-chat UI, not DOM filtering.
- `clear-search` idempotent, preserves conversation/composer.
- `open_chat` auto-search fallback with exact/best match, CDP click, header verification, sidebar cleanup; ambiguous/no match → actionable error, never wrong chat.
- Selectors prefer structural over localized text; `core/selectors.py` is single source.
- Page ops via `page_op`; `_guard_origin` fail-closed on `_bound_url`; `_probe_mode` audited only for status.
- `actions.send_message`: `confirm=False` default, rejects empty text, polls empty composer, returns verified chat.- No real chat names/message content in tests/fixtures.
- Humanized typing ON by default: message/query text goes through `enter_text`/`type_humanized` (real `type_text` per grapheme unit, never `fill` for body/query when humanize is ON); cleanup/baseline/`Escape`/polling stay instant; `\n`/`\r\n`/`\r` via `keys("Shift+Enter")`; failure falls back to clean+`fill` with a content-free warning or aborts if that fails; override `--no-humanize`/env via `WhatsAppService(humanize=None)`; no rate limiting/cooldown/state.
- Sidebar virtualized: not all chats/messages rendered; WhatsApp controls matching.

| Read when | File |
|-----------|------|
| Structural selectors, archived exclusion, open_chat CDP click/header verification/search fallback, message parsing direction/sender/timestamp/text/media/system, table formatting pitfalls, localization preference | `references/whatsapp-web-dom.md` |
| Real sidebar/in-chat search UI inputs/results selectors/typing/polling, result schema/limits, --keep vs default clear, clear-search, open_chat fallback matching/ambiguity/verification/cleanup, timeout/stuck UI, virtualized limitations | `references/search-and-fallback.md` |
| Humanized typing delays/segmentation, `enter_text`/`type_humanized` flow, fallback, what stays instant, env/flag/REPL plumbing, no rate limiting, test invariants | `references/humanized-typing.md` |

Sibling dev skill: `brave-opencli-control` (OpenCLI/Brave transport). Not the packaged usage skill.