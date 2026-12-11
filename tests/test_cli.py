"""CLI-level tests: argument parsing, config validation and exit codes.

Browser-dependent behavior is not exercised here — see test_integration.py.
"""

import json

import pytest

from webscreen.cli import EXIT_CONFIG, main
from webscreen.reporter import Reporter
from webscreen.models import RunSummary, TargetResult


class TestConfigErrors:
    def test_no_targets_exits_config_error(self, capsys):
        assert main([]) == EXIT_CONFIG
        assert "no targets" in capsys.readouterr().err

    def test_invalid_url_exits_config_error(self, capsys):
        assert main(["not a url"]) == EXIT_CONFIG

    def test_missing_url_file_exits_config_error(self, capsys):
        assert main(["--file", "/nonexistent/urls.txt"]) == EXIT_CONFIG

    def test_empty_url_file_exits_config_error(self, tmp_path, capsys):
        f = tmp_path / "empty.txt"
        f.write_text("# only a comment\n\n")
        assert main(["--file", str(f)]) == EXIT_CONFIG

    def test_bad_format_exits_config_error(self, capsys):
        # argparse itself rejects unknown choice with exit code 2 via SystemExit
        with pytest.raises(SystemExit):
            main(["--format", "gif", "https://a.com"])

    def test_element_plus_full_page_conflict(self, capsys):
        assert main(["--element", "h1", "--full-page", "https://a.com"]) == EXIT_CONFIG

    def test_url_file_with_comments(self, tmp_path, capsys):
        f = tmp_path / "urls.txt"
        f.write_text("https://ok.example.com\n# comment\n\n")
        # valid config, but engine would need a browser: config errors only here
        # -> we assert it gets past target validation (no CONFIG error for file)
        from webscreen.cli import collect_targets

        args = type("A", (), {"urls": [], "file": str(f)})()
        assert collect_targets(args) == ["https://ok.example.com"]


class TestVersionAndReporting:
    def test_version_flag(self, capsys):
        assert main(["--version"]) == 0
        out = capsys.readouterr().out
        assert "webscreen" in out and "1.0.0" in out

    def test_reporter_json_summary(self, tmp_path, capsys):
        run = RunSummary()
        run.add(TargetResult(url="https://a.com", ok=True, output="x.png"))
        run.finish("9.9.9")
        rep = Reporter(json_output=True, no_color=True)
        rep.print_json(run)
        data = json.loads(capsys.readouterr().out)
        assert data["version"] == "9.9.9" and data["results"][0]["url"] == "https://a.com"

    def test_reporter_writes_file(self, tmp_path):
        run = RunSummary()
        run.add(TargetResult(url="https://a.com", ok=False, error_code="X"))
        run.finish("1.0.0")
        rep = Reporter(no_color=True)
        out = tmp_path / "r.json"
        rep.write_json_report(run, out)
        assert json.loads(out.read_text())["failed"] == 1
