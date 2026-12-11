# Web-Screen

**A fast, robust command-line tool for taking screenshots of web pages.**

[![CI](https://github.com/Koronu/Web-Screen/actions/workflows/ci.yml/badge.svg)](https://github.com/Koronu/Web-Screen/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Web-Screen drives a real headless Chromium (via [Playwright](https://playwright.dev/python/)) to
capture single pages or whole batches — with per-target retries, classified error codes, colored
console output and machine-readable JSON reports. It never stops halfway: one broken site in a
list of fifty is captured as a failure entry while the other forty-nine still get their shots.

---

## Sample output

Captured by Web-Screen itself (`docs/assets/`):

| Viewport (PNG) | Device emulation — iPhone 13 (JPEG) | Full page (JPEG) |
| --- | --- | --- |
| ![viewport sample](docs/assets/example-viewport.png) | ![mobile sample](docs/assets/example-mobile-iphone13.jpeg) | ![fullpage sample](docs/assets/iana-fullpage.jpeg) |

## Features

- **Single or batch targets** — pass URLs on the command line or read them from a file
  (one per line, `#` comments allowed).
- **Parallel batches** — `--concurrency N` captures several pages at once through a worker pool.
- **Full-page or viewport** shots, **element** screenshots (`--element "css selector"`).
- **PNG / JPEG / WebP** output with quality control.
- **Browser control** — viewport size, user agent, custom headers, cookies, proxy (HTTP/SOCKS),
  device emulation presets (`--device "iPhone 13"`), dark mode, locale, timezone,
  `--no-js`, `--ignore-https-errors`.
- **Waiting strategies** — load timeout, wait for a CSS selector, extra settle time.
- **Robust error handling** — every failure gets a stable code (`NAVIGATION_FAILED`,
  `PAGE_TIMEOUT`, `ELEMENT_NOT_FOUND`, …), a plain-English message, a hint, and up to
  `--retries` extra attempts. The run always finishes and reports a summary.
- **Reporting** — colored console summary, `--report run.json` file, `--json` stdout for scripts.
- **Meaningful exit codes** — `0` all captured, `1` partial failure, `2` total failure / CLI parse
  error, `3` configuration error, `130` interrupted.
- **Filename templates** — `{index} {total} {host} {path} {date} {time} {timestamp}`, plus
  `--no-overwrite` collision-safe naming.

## Installation

Requires Python 3.9+.

```bash
git clone https://github.com/Koronu/Web-Screen.git
cd Web-Screen
pip install .
python -m playwright install chromium   # one-time browser download
```

## Quick start

```bash
webscreen https://example.com                          # viewport PNG into ./screenshots/
webscreen example.com --full-page                      # scheme is optional
webscreen https://example.com --format jpeg --quality 85
webscreen https://example.com -o shots --element "#main"
```

`python -m webscreen` works as an alias for the `webscreen` command.

## Batch example

```bash
# urls.txt — one target per line
https://github.com/Koronu
https://www.iana.org/help/example-domains
# comments and blank lines are ignored

webscreen --file urls.txt --concurrency 4 --full-page --format webp --report run.json
```

Console output looks like this:

```
Web-Screen: capturing 3 targets → screenshots/
  [1/3] https://github.com/Koronu
  [2/3] https://example.com
  [3/3] https://www.iana.org/help/example-domains
    ✔ screenshots/002_example.com_root.jpeg (67.1 KB, 1280x823, 322 ms)
    ✔ screenshots/003_iana.org_help-example-domains.jpeg (91.9 KB, 1280x910, 495 ms)
    ✔ screenshots/001_github.com_Koronu.jpeg (83.1 KB, 1280x1021, 1315 ms)
Done. 3 succeeded, 0 failed / 3
```

A failed target never aborts the run:

```
    ✘ PAGE_TIMEOUT: timed out after 30s while loading https://slow.example.com (raise --timeout)
Done. 49 succeeded, 1 failed / 50
```

## Option reference

| Group | Options |
| --- | --- |
| Input / output | `-f/--file`, `-o/--output`, `--filename-template`, `--no-overwrite`, `--report` |
| Screenshot | `--format`, `--quality`, `--full-page`, `--element`, `--wait-for`, `--wait`, `--omit-background` |
| Browser | `--width`, `--height`, `--device`, `--dark-mode`, `--lang`, `--tz`, `--user-agent`, `--header`, `--cookie`, `--proxy`, `--ignore-https-errors`, `--no-js` |
| Control | `--timeout`, `--retries`, `--concurrency` |
| Output modes | `--json`, `--quiet`, `--verbose`, `--no-color`, `--debug`, `--version`, `--list-devices` |

Run `webscreen --help` for every detail and `webscreen --list-devices` for all device presets.

## Error codes

| Code | Meaning | Typical hint |
| --- | --- | --- |
| `INVALID_URL` | target is not a usable http(s) URL | pass `http://` / `https://` URLs |
| `CONFIG_ERROR` | bad option combination or unreadable file | see the message |
| `BROWSER_LAUNCH_FAILED` | Chromium could not start | `python -m playwright install chromium` |
| `NAVIGATION_FAILED` | DNS, TLS, connection failure or HTTP ≥ 400 | check the site/URL |
| `PAGE_TIMEOUT` | page exceeded `--timeout` | raise the timeout |
| `ELEMENT_NOT_FOUND` | `--element` / `--wait-for` selector missing | check the selector |
| `SCREENSHOT_FAILED` | capture failed for an unexpected reason | re-run with `--debug` |
| `OUTPUT_ERROR` | cannot write to the output directory | check permissions |
| `UNSUPPORTED_FORMAT` | unknown `--format` | png, jpeg, webp |

## JSON reporting

```bash
webscreen --file urls.txt --json > summary.json
```

```json
{
  "started_at": "2026-12-11T14:26:04+00:00",
  "finished_at": "2026-12-11T14:26:07+00:00",
  "total": 1,
  "succeeded": 1,
  "failed": 0,
  "version": "1.0.0",
  "results": [
    {
      "url": "https://example.com",
      "ok": true,
      "output": "screenshots/001_example.com_root.png",
      "http_status": 200,
      "page_title": "Example Domain",
      "image_width": 1280,
      "image_height": 720,
      "file_size": 71788,
      "duration_ms": 264,
      "attempts": 1
    }
  ]
}
```

## Using as a library

```python
import asyncio
from pathlib import Path

from webscreen.browser import BrowserSession
from webscreen.models import BrowserOptions, ShotOptions


async def main():
    async with BrowserSession(BrowserOptions()) as session:
        result = await session.capture(
            url="https://example.com",
            shot=ShotOptions(full_page=True),
            output_dir=Path("shots"),
            filename_template="{index}_{host}",
            index=1,
            total=1,
        )
        print(result.ok, result.output)


asyncio.run(main())
```

## Development

```bash
pip install -e ".[dev]"
python -m playwright install chromium
pytest
```

The integration tests drive Chromium against local `file://` pages, so the suite is
fast and network-free.

## License

[MIT](LICENSE) © Koronu
