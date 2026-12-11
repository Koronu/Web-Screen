"""Small helpers used across Web-Screen.

This module intentionally depends only on the standard library (plus the
package's own :mod:`webscreen.errors`) so it stays fast to import and easy
to unit-test.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .errors import ConfigurationError, InvalidURLError, OutputError

__all__ = [
    "SUPPORTED_FORMATS",
    "DEFAULT_FILENAME_TEMPLATE",
    "supports_color",
    "colorize",
    "setup_logging",
    "validate_url",
    "sanitize_filename",
    "url_to_filename",
    "ensure_output_dir",
    "unique_path",
    "parse_headers",
    "parse_cookies",
    "parse_proxy",
    "read_urls_from_file",
    "utc_now_iso",
    "human_size",
    "truncate_text",
    "read_image_size",
]

SUPPORTED_FORMATS = ("png", "jpeg", "webp")
DEFAULT_FILENAME_TEMPLATE = "{index:03d}_{host}_{path}"

_UNSAFE_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MULTI_DASH = re.compile(r"[-\s]+")

# ---------------------------------------------------------------------------
# terminal colors / logging
# ---------------------------------------------------------------------------

_ANSI = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "red": "\033[31m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "blue": "\033[34m",
    "magenta": "\033[35m",
    "cyan": "\033[36m",
    "gray": "\033[90m",
}


def supports_color(stream=None) -> bool:
    """True when *stream* is a terminal that understands ANSI colors."""
    stream = stream or sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()


def colorize(text: str, color: str, enabled: bool = True) -> str:
    """Wrap *text* in an ANSI color escape when *enabled*."""
    if not enabled or color not in _ANSI:
        return text
    return f"{_ANSI[color]}{text}{_ANSI['reset']}"


class _ColorFormatter(logging.Formatter):
    def __init__(self, use_color: bool):
        super().__init__("%(levelname).1s %(message)s")
        self._use_color = use_color

    _LEVEL_COLORS = {
        logging.DEBUG: "gray",
        logging.INFO: "reset",
        logging.WARNING: "yellow",
        logging.ERROR: "red",
    }

    def format(self, record: logging.LogRecord) -> str:
        text = record.getMessage()
        color = self._LEVEL_COLORS.get(record.levelno, "reset")
        if color == "reset":
            return text
        return colorize(text, color, self._use_color)


def setup_logging(
    verbose: bool = False, quiet: bool = False, no_color: bool = False
) -> logging.Logger:
    """Configure the package logger and return it."""
    logger = logging.getLogger("webscreen")
    logger.handlers.clear()
    logger.propagate = False
    if quiet:
        logger.setLevel(logging.ERROR)
    elif verbose:
        logger.setLevel(logging.DEBUG)
    else:
        logger.setLevel(logging.INFO)

    handler = logging.StreamHandler(stream=sys.stderr)
    use_color = supports_color(sys.stderr) and not no_color
    if use_color:
        handler.setFormatter(_ColorFormatter(use_color=True))
    else:
        handler.setFormatter(logging.Formatter("%(levelname).1s %(message)s"))
    logger.addHandler(handler)
    return logger


# ---------------------------------------------------------------------------
# URL handling
# ---------------------------------------------------------------------------


def validate_url(raw: str) -> str:
    """Normalize *raw* into a clean http(s) URL or raise :class:`InvalidURLError`.

    A scheme-less value such as ``example.com`` is treated as
    ``https://example.com``; anything that is not http(s), has no host, or
    contains whitespace is rejected.
    """
    if raw is None:
        raise InvalidURLError("", "empty target")
    url = raw.strip()
    if not url:
        raise InvalidURLError(raw, "empty target")
    if any(ch.isspace() for ch in url):
        raise InvalidURLError(raw, "contains whitespace")
    if "://" not in url:
        url = "https://" + url
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise InvalidURLError(raw, f"unsupported scheme {parts.scheme!r}")
    if not parts.hostname:
        raise InvalidURLError(raw, "missing host name")
    try:
        parts.port
    except ValueError:
        raise InvalidURLError(raw, "invalid port") from None
    return urllib.parse.urlunsplit(parts)


# ---------------------------------------------------------------------------
# file naming
# ---------------------------------------------------------------------------


def sanitize_filename(name: str, max_len: int = 150) -> str:
    """Make *name* safe to use as a file name on common filesystems."""
    cleaned = _UNSAFE_FILENAME_CHARS.sub("-", name)
    cleaned = _MULTI_DASH.sub("-", cleaned).strip("-. ")
    if not cleaned:
        cleaned = "untitled"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip("-. ")
    return cleaned


def url_to_filename(
    url: str,
    template: str = DEFAULT_FILENAME_TEMPLATE,
    index: int = 1,
    total: int = 1,
) -> str:
    """Build a (not yet sanitized) file-name stem for *url*.

    Supported template tokens: ``{index}``, ``{total}``, ``{host}``,
    ``{path}``, ``{date}``, ``{time}``, ``{timestamp}``.
    """
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "site").lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path.strip("/")
    path = path.replace("/", "-")[:60] or "root"
    now = datetime.now()
    stem = template.format(
        index=index,
        total=total,
        host=host,
        path=path,
        date=now.strftime("%Y%m%d"),
        time=now.strftime("%H%M%S"),
        timestamp=int(time.time()),
    )
    return sanitize_filename(stem)


def ensure_output_dir(path: Path) -> Path:
    """Create *path* (and parents) if needed, or raise :class:`OutputError`."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        if not os.access(path, os.W_OK):
            raise PermissionError(f"directory is not writable: {path}")
    except OSError as exc:
        raise OutputError(f"cannot use output directory {path}: {exc}") from exc
    return path


def unique_path(path: Path) -> Path:
    """Return *path* with a numeric suffix if it already exists.

    ``shot.png`` becomes ``shot-2.png``, ``shot-3.png`` and so on.
    """
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for n in range(2, 1000):
        candidate = path.with_name(f"{stem}-{n}{suffix}")
        if not candidate.exists():
            return candidate
    raise OutputError(f"could not find a free file name for {path}")


# ---------------------------------------------------------------------------
# option parsing
# ---------------------------------------------------------------------------


def parse_headers(items: List[str]) -> Dict[str, str]:
    """Parse repeated ``Name: Value`` strings into a dict."""
    headers: Dict[str, str] = {}
    for item in items:
        if ":" not in item:
            raise ConfigurationError(
                f"malformed header {item!r}", hint='headers use "Name: Value" form'
            )
        name, _, value = item.partition(":")
        name, value = name.strip(), value.strip()
        if not name or not value:
            raise ConfigurationError(
                f"malformed header {item!r}", hint='headers use "Name: Value" form'
            )
        headers[name] = value
    return headers


def parse_cookies(items: List[str]) -> List[Dict[str, str]]:
    """Parse repeated ``name=value`` strings into Playwright cookie dicts.

    Only ``name`` and ``value`` are returned here; the target origin URL is
    attached at capture time (Playwright rejects cookies carrying both
    ``url`` and ``path``).
    """
    cookies: List[Dict[str, str]] = []
    for item in items:
        if "=" not in item:
            raise ConfigurationError(
                f"malformed cookie {item!r}", hint='cookies use "name=value" form'
            )
        name, _, value = item.partition("=")
        name, value = name.strip(), value.strip()
        if not name:
            raise ConfigurationError(
                f"malformed cookie {item!r}", hint="cookie name may not be empty"
            )
        cookies.append({"name": name, "value": value})
    return cookies


def parse_proxy(server: str) -> str:
    """Validate a proxy server URL (http/https/socks4/socks5)."""
    parts = urllib.parse.urlsplit(server.strip())
    if parts.scheme not in ("http", "https", "socks4", "socks5"):
        raise ConfigurationError(
            f"unsupported proxy {server!r}",
            hint="proxy must look like http://host:port or socks5://host:port",
        )
    if not parts.hostname:
        raise ConfigurationError(
            f"unsupported proxy {server!r}", hint="proxy host is missing"
        )
    return server.strip()


def read_urls_from_file(path: Path) -> List[str]:
    """Read newline-separated targets from *path*.

    Blank lines and ``#`` comments are ignored.  Raises
    :class:`OutputError` when the file cannot be read and
    :class:`ConfigurationError` when it contains no usable targets.
    """
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise OutputError(f"cannot read URL file {path}: {exc}") from exc
    urls = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        urls.append(stripped)
    if not urls:
        raise ConfigurationError(
            f"no usable targets found in {path}",
            hint="one URL per line; lines starting with # are ignored",
        )
    return urls


# ---------------------------------------------------------------------------
# formatting / introspection
# ---------------------------------------------------------------------------


def utc_now_iso() -> str:
    """Current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def human_size(num_bytes: Optional[int]) -> str:
    """Format a byte count as a short human-readable string."""
    if num_bytes is None:
        return "-"
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def truncate_text(text: Optional[str], width: int = 60) -> str:
    """Collapse whitespace and cut *text* to *width* characters."""
    if not text:
        return ""
    collapsed = " ".join(str(text).split())
    if len(collapsed) <= width:
        return collapsed
    return collapsed[: max(0, width - 1)] + "…"


def read_image_size(path: Path) -> Optional[tuple]:
    """Return ``(width, height)`` for a PNG/JPEG/WebP file without PIL.

    Returns ``None`` when the header cannot be parsed; this is only used for
    reporting, so a miss is never fatal.
    """
    try:
        with path.open("rb") as fh:
            head = fh.read(64)
            if head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR":
                import struct

                w, h = struct.unpack(">II", head[16:24])
                return w, h
            if head.startswith(b"\xff\xd8"):  # JPEG
                return _jpeg_size(path)
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                return _webp_size(path)
    except OSError:
        return None
    return None


def _jpeg_size(path: Path) -> Optional[tuple]:
    import struct

    with path.open("rb") as fh:
        data = fh.read()
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        i += 2 + seg_len
    return None


def _webp_size(path: Path) -> Optional[tuple]:
    import struct

    with path.open("rb") as fh:
        data = fh.read(40)
    if len(data) < 30:
        return None
    chunk = data[12:16]
    if chunk == b"VP8X":
        # 24-bit little-endian (value - 1) canvas size at offsets 24 and 27
        w = int.from_bytes(data[24:27], "little") + 1
        h = int.from_bytes(data[27:30], "little") + 1
        return w, h
    if chunk == b"VP8 ":
        w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        return w, h
    if chunk == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return w, h
    return None
