"""Semantic selectors for WhatsApp Web DOM. Avoid obfuscated class names.

Verified against current WhatsApp Web (2026): chat rows are ARIA rows with
``data-testid="list-item-N"``; the archived-chats entry is a button living in
``[data-testid*="archived"]`` and is not a chat row. Message direction is not
exposed as ``message-in``/``message-out`` classes anymore; the adapters derive
it from bubble alignment and ``tail-in``/``tail-out`` plus per-message metadata.
"""

# State detection
QR_SCREEN = '[data-testid="qrcode"]'
LOADING = '[data-testid="loading"]'
PROGRESS_BAR = '[data-testid="progress-bar"]'
LANDING_WRAPPER = '[data-testid="landing-wrapper"]'
MAIN_APP = '#app, [role="application"]'
CHAT_LIST = '#pane-side, [data-testid="chat-list"], [aria-label*="Chats"]'
CONVERSATION = '#main, [data-testid="conversation-panel"], [role="region"]'

# Chat list items
CHAT_ITEM = '#pane-side [role="row"][data-testid^="list-item-"]'
CHAT_FRAME = '[data-testid="cell-frame-container"]'
CHAT_FRAME_PRIMARY_DETAIL = '[data-testid="cell-frame-primary-detail"]'
CHAT_TITLE = '[data-testid="cell-frame-title"]'
CHAT_SECONDARY = '[data-testid="cell-frame-secondary"]'
CHAT_TIMESTAMP = '[data-testid="chat-list-timestamp"]'
LAST_MESSAGE = '[data-testid="last-message"]'
ARCHIVED_ENTRY = '[data-testid*="archived"]'
UNREAD_BADGE = '[data-testid="icon-unread-count"]'

# Conversation header (active chat identification)
CONVERSATION_HEADER_TITLE = '[data-testid="conversation-info-header-chat-title"]'
CONVERSATION_HEADER_TITLE_NAME = '[data-testid="conversation-info-header-chat-title-name"]'
CONVERSATION_HEADER_SEARCH = '[data-testid="conversation-header-search"]'

# Composer
COMPOSER = 'div[contenteditable="true"][data-tab], [data-testid="conversation-compose-box-input"]'
SEND_BTN = 'button[aria-label*="Send"], [data-testid="send"], [data-icon="send"]'

# Search (real WhatsApp search UI, not local DOM filtering).
# Global sidebar search: a real <input role="textbox"> inside a structural
# container (locale independent; the placeholder/aria label is localized).
GLOBAL_SEARCH_INPUT = '[data-testid="chat-list-search-container"] input[role="textbox"], #side input[role="textbox"]'
GLOBAL_SEARCH_NO_RESULTS = '[data-testid="search-no-chats-or-contacts-container"]'
GLOBAL_SEARCH_CHAT_LIST = '[data-testid="chat-list"]'
GLOBAL_SEARCH_MESSAGE_ROW = '[data-testid^="chatlist-message-"]'
TEXT_HIGHLIGHT = '[data-testid="text-highlight"]'
# In-chat search drawer (right drawer opened from the conversation header).
IN_CHAT_SEARCH_INPUT = '[data-testid="drawer-right"] input[role="textbox"]'
IN_CHAT_SEARCH_MESSAGE_LIST = '[data-testid="chat-search-message-list"]'
IN_CHAT_SEARCH_NO_RESULTS = '[data-testid="search-no-messages-container"]'
# The header search button has no data-testid today: match its accessible
# label (EN required, ES fallback + a few common locales).
IN_CHAT_SEARCH_BUTTON_LABELS = (
    "Search",
    "Buscar",
    "Suche",
    "Rechercher",
    "Cerca",
    "Pesquisar",
    "Ara",
    "Cari",
    "Zoeken",
    "Sök",
    "Søk",
    "Haku",
    "Поиск",
    "搜索",
    "搜尋",
    "検索",
    "검색",
    "Tìm kiếm",
    "ค้นหา",
    "חיפוש",
    "بحث",
    "खोजें",
)
# Back-compat names kept for callers that imported the old constants.

SEARCH_RESULT = '[data-testid="cell-frame-container"]'

# Generic attribute selector (any element carrying a data-testid).
ANY_TESTID = "[data-testid]"
# Message bubbles
MESSAGE_ITEM = '[data-testid="msg-container"]'
MESSAGE_PRE = "[data-pre-plain-text]"
MESSAGE_META = '[data-testid="msg-meta"]'
MESSAGE_IN_TAIL = '[data-testid="tail-in"]'
MESSAGE_OUT_TAIL = '[data-testid="tail-out"]'
QUOTED_MESSAGE = '[data-testid="quoted-message"]'
MESSAGE_TEXT = '[data-testid="selectable-text"], .selectable-text'
MESSAGE_YOURSELF_ROW = '[data-testid="message-yourself-row"]'
LAST_MSG_STATUS = '[data-testid="last-msg-status"]'
IN_CHAT_SEARCH_DRAWER = '[data-testid="drawer-right"]'
CONV_MSG_PREFIX = '[data-testid^="conv-msg-"]'
IMAGE_THUMB = '[data-testid*="image-thumb"]'
LINK_PREVIEW = '[data-testid*="link-preview"]'
LINK_PREVIEW_TITLE = '[data-testid="link-preview-title"]'
URL_ELEMENT = '[data-testid="url-element"]'


__all__ = [
    "QR_SCREEN",
    "LOADING",
    "MAIN_APP",
    "CHAT_LIST",
    "CONVERSATION",
    "CHAT_ITEM",
    "CHAT_FRAME",
    "CHAT_TITLE",
    "CHAT_SECONDARY",
    "ARCHIVED_ENTRY",
    "UNREAD_BADGE",
    "CONVERSATION_HEADER_TITLE",
    "CONVERSATION_HEADER_TITLE_NAME",
    "COMPOSER",
    "SEND_BTN",
    "GLOBAL_SEARCH_INPUT",
    "GLOBAL_SEARCH_NO_RESULTS",
    "GLOBAL_SEARCH_CHAT_LIST",
    "GLOBAL_SEARCH_MESSAGE_ROW",
    "IN_CHAT_SEARCH_INPUT",
    "IN_CHAT_SEARCH_MESSAGE_LIST",
    "IN_CHAT_SEARCH_NO_RESULTS",
    "IN_CHAT_SEARCH_BUTTON_LABELS",
    "SEARCH_RESULT",
    "MESSAGE_ITEM",
    "MESSAGE_PRE",
    "MESSAGE_META",
    "MESSAGE_IN_TAIL",
    "MESSAGE_OUT_TAIL",
    "QUOTED_MESSAGE",
    "MESSAGE_TEXT",
    "PROGRESS_BAR",
    "LANDING_WRAPPER",
    "CHAT_FRAME_PRIMARY_DETAIL",
    "CHAT_TIMESTAMP",
    "LAST_MESSAGE",
    "CONVERSATION_HEADER_SEARCH",
    "MESSAGE_YOURSELF_ROW",
    "LAST_MSG_STATUS",
    "IN_CHAT_SEARCH_DRAWER",
    "TEXT_HIGHLIGHT",
    "CONV_MSG_PREFIX",
    "IMAGE_THUMB",
    "LINK_PREVIEW",
    "LINK_PREVIEW_TITLE",
    "URL_ELEMENT",
    "ANY_TESTID",
]
