"""The screenshot engine: orchestrates targets, concurrency and results.

:func:`run` is the async entry point used by the CLI.  It owns a single
:class:`~webscreen.browser.BrowserSession`, fans targets out through a
semaphore-bounded worker pool, and always produces a complete
:class:`~webscreen.models.RunSummary` — even when the browser itself cannot
start, in which case every target is marked failed with the launch error.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List

from . import __version__
from .browser import BrowserSession
from .errors import BrowserLaunchError
from .models import BrowserOptions, RunSummary, ShotOptions, TargetResult
from .reporter import Reporter
from .utils import DEFAULT_FILENAME_TEMPLATE, ensure_output_dir

__all__ = ["ScreenshotEngine"]


class ScreenshotEngine:
    def __init__(
        self,
        targets: List[str],
        output_dir: Path,
        browser_opts: BrowserOptions,
        shot_opts: ShotOptions,
        reporter: Reporter,
        filename_template: str = DEFAULT_FILENAME_TEMPLATE,
        overwrite: bool = True,
        concurrency: int = 1,
    ):
        browser_opts.validate()
        shot_opts.validate()
        self._targets = list(dict.fromkeys(targets))  # keep order, drop dupes
        self._output_dir = Path(output_dir)
        self._browser_opts = browser_opts
        self._shot_opts = shot_opts
        self._reporter = reporter
        self._filename_template = filename_template
        self._overwrite = overwrite
        self._concurrency = max(1, min(int(concurrency), 32))

    async def run(self) -> RunSummary:
        run = RunSummary(version=__version__)
        if not self._targets:
            run.finish(__version__)
            return run
        ensure_output_dir(self._output_dir)
        self._reporter.start(self._targets, self._output_dir)

        try:
            async with BrowserSession(self._browser_opts) as session:
                semaphore = asyncio.Semaphore(self._concurrency)
                total = len(self._targets)

                async def worker(index: int, url: str) -> TargetResult:
                    async with semaphore:
                        self._reporter.item_begin(url, index, total)
                        result = await session.capture(
                            url=url,
                            shot=self._shot_opts,
                            output_dir=self._output_dir,
                            filename_template=self._filename_template,
                            index=index,
                            total=total,
                            overwrite=self._overwrite,
                            on_retry=self._reporter.item_retry,
                        )
                        self._reporter.item_done(result)
                        return result

                results = await asyncio.gather(
                    *(worker(i + 1, url) for i, url in enumerate(self._targets))
                )
        except BrowserLaunchError as exc:
            self._reporter.error(exc)
            for url in self._targets:
                run.add(
                    TargetResult(
                        url=url,
                        ok=False,
                        error_code=exc.code,
                        error_message=exc.message,
                        hint=exc.hint,
                    )
                )
            run.finish(__version__)
            return run

        for result in results:
            run.add(result)
        run.finish(__version__)
        return run
