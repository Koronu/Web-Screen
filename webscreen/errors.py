"""Exception hierarchy for Web-Screen.

Every error carries a stable machine-readable ``code`` and an optional
human-readable ``hint`` so the CLI can print actionable messages instead of
raw tracebacks.  Application code should catch the base :class:`WebScreenError`.
"""

from __future__ import annotations

from typing import Optional

__all__ = [
    "WebScreenError",
    "ConfigurationError",
    "InvalidURLError",
    "UnsupportedFormatError",
    "BrowserLaunchError",
    "OutputError",
    "NavigationError",
    "PageTimeoutError",
    "ElementNotFoundError",
    "ScreenshotError",
]


class WebScreenError(Exception):
    """Base class for every error raised (or reported) by Web-Screen."""

    code = "WEBSCREEN_ERROR"
    hint = ""

    def __init__(self, message: str, *, hint: str = "", code: Optional[str] = None):
        super().__init__(message)
        self.message = message
        if hint:
            self.hint = hint
        if code:
            self.code = code

    def __str__(self) -> str:
        text = self.message
        if self.hint:
            text = f"{text} ({self.hint})"
        return text

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "hint": self.hint}


class ConfigurationError(WebScreenError):
    """Invalid combination of CLI options, unreadable file or bad value."""

    code = "CONFIG_ERROR"


class InvalidURLError(WebScreenError):
    """The provided target is not a usable http(s) URL."""

    code = "INVALID_URL"

    def __init__(self, url: str, reason: str = "missing scheme"):
        super().__init__(
            f"invalid URL {url!r}: {reason}",
            hint="targets must be http:// or https:// URLs",
        )


class UnsupportedFormatError(WebScreenError):
    """Requested image format is not supported."""

    code = "UNSUPPORTED_FORMAT"

    def __init__(self, fmt: str, supported: tuple):
        super().__init__(
            f"unsupported image format {fmt!r}",
            hint=f"supported formats: {', '.join(supported)}",
        )


class BrowserLaunchError(WebScreenError):
    """Chromium could not be started."""

    code = "BROWSER_LAUNCH_FAILED"

    def __init__(self, detail: str = ""):
        message = "failed to launch Chromium browser"
        if detail:
            message = f"{message}: {detail}"
        super().__init__(message, hint="run: python -m playwright install chromium")


class OutputError(WebScreenError):
    """Filesystem problem while writing screenshots, reports or lists."""

    code = "OUTPUT_ERROR"


class NavigationError(WebScreenError):
    """The page failed to load (DNS, TLS, connection reset, HTTP >= 400)."""

    code = "NAVIGATION_FAILED"

    def __init__(self, url: str, status: Optional[int] = None, detail: str = ""):
        bits = [f"failed to load {url}"]
        if status is not None:
            bits.append(f"(HTTP {status})")
        if detail:
            bits.append(f": {detail}")
        super().__init__(" ".join(bits))


class PageTimeoutError(WebScreenError):
    """The page took longer than the configured timeout to load."""

    code = "PAGE_TIMEOUT"

    def __init__(self, url: str, timeout_s: float):
        super().__init__(
            f"timed out after {timeout_s:g}s while loading {url}",
            hint="raise --timeout if the site is slow",
        )


class ElementNotFoundError(WebScreenError):
    """A required CSS selector matched no element on the page."""

    code = "ELEMENT_NOT_FOUND"

    def __init__(self, selector: str, url: str = ""):
        where = f" on {url}" if url else ""
        super().__init__(
            f"element {selector!r} not found{where}",
            hint="check the selector or add --wait-for",
        )


class ScreenshotError(WebScreenError):
    """The page loaded but capturing the screenshot itself failed."""

    code = "SCREENSHOT_FAILED"
