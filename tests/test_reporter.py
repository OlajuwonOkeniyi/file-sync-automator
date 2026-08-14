"""
Tests for the reporter module.

Covers both output formats:
    - generate_report(): structured dict + optional JSON persistence
    - format_terminal_report(): human-readable terminal output

These tests verify the report contract (expected keys, correct values) and
the file I/O behavior (JSON written, directory created, valid JSON content).
"""

import json
from pathlib import Path

from file_sync.reporter import format_terminal_report, generate_report
from file_sync.sync import SyncResult


class TestGenerateReport:
    """Verify report dict structure and JSON file persistence."""

    def test_generates_correct_structure(self, tmp_path: Path) -> None:
        """Report dict should contain all expected keys with correct values."""
        result = SyncResult(
            synced=10, new=3, modified=5, deleted=2, duration_seconds=1.234
        )
        report = generate_report(
            result, source=Path("/src"), target=Path("/tgt")
        )

        assert "timestamp" in report
        assert report["source"] == "/src"
        assert report["target"] == "/tgt"
        assert report["summary"]["synced"] == 10
        assert report["summary"]["new"] == 3
        assert report["summary"]["modified"] == 5
        assert report["summary"]["deleted"] == 2
        # Duration is rounded to 2 decimal places for clean JSON
        assert report["summary"]["duration_seconds"] == 1.23

    def test_saves_json_when_log_dir_provided(self, tmp_path: Path) -> None:
        """Should create log_dir and write a valid JSON report file."""
        log_dir = tmp_path / "logs"
        result = SyncResult(synced=5, new=5)

        report = generate_report(
            result, source=Path("/src"), target=Path("/tgt"), log_dir=log_dir
        )

        assert log_dir.exists()
        json_files = list(log_dir.glob("sync_*.json"))
        assert len(json_files) == 1

        # Verify the written JSON is parseable and correct
        with open(json_files[0]) as f:
            saved = json.load(f)
        assert saved["summary"]["synced"] == 5

    def test_no_file_when_log_dir_none(self, tmp_path: Path) -> None:
        """Should not create any files when log_dir is omitted."""
        result = SyncResult(synced=1, new=1)
        report = generate_report(result, source=Path("/src"), target=Path("/tgt"))

        assert "report_file" not in report

    def test_dry_run_flag_in_report(self) -> None:
        """Report should faithfully reflect dry_run status."""
        result = SyncResult(synced=3, new=3, dry_run=True)
        report = generate_report(result, source=Path("/src"), target=Path("/tgt"))
        assert report["dry_run"] is True

    def test_errors_included(self) -> None:
        """Errors should be surfaced both as a list and as a count in summary."""
        result = SyncResult(errors=["failed to copy foo.txt"])
        report = generate_report(result, source=Path("/src"), target=Path("/tgt"))
        assert report["errors"] == ["failed to copy foo.txt"]
        assert report["summary"]["errors"] == 1


class TestFormatTerminalReport:
    """Verify human-readable terminal output formatting."""

    def test_normal_run_output(self) -> None:
        """Normal run should display sync stats in a readable format."""
        result = SyncResult(
            synced=12, new=3, modified=7, deleted=2, duration_seconds=1.4
        )
        output = format_terminal_report(result, Path("~/projects"), Path("~/backup"))

        assert "Sync Report" in output
        assert "12 files" in output
        assert "3" in output
        assert "7" in output
        assert "1.4s" in output

    def test_dry_run_output(self) -> None:
        """Dry run output should clearly state no changes were made."""
        result = SyncResult(
            synced=5, new=2, modified=2, deleted=1, dry_run=True
        )
        output = format_terminal_report(result, Path("~/src"), Path("~/tgt"))

        assert "Dry Run" in output
        assert "no changes will be made" in output
        assert "without --dry-run" in output

    def test_includes_report_path(self) -> None:
        """Should display the report file path when provided."""
        result = SyncResult(synced=1, new=1, duration_seconds=0.5)
        output = format_terminal_report(
            result, Path("/src"), Path("/tgt"),
            report_path="logs/sync_2026-08-15.json",
        )

        assert "logs/sync_2026-08-15.json" in output
