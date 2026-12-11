"""Command-line interface for Web-Screen.

Exit codes
----------
0  every target captured
1  partial failure (some targets failed)
2  total failure (all targets failed) or command-line parse error (argparse)
3  usage / configuration error (bad option values, unreadable files)
130 interrupted by the user (Ctrl-C)
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .core import ScreenshotEngine
from .errors import ConfigurationError, WebScreenError
from .models import BrowserOptions, ShotOptions
from .reporter import Reporter
from .utils import (
    DEFAULT_FILENAME_TEMPLATE,
    SUPPORTED_FORMATS,
    parse_cookies,
    parse_headers,
    parse_proxy,
    read_urls_from_file,
    setup_logging,
    validate_url,
)

EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_FAILED = 2
EXIT_CONFIG = 3
EXIT_INTERRUPTED = 130

PROGRAM = "webscreen"

_EPILOG = """examples:
  webscreen https://example.com
  webscreen example.com https://github.com --full-page -o shots
  webscreen --file urls.txt --concurrency 4 --format jpeg --quality 85
  webscreen https://example.com --device "iPhone 13" --dark-mode
  webscreen https://example.com --element "#main" --wait-for ".content"
  webscreen --list-devices
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="Take screenshots of web pages from the command line.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "urls",
        nargs="*",
        metavar="URL",
        help="one or more http(s) targets (scheme optional)",
    )

    io = parser.add_argument_group("input / output")
    io.add_argument(
        "-f", "--file", metavar="FILE",
        help="read targets from a file, one URL per line (# comments ok)",
    )
    io.add_argument(
        "-o", "--output", metavar="DIR", default="screenshots",
        help="output directory (default: %(default)s)",
    )
    io.add_argument(
        "--filename-template", metavar="TPL", default=DEFAULT_FILENAME_TEMPLATE,
        help="file name template; tokens: {index} {total} {host} {path} {date} "
             "{time} {timestamp} (default: %(default)s)",
    )
    io.add_argument(
        "--no-overwrite", action="store_true",
        help="never overwrite existing files; add -2, -3… suffixes instead",
    )
    io.add_argument(
        "--report", metavar="FILE",
        help="write a JSON report of the whole run to FILE",
    )

    shot = parser.add_argument_group("screenshot")
    shot.add_argument(
        "--format", choices=SUPPORTED_FORMATS, default="png",
        help="image format (default: %(default)s)",
    )
    shot.add_argument(
        "--quality", type=int, metavar="1-100",
        help="image quality for jpeg/webp (default: 80)",
    )
    shot.add_argument(
        "--full-page", action="store_true",
        help="capture the whole scrollable page instead of the viewport",
    )
    shot.add_argument(
        "--element", metavar="SELECTOR",
        help="screenshot only the first element matching this CSS selector",
    )
    shot.add_argument(
        "--wait-for", metavar="SELECTOR",
        help="wait until this CSS selector is visible before shooting",
    )
    shot.add_argument(
        "--wait", type=float, metavar="SECONDS", default=0,
        help="extra settle time after page load (default: 0)",
    )
    shot.add_argument(
        "--omit-background", action="store_true",
        help="transparent PNG background (hides default white)",
    )

    browser = parser.add_argument_group("browser")
    browser.add_argument(
        "--width", type=int, metavar="PX", default=1280,
        help="viewport width (default: %(default)s)",
    )
    browser.add_argument(
        "--height", type=int, metavar="PX", default=720,
        help="viewport height (default: %(default)s)",
    )
    browser.add_argument(
        "--device", metavar="NAME",
        help="emulate a device preset (see --list-devices)",
    )
    browser.add_argument("--dark-mode", action="store_true", help="prefer dark color scheme")
    browser.add_argument("--lang", metavar="LOCALE", help="browser locale, e.g. en-US")
    browser.add_argument("--tz", metavar="TZ", help="ICU timezone, e.g. Asia/Tehran")
    browser.add_argument(
        "--user-agent", metavar="STRING", help="override the user agent"
    )
    browser.add_argument(
        "--header", metavar='"Name: Value"', action="append", default=[],
        help="extra HTTP header (repeatable)",
    )
    browser.add_argument(
        "--cookie", metavar="name=value", action="append", default=[],
        help="extra cookie for target origins (repeatable)",
    )
    browser.add_argument(
        "--proxy", metavar="URL",
        help="proxy server, e.g. http://host:port or socks5://host:port",
    )
    browser.add_argument(
        "--ignore-https-errors", action="store_true",
        help="ignore HTTPS certificate errors",
    )
    browser.add_argument(
        "--no-js", action="store_true", help="disable JavaScript"
    )

    control = parser.add_argument_group("control")
    control.add_argument(
        "--timeout", type=float, metavar="SECONDS", default=30.0,
        help="page load timeout (default: %(default)s)",
    )
    control.add_argument(
        "--retries", type=int, metavar="N", default=1,
        help="extra attempts per failed target (default: %(default)s)",
    )
    control.add_argument(
        "--concurrency", type=int, metavar="N", default=1,
        help="targets captured in parallel (default: %(default)s)",
    )

    out = parser.add_argument_group("output modes")
    out.add_argument("--json", action="store_true", help="print machine-readable JSON summary")
    out.add_argument("--quiet", action="store_true", help="only errors on stderr")
    out.add_argument("--verbose", action="store_true", help="show titles, retry details and hints")
    out.add_argument("--no-color", action="store_true", help="disable colored output")
    out.add_argument("--debug", action="store_true", help="show full tracebacks on crashes")
    out.add_argument("--version", action="store_true", help="print version and exit")
    out.add_argument(
        "--list-devices", action="store_true",
        help="print available --device presets and exit",
    )
    return parser


def collect_targets(args: argparse.Namespace) -> List[str]:
    """Gather, validate, normalize and de-duplicate every target URL."""
    raw: List[str] = list(args.urls or [])
    if args.file:
        raw.extend(read_urls_from_file(Path(args.file)))
    targets: List[str] = []
    for item in raw:
        targets.append(validate_url(item))
    return list(dict.fromkeys(targets))


def build_options(args: argparse.Namespace):
    """Translate parsed CLI arguments into validated option objects."""
    browser_opts = BrowserOptions(
        viewport_width=args.width,
        viewport_height=args.height,
        user_agent=args.user_agent,
        headers=parse_headers(args.header),
        cookies=parse_cookies(args.cookie),
        proxy=parse_proxy(args.proxy) if args.proxy else None,
        device=args.device,
        dark_mode=args.dark_mode,
        locale=args.lang,
        timezone=args.tz,
        ignore_https_errors=args.ignore_https_errors,
        javascript_enabled=not args.no_js,
    )
    quality = args.quality
    if quality is None and args.format in ("jpeg", "webp"):
        quality = 80
    shot_opts = ShotOptions(
        format=args.format,
        quality=quality,
        full_page=args.full_page,
        wait_ms=int(round(args.wait * 1000)),
        wait_for=args.wait_for,
        element=args.element,
        timeout_s=args.timeout,
        retries=args.retries,
        omit_background=args.omit_background,
    )
    return browser_opts, shot_opts


def _list_devices(reporter: Reporter) -> int:
    try:
        from playwright.async_api import async_playwright

        async def _devices():
            pw = await async_playwright().start()
            try:
                return dict(pw.devices)
            finally:
                await pw.stop()

        devices = asyncio.run(_devices())
    except Exception as exc:
        reporter.error(ConfigurationError(f"cannot load device presets: {exc}"))
        return EXIT_CONFIG
    if reporter.json_output:
        import json

        reporter._out(json.dumps({"devices": sorted(devices)}, indent=2))
    else:
        print("available device presets:")
        for name in sorted(devices):
            print(f"  {name}")
    return EXIT_OK


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"{PROGRAM} {__version__}")
        return EXIT_OK

    setup_logging(verbose=args.verbose or args.debug, quiet=args.quiet,
                  no_color=args.no_color)
    reporter = Reporter(quiet=args.quiet, no_color=args.no_color,
                        json_output=args.json, verbose=args.verbose)

    if args.list_devices:
        return _list_devices(reporter)

    try:
        targets = collect_targets(args)
        browser_opts, shot_opts = build_options(args)
        browser_opts.validate()
        shot_opts.validate()
        if not targets:
            raise ConfigurationError(
                "no targets given",
                hint="pass URLs on the command line or use --file",
            )
        if args.element and args.full_page:
            raise ConfigurationError(
                "--element and --full-page cannot be combined",
                hint="element screenshots are cropped to the element itself",
            )
    except WebScreenError as exc:
        reporter.error(exc)
        return EXIT_CONFIG

    engine = ScreenshotEngine(
        targets=targets,
        output_dir=Path(args.output),
        browser_opts=browser_opts,
        shot_opts=shot_opts,
        reporter=reporter,
        filename_template=args.filename_template,
        overwrite=not args.no_overwrite,
        concurrency=args.concurrency,
    )

    try:
        run = asyncio.run(engine.run())
    except KeyboardInterrupt:
        reporter.warn("interrupted by user (Ctrl-C)")
        return EXIT_INTERRUPTED
    except WebScreenError as exc:  # fatal mid-run (e.g. output dir broken)
        reporter.error(exc)
        return EXIT_FAILED
    except Exception as exc:  # last-resort guard: never leak a traceback
        if args.debug:
            import traceback

            traceback.print_exc()
            reporter.error(WebScreenError(f"unexpected error: {exc}"))
        else:
            reporter.error(
                WebScreenError(
                    f"unexpected error: {exc}",
                    hint="re-run with --debug for a full traceback",
                )
            )
        return EXIT_FAILED

    report_path = None
    if args.report:
        try:
            report_path = reporter.write_json_report(run, Path(args.report))
        except WebScreenError as exc:
            reporter.error(exc)  # report failure must not mask capture results

    reporter.summary(run, report_path)
    if args.json:
        reporter.print_json(run)
    return run.exit_code


if __name__ == "__main__":
    sys.exit(main())
