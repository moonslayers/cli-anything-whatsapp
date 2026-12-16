# Humanized Typing

Timing model (`core/humanize.py`): delays per typing unit/grapheme (base ~25–90 ms, occasional ~5% micro-pause 120–300 ms, extra after space 30–120 ms / punctuation 80–220 ms, final pre-Enter pause 100–400 ms). Duration scales with text length. All sleeps go through an injectable `sleeper`, all randomness through an injectable `rng`; empty text is a no-op.

Entry flow: single helper `enter_text` used by `actions.send_message` (explicit `COMPOSER` selector), global/in-chat search, and the `open_chat` fallback. `type_humanized` emits one grapheme unit at a time via the real CDP primitive `type_text`. Segmentation groups combining marks, variation selectors, skin tones, ZWJ sequences, and regional-indicator flags into single units; tab is its own unit. `\n`/`\r\n`/`\r` insert with `keys("Shift+Enter")`, never `type_text("\n")`. `type_humanized` has no `enabled` parameter: callers gate with `is_humanize_enabled` and take the legacy instant path themselves.

Fallback: if humanized typing raises, print a visible stderr WARNING with only the exception type/reason (NEVER text or chat), clear the target with `fill(selector, "")`, then insert the full exact text with `fill`. If clearing or inserting fails, propagate the error (do not press Enter, do not continue with partial/duplicated text). The final pre-Enter pause runs after fallback handling, outside its try/catch.

Not humanized: cleanup/baseline `fill("")`, `Escape`, result polling.

Config/plumbing: env `CLI_ANYTHING_WHATSAPP_HUMANIZE` (`0`/`false`/`no`/`off` disable; default ON). Global `--no-humanize` goes before the subcommand and composes with `--json` (warning is stderr, never stdout). Precedence: per-line flag > REPL launch override > env > default. The REPL launch flag persists for every line and resets on exit. `WhatsAppService(humanize=None)` propagates to send/read/search/open_chat; `sleeper` propagates into `open_chat`.

Explicit decision: NO rate limiting, no cooldowns, no per-hour/day caps, no state files. Do not reintroduce without asking the user.

Test invariants: fakes take injectable sleeper/RNG (zero real sleeps); fakes echo real `type_text`; legacy-path tests use `humanize=False`; cover partial-failure/cleanup, newlines/emoji/tab, content-free warning, REPL persistence; never real names or messages.
