"""Tests for the command-line surface itself.

Behaviour of the full pipeline lives in test_integration.py, which runs main()
against a real filesystem. What is left here is the argument parser and the
logging setup — the parts a user interacts with before any syncing happens.

The previous version of this file mocked out SyncEngine and asserted only that
the mock had been called, which made it pass regardless of what the pipeline
actually did. Parser behaviour is worth asserting; a mock's call count is not.
"""

import logging

import pytest

from file_sync import __version__
from file_sync.cli import build_parser, main, setup_logging


class TestArgumentParser:
    def test_config_defaults_to_the_bundled_path(self):
        args = build_parser().parse_args([])
        assert str(args.config).replace("\\", "/") == "config/sync_config.yaml"

    def test_dry_run_defaults_to_neither_flag_set(self):
        args = build_parser().parse_args([])
        assert args.dry_run is False
        assert args.no_dry_run is False

    def test_dry_run_flag_parses(self):
        assert build_parser().parse_args(["--dry-run"]).dry_run is True
        assert build_parser().parse_args(["-n"]).dry_run is True

    def test_no_dry_run_flag_parses(self):
        assert build_parser().parse_args(["--no-dry-run"]).no_dry_run is True

    def test_dry_run_and_no_dry_run_are_mutually_exclusive(self):
        # Contradictory intent should be rejected at parse time rather than
        # silently resolving to whichever branch is checked first.
        with pytest.raises(SystemExit):
            build_parser().parse_args(["--dry-run", "--no-dry-run"])

    def test_verbose_flag_parses(self):
        assert build_parser().parse_args(["-v"]).verbose is True

    def test_version_flag_reports_the_package_version(self):
        with pytest.raises(SystemExit) as exc:
            build_parser().parse_args(["--version"])
        assert exc.value.code == 0
        assert __version__


def _reset_root_logger() -> logging.Logger:
    """Drop existing handlers so basicConfig takes effect.

    logging.basicConfig is a no-op once the root logger has handlers. Any
    earlier test that ran the CLI installs one, so without this reset these
    assertions would pass or fail depending on test ordering rather than on
    the behaviour of setup_logging.
    """
    root = logging.getLogger()
    for handler in root.handlers[:]:
        root.removeHandler(handler)
    return root


class TestLoggingSetup:
    def test_verbose_selects_debug_level(self):
        root = _reset_root_logger()
        setup_logging(verbose=True)
        assert root.level == logging.DEBUG

    def test_default_selects_info_level(self):
        root = _reset_root_logger()
        setup_logging(verbose=False)
        assert root.level == logging.INFO


class TestExitCodes:
    def test_unreadable_config_exits_one(self, tmp_path):
        assert main(["--config", str(tmp_path / "does-not-exist.yaml")]) == 1

    def test_malformed_config_exits_one(self, tmp_path):
        config = tmp_path / "bad.yaml"
        config.write_text("sync:\n")  # present but empty — no source or target
        assert main(["--config", str(config)]) == 1
