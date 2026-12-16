# WhatsApp Web DOM Structure

Selectors (structural, prefer over localized text):
- Chat rows: `#pane-side [role="row"][data-testid^="list-item-"]`.
- Archived entry: `chatlist-panel-archived-button` — exclude from chat list; apply limit/filter after exclusion.
- Conversation header: `[data-testid="conversation-info-header-chat-title"]`.

Message parsing:
- Direction via wrapper `align-items: flow-start/flow-end` plus tail-in/out/id fallback.
- Sender/time from `data-pre-plain-text` + `msg-meta`.
- Exclude quoted/link-preview content from body.
- Media → `[media]`, system → `[system]`.

Table output: union of keys; missing → empty; newlines escaped.

open_chat flow: if chat absent from visible recents, auto-search fallback (exact/best match), CDP click, verify header, clear sidebar after open. Ambiguous or no match → actionable error; never open wrong chat.

Localization: prefer structural selectors over text; WhatsApp UI text varies by locale. Sidebar is virtualized — not every chat/message rendered.
## Send flow
`actions.send_message`: confirm default false; rejects empty text; verifies empty composer via `poll_until`; returns chat verified by `open_chat`.

## Page facade guard
Page ops only via `page_op`; `_guard_origin` fail-closed on `_bound_url` (must be `https://web.whatsapp.com`); `_probe_mode` audited only for read-only status probe.

## Selectors
Selectors live in `core/selectors.py` (incl. `GLOBAL_SEARCH_*`, `IN_CHAT_SEARCH_*`, `CONV_MSG_PREFIX`, `IMAGE_THUMB`, `LINK_PREVIEW*`, `URL_ELEMENT`, `MESSAGE_YOURSELF_ROW`, `LAST_MSG_STATUS`, `ANY_TESTID`); adapters import rather than duplicate literals.
