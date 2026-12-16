---
name: readme-demo-gif
description: Use when creating or updating the README terminal demo GIF with VHS; covers the fictional-data CLI wrapper, tape pitfalls and regeneration.
---

# readme-demo-gif (dev)

Mental model: `docs/demo.gif` is generated from `docs/demo/demo.tape` with VHS. The tape prepends `docs/demo/` to `PATH`, so `cli-anything-whatsapp` resolves to the wrapper (`demo_cli.py`), which runs the real Click CLI (same flags, tables/JSON and exit codes) against an in-memory `FakeService`. Only fictional contacts/messages; never record Brave, WhatsApp Web or private data.

Rules that always apply:
- Regenerate from repo root: `vhs docs/demo/demo.tape`; embed path in README is `docs/demo.gif`.
- Keep commands under ~105 visible chars (1320px ≈ 121 cols): longer lines wrap and corrupt frames.
- VHS `Type "..."` does not accept escaped `\"`; use single quotes inside the command, e.g. `read 'Alice'`.
- Colored bash `PS1` must wrap escapes in `\[...\]`; otherwise readline redraws long lines wrongly.
- `--json` emits `{ok,data,error}`; jq filters must use `.data` or `.data[]`.
- Update `FakeService` fixtures when CLI output schemas change; preview (`send` without `--confirm`) intentionally exits 3 with `Error: confirmation required`.
- Repo-wide docs map lives in `AGENTS.md`; do not duplicate the demo procedure there.
