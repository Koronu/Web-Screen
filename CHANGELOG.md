# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-11

### Added

- `webscreen` CLI (and `python -m webscreen` alias) to capture screenshots of
  web pages through headless Chromium via Playwright.
- Single-URL and batch (`--file`) targets with `--concurrency` worker pool.
- PNG / JPEG / WebP output, `--quality`, `--full-page`, `--element`,
  `--omit-background`.
- Browser controls: `--width/--height`, `--device` presets, `--dark-mode`,
  `--lang`, `--tz`, `--user-agent`, `--header`, `--cookie`, `--proxy`,
  `--ignore-https-errors`, `--no-js`.
- Waiting controls: `--timeout`, `--wait-for`, `--wait`, `--retries`.
- Typed error hierarchy with stable codes (`NAVIGATION_FAILED`,
  `PAGE_TIMEOUT`, `ELEMENT_NOT_FOUND`, …), plain-English messages, hints and
  automatic retry per target; batch runs never abort midway.
- Colored console progress + summary, `--report` JSON file and `--json`
  machine-readable stdout output.
- Filename templates (`{index} {total} {host} {path} {date} {time}
  {timestamp}`) and collision-safe `--no-overwrite` naming.
- `--list-devices` to enumerate all device emulation presets.
- Meaningful exit codes: 0 / 1 / 2 / 3 / 130.
- 58 automated tests including offline Chromium integration tests, and a
  GitHub Actions CI workflow (Python 3.9–3.12).
- Full English documentation.
