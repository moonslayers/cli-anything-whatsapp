"""Chat list extraction and selection adapter."""

import json
import time

from ..utils.diag import get_logger
from ..utils.errors import PreconditionError
from .common import CLEAN_NODE_JS, _norm, _titles_match, poll_until
from .common import data as _data
from .humanize import enter_text, is_humanize_enabled
from .selectors import (
    ARCHIVED_ENTRY,
    CHAT_FRAME,
    CHAT_ITEM,
    CHAT_SECONDARY,
    CHAT_TITLE,
    CONVERSATION_HEADER_TITLE,
    CONVERSATION_HEADER_TITLE_NAME,
    GLOBAL_SEARCH_CHAT_LIST,
    LANDING_WRAPPER,
    LAST_MESSAGE,
    LOADING,
    PROGRESS_BAR,
    QR_SCREEN,
    UNREAD_BADGE,
)
from .types import PageFacade, RawChatRow

# Returns structural flags only (never page text) so probing can never leak
# private chat content into logs or error messages.
_STATE_JS = """(() => {
  const q = (s) => !!document.querySelector(s);
  const info = {
    host: (location && location.hostname) || '',
    ready_state: (document && document.readyState) || '',
    has_qr: q('QR_SCREEN_PH'),
    has_landing: q('LANDING_WRAPPER_PH'),
    has_loading: q('LOADING_PH') || q('PROGRESS_BAR_PH') || q('#initial_startup'),  # noqa: E501
    has_chat_list: q('GLOBAL_SEARCH_CHAT_LIST_PH') || q('[aria-label*="Chats"]') || q('#pane-side'),
    has_main: q('#main'),
    has_app: q('#app'),
    has_dialog: q('[role="dialog"]')
  };
  let state = 'unknown';
  if (info.has_qr || (info.has_landing && !info.has_chat_list)) state = 'qr';
  else if (info.has_chat_list) state = 'ready';
  else if (info.has_loading || info.ready_state !== 'complete') state = 'loading';
  else if (info.has_dialog && !info.has_app) state = 'blocked';
  info.state = state;
  return info;
})()"""
_STATE_JS = _STATE_JS.replace("QR_SCREEN_PH", QR_SCREEN)
_STATE_JS = _STATE_JS.replace("LANDING_WRAPPER_PH", LANDING_WRAPPER)
_STATE_JS = _STATE_JS.replace("LOADING_PH", LOADING)
_STATE_JS = _STATE_JS.replace("PROGRESS_BAR_PH", PROGRESS_BAR)
_STATE_JS = _STATE_JS.replace("GLOBAL_SEARCH_CHAT_LIST_PH", GLOBAL_SEARCH_CHAT_LIST)


def _normalize_probe(raw):
    if isinstance(raw, dict):
        probe = dict(raw)
    elif isinstance(raw, str):
        probe = {"state": raw}
    else:
        probe = {}
    probe["state"] = probe.get("state") or "unknown"
    return probe


def probe_state(backend: PageFacade):
    """Single read-only DOM probe: {'state', 'host', 'ready_state', flags...}."""
    return _normalize_probe(_data(backend.evaluate(_STATE_JS)))


def _describe_probe(probe):
    desc = f"state={probe.get('state')}, host={probe.get('host') or 'unknown'}, document.readyState={probe.get('ready_state') or 'unknown'}"
    flag_keys = (
        "has_qr",
        "has_landing",
        "has_loading",
        "has_chat_list",
        "has_main",
        "has_app",
        "has_dialog",
    )
    flags = [f"{k}={int(bool(probe[k]))}" for k in flag_keys if k in probe]
    if flags:
        desc += " [flags: " + ", ".join(flags) + "]"
    return desc


def _state_error(probe, timeout=None):
    state = probe.get("state")
    desc = _describe_probe(probe)
    waited = f" after {timeout:.1f}s" if timeout is not None else ""
    if state == "qr":
        return PreconditionError(f"WhatsApp is not logged in{waited} (login/QR screen: {desc}). Scan the QR code in Brave, then retry.")
    if state == "loading":
        return PreconditionError(f"WhatsApp UI is still loading{waited} ({desc}). Retry in a moment.")
    if state == "blocked":
        return PreconditionError(
            f"WhatsApp UI is blocked by a dialog{waited} ({desc}). "
            "If Brave says WhatsApp is open in another window, click 'Use here' in the tab "
            "you want (or close the other WhatsApp window), then retry."
        )
    return PreconditionError(f"Unexpected WhatsApp UI state{waited}: {desc}. Make sure the WhatsApp Web tab is open and logged in in Brave, then retry.")


def detect_state(backend: PageFacade, wait=False, timeout=10.0, interval=0.5, sleeper=time.sleep):
    """Detect the WhatsApp UI state, optionally polling through transient states.

    A newly opened/redirected WhatsApp tab can briefly show a loading splash or
    the landing wrapper before the chat list exists. With ``wait=True`` those
    states are polled until ``timeout``; only then is an actionable error raised.
    """
    if not wait:
        probe = probe_state(backend)
        if probe.get("state") == "ready":
            return "ready"
        raise _state_error(probe)
    probe = poll_until(
        lambda: probe_state(backend),
        lambda p: p.get("state") == "ready",
        timeout=timeout,
        interval=interval,
        sleeper=sleeper,
        error_factory=lambda last, t: _state_error(last, timeout=t),
    )
    return "ready"


# Raw chat candidates carry structural flags; filtering happens in Python so it
# is testable without a browser and never depends on a UI language label.
_CHAT_ROWS_JS = """(() => {
  const containers = Array.from(document.querySelectorAll('CHAT_FRAME_PH'));  return containers.map((el, i) => {
    const row = el.closest('[role="row"]');
    const rowId = row ? (row.getAttribute('data-testid') || '') : '';
    const titleBox = el.querySelector('CHAT_TITLE_PH');
    const titleEl = titleBox ? (titleBox.querySelector('span[title]') || titleBox) : el.querySelector('span[title]');  # noqa: E501
    const name = titleEl ? (titleEl.getAttribute('title') || titleEl.textContent || '').trim() : '';
    const sec = el.querySelector('CHAT_SECONDARY_PH');    let last = '';
    if (sec) {
      CLEAN_NODE_JS_PLACEHOLDER
      const cands = Array.from(sec.querySelectorAll('span'))
        .filter(s => !s.closest('UNREAD_BADGE_PH'))        .filter(s => s.getAttribute('dir') !== 'ltr')
        .map(clean)
        .filter(Boolean);
      cands.sort((a, b) => b.length - a.length);
      last = cands.length ? cands[0] : '';
    }
    if (!last) {
      const lm = el.querySelector('LAST_MESSAGE_PH');      if (lm) last = (lm.textContent || '').trim();
    }
    let unread = 0;
    const badge = el.querySelector('UNREAD_BADGE_PH');    if (badge) {
      const t = (badge.textContent || '').trim();
      if (/^\\d+$/.test(t)) unread = parseInt(t, 10);
    }
    if (!unread) {
      for (const c of el.querySelectorAll('[aria-label]')) {
        const t = (c.textContent || '').trim();
        if (/^\\d{1,4}$/.test(t)) { unread = parseInt(t, 10); break; }
      }
    }
    return {
      index: i,
      name,
      last_message: last,
      unread,
      _row: rowId || null,
      _is_row: !!row && (!rowId || /^list-item-/.test(rowId)),
      _archived: !!el.closest('ARCHIVED_ENTRY_PH'),      _has_title: !!titleEl,
    };
  });
})()"""
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("CLEAN_NODE_JS_PLACEHOLDER", CLEAN_NODE_JS)
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("CHAT_FRAME_PH", CHAT_FRAME)
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("CHAT_TITLE_PH", CHAT_TITLE)
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("CHAT_SECONDARY_PH", CHAT_SECONDARY)
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("UNREAD_BADGE_PH", UNREAD_BADGE)
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("LAST_MESSAGE_PH", LAST_MESSAGE)
_CHAT_ROWS_JS = _CHAT_ROWS_JS.replace("ARCHIVED_ENTRY_PH", ARCHIVED_ENTRY)

_PUBLIC_CHAT_KEYS = ("index", "name", "last_message", "unread")


def _filter_chats(raw: list[RawChatRow], unread_only=False, limit=50):
    out = []
    for c in raw or []:
        if not isinstance(c, dict):
            continue
        if c.get("_archived") or not c.get("_is_row") or not c.get("_has_title"):
            continue
        if not (c.get("name") or "").strip():
            continue
        if unread_only and not c.get("unread"):
            continue
        out.append(c)
    if limit is not None:
        out = out[: max(0, limit)]
    return out


def list_chats(backend: PageFacade, unread_only=False, limit=50):
    detect_state(backend)
    raw = _data(backend.evaluate(_CHAT_ROWS_JS)) or []
    chats = _filter_chats(raw, unread_only=unread_only, limit=limit)
    # renumber after filtering so indexes match the visible chat rows
    for i, c in enumerate(chats):
        c["index"] = i
    return chats


def public_chats(chats):
    """Strip internal structural fields from chat dicts for CLI/JSON output."""
    return [{k: c.get(k) for k in _PUBLIC_CHAT_KEYS} for c in chats]


_HEADER_JS = """(() => {
  const h = document.querySelector('header CONVERSATION_HEADER_TITLE_PH, header CONVERSATION_HEADER_TITLE_NAME_PH');  # noqa: E501
  if (h) return (h.getAttribute('title') || h.textContent || '').trim();  const alt = document.querySelector('#main header span[title]');
  return alt ? (alt.getAttribute('title') || alt.textContent || '').trim() : '';
})()"""
_HEADER_JS = _HEADER_JS.replace("CONVERSATION_HEADER_TITLE_PH", CONVERSATION_HEADER_TITLE)
_HEADER_JS = _HEADER_JS.replace("CONVERSATION_HEADER_TITLE_NAME_PH", CONVERSATION_HEADER_TITLE_NAME)


def active_chat_title(backend: PageFacade):
    return (_data(backend.evaluate(_HEADER_JS)) or "").strip()


def _find_target(chats, name, exact=False):
    wanted = _norm(name)
    if not wanted:
        return None
    # prefer an exact title match over a substring match
    for c in chats:
        if _norm(c.get("name")) == wanted:
            return c
    if exact:
        return None
    for c in chats:
        if wanted in _norm(c.get("name")):
            return c
    return None


_FIND_ROW_JS = """(() => {
  const name = %s;
  const norm = s => (s || '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const rows = Array.from(document.querySelectorAll('CHAT_ITEM_PH'));  # noqa: E501  const row = rows.find(r => {
    const t = r.querySelector('CHAT_TITLE_PH span[title], CHAT_TITLE_PH');  # noqa: E501    const n = t ? (t.getAttribute('title') || t.textContent || '') : '';
    return norm(n) === norm(name);
  });
  return row ? row.getAttribute('data-testid') : null;
})()"""
_FIND_ROW_JS = _FIND_ROW_JS.replace("CHAT_ITEM_PH", CHAT_ITEM)
_FIND_ROW_JS = _FIND_ROW_JS.replace("CHAT_TITLE_PH", CHAT_TITLE)


def _wait_header_match(backend: PageFacade, target_name, error_message, cleanup=None, attempts=10, wait_seconds=0.3):
    """Poll the conversation header until it matches target_name.

    Returns the matched active title. On failure runs optional cleanup and raises
    PreconditionError with error_message (may use {active} placeholder).
    """
    active = ""
    for _ in range(attempts):
        try:
            backend.wait(seconds=wait_seconds)
        except TypeError:
            backend.wait()
        active = active_chat_title(backend)
        if _titles_match(active, target_name):
            return active
    if cleanup is not None:
        try:
            cleanup()
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            pass
    raise PreconditionError(error_message.format(active=active or "unknown", target=target_name))


def _click_chat_row(backend: PageFacade, target_name, row_id):
    """Click a chat row with a real (CDP) click; JS .click() does not switch chats."""
    if not row_id:
        row_id = _data(backend.evaluate(_FIND_ROW_JS % json.dumps(target_name)))
    if not row_id:
        raise PreconditionError(f"Chat row for '{target_name}' is not visible in the sidebar.")
    selector = f'[data-testid="{row_id}"]'
    try:
        backend.click(selector)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        raise PreconditionError(f"Could not click chat '{target_name}' ({selector}): {e}. Make sure the chat is visible in the sidebar and retry.") from e


def _search_open_chat(backend: PageFacade, name, timeout=None, interval=None, sleeper=None, humanize=None):
    import time

    from . import search as _search

    sleeper = sleeper or time.sleep
    timeout = _search._timeout(backend, timeout)
    interval = _search._interval(backend, interval)
    selector = _search._global_input_selector()
    # Reset any active sidebar search so we start from the unfiltered list.
    pre = _search._probe_global(backend)
    if not pre.get("has_input"):
        raise PreconditionError(
            f"Chat not found: {name}. Run `chats` to list conversations currently visible in the sidebar."  # noqa: E501
        )
    if pre.get("query"):
        _search._clear_global_search(backend, selector)
        pre = _search._probe_global(backend)
    baseline = _search._names_fingerprint(pre.get("rows") or [])
    try:
        if is_humanize_enabled(humanize):
            enter_text(backend, name, selector=selector, sleeper=sleeper, humanize=True)
        else:
            backend.fill(selector, name)
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        raise PreconditionError(f"Could not enter text in the WhatsApp sidebar search input ({selector}): {e}.") from e
    snap = _search._wait_global_results(backend, name, baseline, timeout, interval, sleeper)
    rows = [r for r in (snap.get("rows") or []) if isinstance(r, dict)]
    candidates = [r for r in rows if r.get("kind") in ("chat", "contact")]
    wanted = _norm(name)
    exacts = [r for r in candidates if _norm(r.get("chat")) == wanted]
    if len(exacts) == 1:
        chosen = exacts[0]
    elif len(exacts) > 1:
        names = ", ".join(sorted({r.get("chat") for r in exacts}))
        raise PreconditionError(f"Ambiguous WhatsApp search results for '{name}': multiple exact matches ({names}). Refine the name or open the chat manually.")
    elif len(candidates) == 1:
        chosen = candidates[0]
    else:
        if not candidates:
            raise PreconditionError(
                f"Chat not found: {name}. It is not in the currently visible recent "
                "chats, and WhatsApp search returned no chat/contact match. "
                "Run `chats` or `search` to inspect available conversations."
            )
        names = ", ".join(sorted({r.get("chat") for r in candidates}))[:200]
        raise PreconditionError(f"Ambiguous WhatsApp search results for '{name}': {len(candidates)} possible matches ({names}). Refine the name or open the chat manually.")
    target_name = chosen.get("chat") or name
    # Click the matching result row with a real CDP click.
    _click_chat_row(backend, target_name, None)

    def _cleanup():
        try:
            _search._clear_global_search(backend, selector)
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            pass

    _wait_header_match(
        backend,
        target_name,
        error_message="Could not open chat '{target}' from WhatsApp search: active conversation is still '{active}'.",
        cleanup=_cleanup,
    )
    # Clear sidebar search so recent chats return while conversation stays open.
    _search._clear_global_search(backend, selector)
    # verify header still matches after clearing
    if not _titles_match(active_chat_title(backend), target_name):
        raise PreconditionError(f"Chat header verification failed after opening '{target_name}' from search.")
    return {"opened": True, "already_open": False, "chat": target_name, "verified": True}


def open_chat(backend: PageFacade, name, exact=False, humanize=None, sleeper=None):
    detect_state(backend)
    chats = list_chats(backend, limit=200)
    target = _find_target(chats, name, exact=exact)
    if target is not None:
        target_name = target.get("name") or name
        current = active_chat_title(backend)
        if _titles_match(current, target_name):
            return {"opened": False, "already_open": True, "chat": target_name, "verified": True}
        _click_chat_row(backend, target_name, target.get("_row"))
        try:
            _wait_header_match(
                backend,
                target_name,
                error_message="Could not open chat '{target}': active conversation is still '{active}'. The chat may be archived or the UI did not switch; retry.",
            )
        except PreconditionError:
            raise
        return {
            "opened": True,
            "already_open": False,
            "chat": target_name,
            "verified": True,
        }
    # Fallback: use WhatsApp's real global sidebar search.
    return _search_open_chat(backend, name, humanize=humanize, sleeper=sleeper)
