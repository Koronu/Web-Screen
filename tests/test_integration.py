"""Offline integration tests driving real Chromium.

Uses ``file://`` pages so the tests are deterministic and network-free while
still exercising navigation, element lookup, screenshots and error mapping.
"""

import asyncio
from pathlib import Path

import pytest

from webscreen.browser import BrowserSession
from webscreen.models import BrowserOptions, ShotOptions

PAGE_HTML = (
    "<!doctype html><html><head><title>ws-test</title></head>"
    '<body style="margin:0">'
    '<div id="box" style="width:300px;height:200px;background:#2b6cb0">hello</div>'
    "</body></html>"
)


@pytest.fixture()
def local_uri(tmp_path):
    page = tmp_path / "page.html"
    page.write_text(PAGE_HTML)
    return Path(page).as_uri()


def _capture(tmp_path, uri, shot: ShotOptions):
    async def run():
        async with BrowserSession(BrowserOptions()) as session:
            return await session.capture(
                uri, shot, tmp_path, "{index}_{path}", 1, 1
            )

    return asyncio.run(run())


def test_viewport_screenshot(tmp_path, local_uri):
    result = _capture(tmp_path, local_uri, ShotOptions())
    assert result.ok, result.error_message
    assert Path(result.output).exists()
    assert result.file_size and result.file_size > 0
    assert (result.image_width, result.image_height) == (1280, 720)
    assert result.page_title == "ws-test"


def test_element_screenshot(tmp_path, local_uri):
    result = _capture(tmp_path, local_uri, ShotOptions(element="#box"))
    assert result.ok, result.error_message
    assert (result.image_width, result.image_height) == (300, 200)


def test_missing_element_maps_to_error(tmp_path, local_uri):
    result = _capture(tmp_path, local_uri, ShotOptions(element=".does-not-exist"))
    assert not result.ok
    assert result.error_code == "ELEMENT_NOT_FOUND"


def test_missing_file_maps_to_error(tmp_path):
    result = _capture(tmp_path, tmp_path.as_uri() + "/nope.html", ShotOptions())
    assert not result.ok
    assert result.error_code in ("NAVIGATION_FAILED", "SCREENSHOT_FAILED")


def test_full_page_and_jpeg(tmp_path, local_uri):
    result = _capture(
        tmp_path, local_uri, ShotOptions(full_page=True, format="jpeg", quality=90)
    )
    assert result.ok, result.error_message
    assert result.output.endswith(".jpeg")

