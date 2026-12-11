"""Unit tests for webscreen.utils."""

import pytest

from webscreen.errors import ConfigurationError, InvalidURLError, OutputError
from webscreen.utils import (
    human_size,
    parse_cookies,
    parse_headers,
    parse_proxy,
    read_image_size,
    sanitize_filename,
    truncate_text,
    unique_path,
    url_to_filename,
    validate_url,
)


class TestValidateUrl:
    def test_adds_https_scheme(self):
        assert validate_url("example.com") == "https://example.com"

    def test_keeps_http_scheme(self):
        assert validate_url("http://example.com/a") == "http://example.com/a"

    def test_strips_whitespace(self):
        assert validate_url("  https://example.com  ") == "https://example.com"

    def test_rejects_other_schemes(self):
        with pytest.raises(InvalidURLError):
            validate_url("ftp://example.com")

    @pytest.mark.parametrize("bad", ["", "   ", None, "https://tw o.com", "not :// ok"])
    def test_rejects_garbage(self, bad):
        with pytest.raises(InvalidURLError):
            validate_url(bad)

    def test_rejects_bad_port(self):
        with pytest.raises(InvalidURLError):
            validate_url("https://example.com:notaport/")


class TestSanitizeFilename:
    def test_replaces_unsafe_chars(self):
        assert sanitize_filename('a<b>:"c/\\|d?*e') == "a-b-c-d-e"

    def test_collapses_dashes(self):
        assert sanitize_filename("a   b---c") == "a-b-c"

    def test_empty_falls_back(self):
        assert sanitize_filename("///") == "untitled"

    def test_truncates(self):
        assert len(sanitize_filename("x" * 500, max_len=80)) <= 80


class TestUrlToFilename:
    def test_tokens(self):
        name = url_to_filename(
            "https://www.github.com/Koronu/Web-Screen",
            template="{index:03d}_{host}_{path}",
            index=2,
            total=9,
        )
        assert name.startswith("002_github.com_")
        assert "Koronu-Web-Screen" in name

    def test_sanitized(self):
        name = url_to_filename("https://a.com/x<y>", template="{host}_{path}")
        assert "<" not in name and ">" not in name


class TestParsers:
    def test_headers(self):
        assert parse_headers(["A: b", "C:d"]) == {"A": "b", "C": "d"}

    def test_header_without_colon(self):
        with pytest.raises(ConfigurationError):
            parse_headers(["no-colon-here"])

    def test_cookies(self):
        assert parse_cookies(["s=1", "k = v"]) == [
            {"name": "s", "value": "1"},
            {"name": "k", "value": "v"},
        ]

    def test_cookie_without_equals(self):
        with pytest.raises(ConfigurationError):
            parse_cookies(["broken"])

    def test_proxy_ok(self):
        assert parse_proxy("socks5://h:1") == "socks5://h:1"

    def test_proxy_bad_scheme(self):
        with pytest.raises(ConfigurationError):
            parse_proxy("ftp://h:1")


class TestUniquePath:
    def test_free_path_untouched(self, tmp_path):
        p = tmp_path / "shot.png"
        assert unique_path(p) == p

    def test_collision_gets_suffix(self, tmp_path):
        p = tmp_path / "shot.png"
        p.write_bytes(b"x")
        second = unique_path(p)
        assert second.name == "shot-2.png"
        second.write_bytes(b"x")
        assert unique_path(p).name == "shot-3.png"


class TestMisc:
    def test_human_size(self):
        assert human_size(512) == "512 B"
        assert human_size(2048) == "2.0 KB"
        assert human_size(None) == "-"

    def test_truncate(self):
        assert truncate_text("a  b\nc", 10) == "a b c"
        assert truncate_text("x" * 30, 5).endswith("…")

    def test_read_image_size_png(self, tmp_path):
        # 1x1 transparent PNG
        png = tmp_path / "t.png"
        png.write_bytes(
            bytes.fromhex(
                "89504e470d0a1a0a0000000d494844520000000100000001080600000"
                "01f15c4890000000d4944415478da63f8ffff3f0300050001a5f64540"
                "0000000049454e44ae426082"
            )
        )
        assert read_image_size(png) == (1, 1)

    def test_read_image_size_garbage(self, tmp_path):
        f = tmp_path / "g.bin"
        f.write_bytes(b"not-an-image" * 10)
        assert read_image_size(f) is None
