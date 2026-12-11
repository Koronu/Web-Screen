# Practical examples

Real command lines you can copy-paste. All paths assume you run from the
repository root; screenshots land in `./screenshots/` unless `-o` says
otherwise.

## 1. The basics

```bash
# Simplest possible shot (PNG, 1280x720 viewport)
webscreen https://example.com

# Scheme-free target, saved into ./shots/
webscreen example.com -o shots

# Whole scrollable page
webscreen https://www.iana.org/help/example-domains --full-page

# JPEG instead of PNG (quality only applies to jpeg/webp)
webscreen https://example.com --format jpeg --quality 90
```

## 2. Sizing and devices

```bash
# Custom viewport
webscreen https://example.com --width 1920 --height 1080

# Emulate a phone (viewport, UA, touch and scale factor from the preset)
webscreen https://example.com --device "iPhone 13" --full-page

# See every preset name
webscreen --list-devices

# Dark-mode capture, German locale, Tehran time
webscreen https://example.com --dark-mode --lang de-DE --tz Asia/Tehran
```

## 3. Elements and waiting

```bash
# Screenshot only one element
webscreen https://github.com/Koronu --element "vcard-details"

# Wait until a selector is visible before shooting
webscreen https://example.com --wait-for "h1" --verbose

# Give lazy-loading content 3 extra seconds to settle
webscreen https://example.com --full-page --wait 3
```

## 4. Batches and automation

```bash
# Batch file (one URL per line, # comments) at 4-way concurrency
webscreen --file examples/urls.txt --concurrency 4 --report run.json

# JSON summary straight into another tool
webscreen --file examples/urls.txt --json | jq '.results[] | {url, ok, output}'

# Nightly full-page captures of a dashboard, timestamped names
webscreen https://app.example.com/dashboard \
    --full-page --format jpeg --quality 85 \
    --filename-template "{date}_{time}_dashboard" \
    --report "runs/{date}.json"
```

## 5. Authentication and network

```bash
# Session cookie + custom header
webscreen https://app.example.com/panel \
    --cookie "session=abc123" --header "X-Requested-With: XMLHttpRequest"

# Custom user agent
webscreen https://example.com --user-agent "MyMonitor/1.0 (webscreen)"

# Route traffic through a proxy
webscreen https://example.com --proxy "socks5://127.0.0.1:1080"

# Self-signed staging certificate
webscreen https://staging.internal.example.com --ignore-https-errors
```

## 6. Reliability

```bash
# Slow site: 60s timeout, 3 extra attempts
webscreen https://slow.example.com --timeout 60 --retries 3 --verbose

# Never overwrite yesterday's shots
webscreen https://example.com --no-overwrite   # adds -2, -3… suffixes

# Quiet mode for cron jobs (errors still reach stderr)
webscreen --file examples/urls.txt --quiet --report run.json; echo "exit=$?"
```

## Exit codes at a glance

| Code | Meaning |
| --- | --- |
| 0 | every target captured |
| 1 | partial failure — keep the good shots, inspect `--report` |
| 2 | total failure or CLI parse error |
| 3 | configuration error (bad options / unreadable file) |
| 130 | interrupted with Ctrl-C |
