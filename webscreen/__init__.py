"""Web-Screen — take screenshots of web pages from the command line."""

from .errors import WebScreenError  # noqa: F401  (re-exported for embedders)
from .models import BrowserOptions, RunSummary, ShotOptions, TargetResult  # noqa: F401

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "WebScreenError",
    "BrowserOptions",
    "ShotOptions",
    "TargetResult",
    "RunSummary",
]
