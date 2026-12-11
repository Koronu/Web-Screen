"""Data classes describing options and results of a Web-Screen run."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .errors import (
    ConfigurationError,
    UnsupportedFormatError,
)
from .utils import SUPPORTED_FORMATS, utc_now_iso

__all__ = [
    "BrowserOptions",
    "ShotOptions",
    "TargetResult",
    "RunSummary",
]


@dataclass
class BrowserOptions:
    """How the browser context is created for every target."""

    viewport_width: int = 1280
    viewport_height: int = 720
    user_agent: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    cookies: List[Dict[str, str]] = field(default_factory=list)
    proxy: Optional[str] = None
    device: Optional[str] = None
    dark_mode: bool = False
    locale: Optional[str] = None
    timezone: Optional[str] = None
    ignore_https_errors: bool = False
    javascript_enabled: bool = True

    def validate(self) -> None:
        if not 16 <= self.viewport_width <= 3840:
            raise ConfigurationError(
                f"viewport width {self.viewport_width} out of range",
                hint="width must be between 16 and 3840 pixels",
            )
        if not 16 <= self.viewport_height <= 2160:
            raise ConfigurationError(
                f"viewport height {self.viewport_height} out of range",
                hint="height must be between 16 and 2160 pixels",
            )


@dataclass
class ShotOptions:
    """What kind of screenshot to take for every target."""

    format: str = "png"
    quality: Optional[int] = None  # jpeg / webp only, 1..100
    full_page: bool = False
    wait_ms: int = 0  # extra settle time after load
    wait_for: Optional[str] = None  # CSS selector to await before shooting
    element: Optional[str] = None  # CSS selector of a single element to shoot
    timeout_s: float = 30.0
    retries: int = 1  # extra attempts after the first try
    omit_background: bool = False  # transparent PNG backgrounds

    def validate(self) -> None:
        if self.format not in SUPPORTED_FORMATS:
            raise UnsupportedFormatError(self.format, SUPPORTED_FORMATS)
        if self.quality is not None and not 1 <= self.quality <= 100:
            raise ConfigurationError(
                f"quality {self.quality} out of range",
                hint="quality must be between 1 and 100",
            )
        if not 0.1 <= self.timeout_s <= 600:
            raise ConfigurationError(
                f"timeout {self.timeout_s}s out of range",
                hint="timeout must be between 0.1 and 600 seconds",
            )
        if not 0 <= self.retries <= 10:
            raise ConfigurationError(
                f"retries {self.retries} out of range",
                hint="retries must be between 0 and 10",
            )
        if self.wait_ms < 0 or self.wait_ms > 60_000:
            raise ConfigurationError(
                f"wait {self.wait_ms}ms out of range",
                hint="wait must be between 0 and 60000 milliseconds",
            )

    @property
    def timeout_ms(self) -> float:
        return self.timeout_s * 1000


@dataclass
class TargetResult:
    """Outcome of capturing a single URL."""

    url: str
    ok: bool
    output: Optional[str] = None  # screenshot file path
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    hint: Optional[str] = None
    http_status: Optional[int] = None
    page_title: Optional[str] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    file_size: Optional[int] = None
    duration_ms: int = 0
    attempts: int = 1
    timestamp: str = field(default_factory=utc_now_iso)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RunSummary:
    """Aggregated outcome of a whole run."""

    started_at: str = field(default_factory=utc_now_iso)
    finished_at: Optional[str] = None
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    results: List[TargetResult] = field(default_factory=list)
    version: str = ""

    def add(self, result: TargetResult) -> None:
        self.results.append(result)
        self.total += 1
        if result.ok:
            self.succeeded += 1
        else:
            self.failed += 1

    def finish(self, version: str = "") -> None:
        self.finished_at = utc_now_iso()
        self.version = version

    @property
    def exit_code(self) -> int:
        """0 all good, 1 partial failure, 2 total failure."""
        if self.total == 0 or self.failed == self.total:
            return 2
        if self.failed:
            return 1
        return 0

    def as_dict(self) -> dict:
        return {
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "total": self.total,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "version": self.version,
            "results": [r.as_dict() for r in self.results],
        }
