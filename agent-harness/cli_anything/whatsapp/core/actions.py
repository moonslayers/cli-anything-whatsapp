"""Send/reply actions (performs only when called)."""

import json
import time

from ..utils.diag import get_logger
from ..utils.errors import ActionRefusedError, PreconditionError, WhatsAppError
from .common import data as _data
from .common import poll_until
from .humanize import enter_text, final_enter_pause, is_humanize_enabled
from .selectors import COMPOSER, SEND_BTN
from .types import PageFacade


def send_message(backend: PageFacade, chat, text, confirm=False, humanize=None):
    """Send ``text`` to ``chat``. Requires ``confirm=True``; otherwise refuses.

    Verifies the composer is cleared after sending; raises PreconditionError if
    the send could not be confirmed.
    """
    if not confirm:
        raise ActionRefusedError("Send requires --confirm.")
    if not (text or "").strip():
        raise WhatsAppError("Message must not be empty.")
    from .chat_list import open_chat

    result = open_chat(backend, chat, humanize=humanize, sleeper=getattr(backend, "sleeper", None))
    verified_chat = (result or {}).get("chat", chat)
    # focus composer
    backend.evaluate("(() => { const c=document.querySelector(" + json.dumps(COMPOSER) + "); if(c) c.focus(); })()")
    # enter text
    if is_humanize_enabled(humanize):
        enter_text(backend, text, selector=COMPOSER, sleeper=getattr(backend, "sleeper", None), humanize=True)
        sl = getattr(backend, "sleeper", None)
        sleeper = sl if callable(sl) else time.sleep
        sleeper(final_enter_pause())
    else:
        # legacy exact
        try:
            backend.fill(COMPOSER, text)
        except Exception as e:
            get_logger().debug("swallowed exception: %s", type(e).__name__)
            backend.type_text(text)
    # send
    try:
        backend.keys("Enter")
    except Exception as e:
        get_logger().debug("swallowed exception: %s", type(e).__name__)
        backend.click(SEND_BTN)

    raw_timeout = getattr(backend, "poll_timeout", None)
    timeout = raw_timeout if isinstance(raw_timeout, (int, float)) else 2.0
    raw_interval = getattr(backend, "poll_interval", None)
    interval = raw_interval if isinstance(raw_interval, (int, float)) else 0.1
    raw_sleeper = getattr(backend, "sleeper", None)
    sleeper = raw_sleeper if callable(raw_sleeper) else time.sleep

    def factory():
        return _data(backend.evaluate("(() => { const c = document.querySelector(" + json.dumps(COMPOSER) + "); return c ? (c.innerText || c.textContent || '').trim() : ''; })()"))

    def error_factory(last, timeout):
        raise PreconditionError("Send could not be verified: composer still contains text.")

    poll_until(factory, lambda r: not r, timeout=timeout, interval=interval, sleeper=sleeper, error_factory=error_factory)
    return {"sent": True, "chat": verified_chat, "length": len(text or "")}
