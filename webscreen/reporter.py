"""Human-friendly console output and machine-readable JSON reports.

The reporter is the single place where Web-Screen talks to the user, so the
CLI stays quiet and consistent: one line per target, a summary box at the
end, and optional JSON for scripting.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List, Optional

from .errors import OutputError, WebScreenError
from .models import RunSummary, TargetResult
from .utils import colorize, human_size, supports_color, truncate_text

__all__ = ["Reporter"]


class Reporter:
    """Prints per-target progress and the final summary."""

    def __init__(
        self,
        quiet: bool = False,
        no_color: bool = False,
        json_output: bool = False,
        verbose: bool = False,
    ):
        self.quiet = quiet
        self.verbose = verbose
        self.json_output = json_output
        self.use_color = supports_color(sys.stdout) and not no_color

    # -- low level ----------------------------------------------------------

    def _out(self, text: str = "") -> None:
        print(text, flush=True)

    def _err(self, text: str) -> None:
        print(text, file=sys.stderr, flush=True)

    def ok(self, text: str) -> str:
        return colorize(text, "green", self.use_color)

    def bad(self, text: str) -> str:
        return colorize(text, "red", self.use_color)

    def dim(self, text: str) -> str:
        return colorize(text, "gray", self.use_color)

    def bold(self, text: str) -> str:
        return colorize(text, "bold", self.use_color)

    # -- run lifecycle ------------------------------------------------------

    def start(self, targets: List[str], output_dir: Path) -> None:
        if self.quiet or self.json_output:
            return
        n = len(targets)
        self._out(
            self.bold(f"Web-Screen: capturing {n} target{'s' if n != 1 else ''}")
            + self.dim(f" → {output_dir}/")
        )

    def item_begin(self, url: str, index: int, total: int) -> None:
        if self.quiet or self.json_output:
            return
        self._out(self.dim(f"  [{index}/{total}] {truncate_text(url, 78)}"))

    def item_retry(self, url: str, attempt: int, reason: str) -> None:
        if self.quiet or not self.verbose:
            return
        self._out(self.dim(f"        retry #{attempt}: {truncate_text(reason, 60)}"))

    def item_done(self, result: TargetResult) -> None:
        if self.quiet or self.json_output:
            return
        if result.ok:
            meta = self.dim(
                f" ({human_size(result.file_size)}"
                f"{', ' + str(result.image_width) + 'x' + str(result.image_height) if result.image_width else ''}"
                f", {result.duration_ms} ms)"
            )
            self._out(f"    {self.ok('✔')} {result.output}{meta}")
            if self.verbose and result.page_title:
                self._out(self.dim(f"        title: {truncate_text(result.page_title, 70)}"))
        else:
            msg = truncate_text(result.error_message, 100)
            self._out(f"    {self.bad('✘')} {self.bad(result.error_code or 'ERROR')}: {msg}")
            if self.verbose and result.hint:
                self._out(self.dim(f"        hint: {result.hint}"))

    def summary(self, run: RunSummary, report_path: Optional[Path] = None) -> None:
        if self.quiet or self.json_output:
            return
        line = (
            f"{self.bold('Done.')} "
            f"{self.ok(str(run.succeeded) + ' succeeded')}, "
            + (self.bad(str(run.failed) + ' failed') if run.failed else self.dim("0 failed"))
            + f" / {run.total}"
        )
        if report_path is not None:
            line += self.dim(f"  · JSON report: {report_path}")
        self._out(line)
        failed = [r for r in run.results if not r.ok]
        if failed and not self.verbose:
            for r in failed:
                self._out(
                    self.bad("    ✘ ")
                    + self.bad(r.error_code or "ERROR")
                    + self.dim(" ")
                    + truncate_text(r.url, 60)
                )

    # -- errors -------------------------------------------------------------

    def error(self, err: WebScreenError) -> None:
        prefix = self.bad("error") if self.use_color else "error"
        self._err(f"{prefix}: {err}")

    def warn(self, text: str) -> None:
        if self.quiet:
            return
        prefix = colorize("warning", "yellow", self.use_color)
        self._err(f"{prefix}: {text}")

    # -- JSON ---------------------------------------------------------------

    def print_json(self, run: RunSummary) -> None:
        """Emit the whole run as one JSON object on stdout."""
        self._out(json.dumps(run.as_dict(), indent=2, ensure_ascii=False))

    def write_json_report(self, run: RunSummary, path: Path) -> Path:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(run.as_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            raise OutputError(f"cannot write JSON report {path}: {exc}") from exc
        return path
