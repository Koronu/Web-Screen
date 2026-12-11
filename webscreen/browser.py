"""Playwright-powered browser session.

One :class:`BrowserSession` owns a single Chromium instance; each capture
gets a fresh browser context so cookies, user agents and device emulation
never leak between targets.  Errors are classified into the
:mod:`webscreen.errors` hierarchy instead of being raised raw, which lets
the engine retry transient failures and keep going on permanent ones.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Callable, Optional

from playwright.async_api import (
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
)

from . import __version__
from .errors import (
    BrowserLaunchError,
    ElementNotFoundError,
    NavigationError,
    PageTimeoutError,
    ScreenshotError,
    WebScreenError,
)
from .models import BrowserOptions, ShotOptions, TargetResult
from .utils import (
    read_image_size,
    unique_path,
    url_to_filename,
)

__all__ = ["BrowserSession", "supports_device"]

# Keys of a playwright device preset that can be handed to new_context().
_DEVICE_KEYS = (
    "viewport",
    "user_agent",
    "device_scale_factor",
    "is_mobile",
    "has_touch",
)


def supports_device(name: str, devices: dict) -> bool:
    return name in devices


def _first_line(text: str, limit: int = 160) -> str:
    line = str(text).strip().splitlines()[0] if text.strip() else ""
    return line[:limit]


# Chromium network error codes → plain-English explanations.
_NET_ERROR_LABELS = (
    ("net::ERR_NAME_NOT_RESOLVED", "DNS lookup failed"),
    ("net::ERR_CONNECTION_REFUSED", "connection refused"),
    ("net::ERR_CONNECTION_TIMED_OUT", "connection timed out"),
    ("net::ERR_CONNECTION_RESET", "connection reset"),
    ("net::ERR_CONNECTION_CLOSED", "connection closed"),
    ("net::ERR_HTTPS_PROTOCOL_ERROR", "TLS/protocol error"),
    ("net::ERR_CERT_", "certificate error"),
    ("net::ERR_ACCESS_DENIED", "access denied"),
    ("net::ERR_PROXY_", "proxy failure"),
    ("net::ERR_ABORTED", "request aborted"),
)


def _explain_net_error(message: str) -> Optional[str]:
    for needle, label in _NET_ERROR_LABELS:
        start = message.find(needle)
        if start != -1:
            code = message[start:].split()[0].rstrip("at")
            return f"{label} [{code}]"
    return None


class BrowserSession:
    """Async context manager wrapping one Chromium instance."""

    def __init__(self, browser_opts: BrowserOptions):
        self._opts = browser_opts
        self._pw = None
        self._browser = None

    async def __aenter__(self) -> "BrowserSession":
        try:
            self._pw = await async_playwright().start()
            launch_kwargs = {}
            if self._opts.proxy:
                launch_kwargs["proxy"] = {"server": self._opts.proxy}
            try:
                self._browser = await self._pw.chromium.launch(**launch_kwargs)
            except PlaywrightError as exc:
                # Common containers (CI, sandboxes) lack the Chromium sandbox;
                # retry once with relaxed flags before giving up.
                try:
                    self._browser = await self._pw.chromium.launch(
                        args=["--no-sandbox", "--disable-dev-shm-usage"],
                        **launch_kwargs,
                    )
                except PlaywrightError:
                    raise BrowserLaunchError(_first_line(str(exc))) from None
        except BrowserLaunchError:
            await self._cleanup()
            raise
        except Exception as exc:  # playwright missing, broken install, ...
            await self._cleanup()
            raise BrowserLaunchError(_first_line(str(exc))) from None
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self._cleanup()

    async def _cleanup(self) -> None:
        if self._browser is not None:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._pw is not None:
            try:
                await self._pw.stop()
            except Exception:
                pass
            self._pw = None

    # -- capture ------------------------------------------------------------

    async def capture(
        self,
        url: str,
        shot: ShotOptions,
        output_dir: Path,
        filename_template: str,
        index: int,
        total: int,
        overwrite: bool = True,
        on_retry: Optional[Callable[[int, str], None]] = None,
    ) -> TargetResult:
        """Capture one URL, retrying transient failures.

        Never raises for target-specific problems: failures come back as an
        unsuccessful :class:`TargetResult` so a batch always runs to the end.
        """
        started = time.monotonic()
        attempts_allowed = shot.retries + 1
        last_error: Optional[WebScreenError] = None

        for attempt in range(1, attempts_allowed + 1):
            try:
                result = await self._attempt(url, shot, output_dir,
                                             filename_template, index,
                                             total, overwrite, attempt)
                result.duration_ms = int((time.monotonic() - started) * 1000)
                return result
            except (ElementNotFoundError, NavigationError, PageTimeoutError,
                    ScreenshotError) as err:
                last_error = err
                if attempt < attempts_allowed:
                    if on_retry is not None:
                        on_retry(attempt, err.message)
                    await asyncio.sleep(min(1.0 * attempt, 3.0))

        assert last_error is not None
        return TargetResult(
            url=url,
            ok=False,
            error_code=last_error.code,
            error_message=last_error.message,
            hint=last_error.hint,
            attempts=attempts_allowed,
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    async def _attempt(
        self,
        url: str,
        shot: ShotOptions,
        output_dir: Path,
        filename_template: str,
        index: int,
        total: int,
        overwrite: bool,
        attempt: int,
    ) -> TargetResult:
        context = await self._new_context()
        try:
            if self._opts.cookies:
                # Playwright forbids combining `url` and `path` on one cookie;
                # we scope cookies to the target origin via `url`.
                cookie_origin = "/".join(url.split("/", 3)[:3])
                await context.add_cookies(
                    [
                        {"name": c["name"], "value": c["value"], "url": cookie_origin}
                        for c in self._opts.cookies
                    ]
                )
            page = await context.new_page()

            response = await page.goto(
                url, wait_until="domcontentloaded", timeout=shot.timeout_ms
            )

            # Give the page a chance to reach full "load", but don't fail
            # just because a slow asset never finishes.
            try:
                await page.wait_for_load_state("load", timeout=shot.timeout_ms)
            except PlaywrightTimeoutError:
                pass

            if shot.wait_for:
                try:
                    await page.wait_for_selector(
                        shot.wait_for, state="visible", timeout=shot.timeout_ms
                    )
                except PlaywrightTimeoutError:
                    raise ElementNotFoundError(shot.wait_for, url) from None

            if shot.wait_ms:
                await asyncio.sleep(shot.wait_ms / 1000)

            status = response.status if response is not None else None
            if status is not None and status >= 400:
                raise NavigationError(url, status)

            title = await page.title()

            stem = url_to_filename(url, filename_template, index, total)
            out_path = output_dir / f"{stem}.{shot.format}"
            if not overwrite:
                out_path = unique_path(out_path)

            screenshot_kwargs = {
                "path": str(out_path),
                "type": shot.format,
            }
            if shot.format in ("jpeg", "webp") and shot.quality is not None:
                screenshot_kwargs["quality"] = shot.quality
            if shot.format == "png" and shot.omit_background:
                screenshot_kwargs["omit_background"] = True

            try:
                if shot.element:
                    locator = page.locator(shot.element)
                    if await locator.count() == 0:
                        raise ElementNotFoundError(shot.element, url)
                    await locator.first.screenshot(**screenshot_kwargs)
                else:
                    screenshot_kwargs["full_page"] = shot.full_page
                    await page.screenshot(**screenshot_kwargs)
            except ElementNotFoundError:
                raise
            except PlaywrightTimeoutError as exc:
                raise self._classify(exc, url, shot) from None
            except PlaywrightError as exc:
                raise self._classify(exc, url, shot) from None

            width, height = read_image_size(out_path)
            return TargetResult(
                url=url,
                ok=True,
                output=str(out_path),
                http_status=status,
                page_title=title,
                image_width=width,
                image_height=height,
                file_size=out_path.stat().st_size,
                attempts=attempt,
            )
        except PlaywrightError as exc:
            raise self._classify(exc, url, shot) from None
        finally:
            try:
                await context.close()
            except Exception:
                pass

    # -- internals ----------------------------------------------------------

    async def _new_context(self):
        opts = self._opts
        kwargs = {
            "viewport": {
                "width": opts.viewport_width,
                "height": opts.viewport_height,
            },
            "ignore_https_errors": opts.ignore_https_errors,
            "java_script_enabled": opts.javascript_enabled,
            "color_scheme": "dark" if opts.dark_mode else "light",
        }
        if opts.user_agent:
            kwargs["user_agent"] = opts.user_agent
        if opts.headers:
            kwargs["extra_http_headers"] = dict(opts.headers)
        if opts.locale:
            kwargs["locale"] = opts.locale
        if opts.timezone:
            kwargs["timezone_id"] = opts.timezone
        if opts.device:
            devices = self._pw.devices
            if not supports_device(opts.device, devices):
                from .errors import ConfigurationError

                sample = ", ".join(sorted(devices)[:6])
                raise ConfigurationError(
                    f"unknown device preset {opts.device!r}",
                    hint=f"see --list-devices (examples: {sample})",
                )
            for key in _DEVICE_KEYS:
                if key in devices[opts.device]:
                    kwargs[key] = devices[opts.device][key]
            # explicit CLI values win over the preset
            if opts.user_agent:
                kwargs["user_agent"] = opts.user_agent
            if opts.viewport_width != 1280 or opts.viewport_height != 720:
                kwargs["viewport"] = {
                    "width": opts.viewport_width,
                    "height": opts.viewport_height,
                }
        return await self._browser.new_context(**kwargs)

    def _classify(self, exc: Exception, url: str, shot: ShotOptions) -> WebScreenError:
        message = _first_line(str(exc))
        if isinstance(exc, PlaywrightTimeoutError):
            if shot.wait_for and shot.wait_for in str(exc):
                return ElementNotFoundError(shot.wait_for, url)
            return PageTimeoutError(url, shot.timeout_s)
        net_explained = _explain_net_error(str(exc))
        if net_explained:
            if "TIMED_OUT" in net_explained:
                return PageTimeoutError(url, shot.timeout_s)
            return NavigationError(url, detail=net_explained)
        if "Timeout exceeded" in message:
            return PageTimeoutError(url, shot.timeout_s)
        return ScreenshotError(f"{url}: {message}")
