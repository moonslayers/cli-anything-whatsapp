# Search and Fallback

Search uses real sidebar/in-chat search UI inputs, not DOM filtering. WhatsApp controls matching. Result types: chat / message / contact. Sidebar virtualized → not all results rendered; limits apply.

Typing/polling: query is typed humanized by default via `enter_text` (see `humanized-typing.md`); cleanups/baseline/`Escape` stay instant; poll for results with bounded timeout; stuck spinner → actionable timeout.

`--keep` leaves UI open; default clears after search. `clear-search` clears sidebar input and closes in-chat drawer idempotently, preserving conversation/composer.

open_chat fallback: when target chat not in visible recents, auto-search (exact/best match), CDP click, header verification, sidebar cleanup. Ambiguous or no match → actionable error, no wrong chat opened.

Timeout/stuck UI handling: bounded polling for loading/QR/ready/unknown; surface actionable errors rather than hang.
## Shared primitives
Polling/waits use `common.poll_until` (injectable timeout/interval/sleeper); header verification unified in `_wait_header_match`; shared primitives via `common.py` (breaks chat_list↔search coupling).
