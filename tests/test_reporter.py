"""Tests for report generation.

These assert the schema documented in reporter.py and mirrored by
sample_output/sync_report.json. The schema is a contract between three
modules, so it is asserted explicitly rather than inferred from whatever
the function happens to return.
"""

import json
from pathlib import Path

from file_sync.reporter import format_terminal_report, generate_report, save_json_report
from file_sync.sync import SyncResult


def _result(**kw) -> SyncResult:
    defaults = dict(synced=6, new=2, modified=3, deleted=1, duration_seconds=1.25)
    defaults.update(kw)
    return SyncResult(**defaults)


def test_report_has_documented_schema():
    report = generate_report(_result(), source="/src", target="/tgt")

    assert set(report) == {
        "timestamp",
        "source",
        "target",
        "dry_run",
        "summary",
        "errors",
        "report_file",
    }
    assert set(report["summary"]) == {
        "synced",
        "new",
        "modified",
        "deleted",
        "errors",
        "duration_seconds",
    }


def test_counts_and_paths_are_carried_through():
    report = generate_report(_result(), source="/src", target="/tgt")

    assert report["source"] == "/src"
    assert report["target"] == "/tgt"
    assert report["summary"]["synced"] == 6
    assert report["summary"]["new"] == 2
    assert report["summary"]["modified"] == 3
    assert report["summary"]["deleted"] == 1


def test_duration_is_taken_from_the_result_when_not_passed():
    # The CLI does not pass a duration explicitly; the value must come off the
    # SyncResult. Reading 0.0 here means every report understates the run.
    report = generate_report(_result(duration_seconds=2.5))
    assert report["summary"]["duration_seconds"] == 2.5


def test_explicit_duration_overrides_the_result():
    report = generate_report(_result(duration_seconds=2.5), 9.0)
    assert report["summary"]["duration_seconds"] == 9.0


def test_errors_are_counted_in_summary_and_listed_at_top_level():
    report = generate_report(_result(errors=["disk full", "permission denied"]))
    assert report["summary"]["errors"] == 2
    assert report["errors"] == ["disk full", "permission denied"]


def test_log_dir_writes_json_and_records_the_path(tmp_path: Path):
    log_dir = tmp_path / "logs"
    report = generate_report(_result(), source="/src", target="/tgt", log_dir=log_dir)

    assert report["report_file"] is not None
    written = Path(report["report_file"])
    assert written.exists()
    assert written.parent == log_dir

    on_disk = json.loads(written.read_text(encoding="utf-8"))
    assert on_disk["summary"]["synced"] == 6
    assert on_disk["report_file"] is None or "report_file" in on_disk


def test_no_log_dir_means_no_file_and_no_path():
    report = generate_report(_result())
    assert report["report_file"] is None


def test_save_json_report_returns_none_without_a_log_dir():
    assert save_json_report({"summary": {}}, None) is None


def test_terminal_report_renders_real_run_counts():
    report = generate_report(_result(), source="/src", target="/tgt")
    out = format_terminal_report(report)

    assert "Sync Report" in out
    assert "Synced:      6 files" in out
    assert "Duration:    1.2s" in out


def test_sub_second_duration_is_shown_in_milliseconds():
    # "0.0s" is indistinguishable from a duration that was never measured,
    # which is exactly the bug this column used to have.
    out = format_terminal_report(generate_report(_result(duration_seconds=0.0012)))
    assert "1.2ms" in out
    assert "0.0s" not in out


def test_sub_millisecond_duration_survives_rounding():
    # A 3-file sync on a fast machine finishes in well under a millisecond.
    # Rounding it away to 0.0 would make a real measurement look like the
    # never-measured bug, and made the integration test flaky in CI.
    report = generate_report(_result(duration_seconds=0.00042))
    assert report["summary"]["duration_seconds"] > 0.0


def test_terminal_report_shows_the_saved_report_path(tmp_path: Path):
    report = generate_report(_result(), log_dir=tmp_path / "logs")
    assert "Report saved:" in format_terminal_report(report)


def test_dry_run_total_matches_real_run_total_for_the_same_changeset():
    changes = dict(synced=6, new=2, modified=3, deleted=1)
    dry = format_terminal_report(generate_report(SyncResult(dry_run=True, **changes)))
    real = format_terminal_report(generate_report(SyncResult(dry_run=False, **changes)))

    assert "Dry Run" in dry
    assert "Would sync:     6 files" in dry
    assert "Synced:      6 files" in real
