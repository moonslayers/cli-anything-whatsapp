from typing import Any, Optional, Protocol, TypedDict


class PageFacade(Protocol):
    poll_timeout: float
    poll_interval: float
    sleeper: Any

    def evaluate(self, js: str, url: Optional[str] = None) -> Any: ...
    def click(self, selector: str, url: Optional[str] = None) -> Any: ...
    def fill(self, selector: str, value: str, url: Optional[str] = None) -> Any: ...
    def type_text(self, text: str, url: Optional[str] = None) -> Any: ...
    def keys(self, keys: str, url: Optional[str] = None) -> Any: ...
    def wait(
        self,
        selector: Optional[str] = None,
        *,
        seconds: Optional[float] = None,
        timeout_ms: Optional[int] = None,
        url: Optional[str] = None,
    ) -> Any: ...


class RawChatRow(TypedDict, total=False):
    index: int
    name: str
    last_message: str
    unread: int
    _row: str
    _is_row: bool
    _archived: bool
    _has_title: bool


class RawMessage(TypedDict, total=False):
    pre: str
    metaText: str
    align: str
    tail: str
    rightAligned: bool
    idPrefix: str
    texts: list[str]
    emojis: list[str]
    hasMedia: bool
