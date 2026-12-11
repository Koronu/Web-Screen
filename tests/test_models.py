"""Unit tests for webscreen.models and webscreen.errors."""

import pytest

from webscreen.errors import (
    ElementNotFoundError,
    InvalidURLError,
    NavigationError,
    WebScreenError,
)
from webscreen.models import BrowserOptions, RunSummary, ShotOptions, TargetResult


class TestBrowserOptions:
    def test_defaults_valid(self):
        BrowserOptions().validate()

    def test_width_bounds(self):
        with pytest.raises(WebScreenError):
            BrowserOptions(viewport_width=0).validate()
        with pytest.raises(WebScreenError):
            BrowserOptions(viewport_width=99999).validate()


class TestShotOptions:
    def test_defaults_valid(self):
        ShotOptions().validate()

    def test_bad_format(self):
        with pytest.raises(WebScreenError):
            ShotOptions(format="bmp").validate()

    def test_quality_bounds(self):
        with pytest.raises(WebScreenError):
            ShotOptions(quality=0).validate()
        with pytest.raises(WebScreenError):
            ShotOptions(quality=101).validate()

    def test_timeout_bounds(self):
        with pytest.raises(WebScreenError):
            ShotOptions(timeout_s=0).validate()

    def test_timeout_ms(self):
        assert ShotOptions(timeout_s=2.5).timeout_ms == 2500


class TestRunSummary:
    def _run(self, oks):
        run = RunSummary()
        for i, ok in enumerate(oks):
            run.add(TargetResult(url=f"https://t{i}.com", ok=ok))
        run.finish("1.0.0")
        return run

    def test_exit_all_ok(self):
        assert self._run([True, True]).exit_code == 0

    def test_exit_partial(self):
        assert self._run([True, False]).exit_code == 1

    def test_exit_all_failed(self):
        assert self._run([False]).exit_code == 2

    def test_exit_empty(self):
        assert RunSummary().exit_code == 2

    def test_as_dict_shape(self):
        d = self._run([True]).as_dict()
        assert d["total"] == 1 and len(d["results"]) == 1 and d["version"] == "1.0.0"


class TestErrors:
    def test_code_and_hint_in_str(self):
        err = InvalidURLError("nope", reason="test")
        assert err.code == "INVALID_URL"
        assert "nope" in str(err)
        assert "http" in err.hint

    def test_navigation_with_status(self):
        err = NavigationError("https://x.com", status=500)
        assert "500" in str(err)

    def test_as_dict(self):
        d = ElementNotFoundError("#a", "https://x.com").as_dict()
        assert d["code"] == "ELEMENT_NOT_FOUND" and "#a" in d["message"]
