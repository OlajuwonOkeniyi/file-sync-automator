"""
Sync report generation — JSON file and formatted terminal output.

This module produces two output formats from a SyncResult:
    1. A structured dict (optionally persisted as JSON) for machine consumption
       — useful for log aggregation, monitoring dashboards, or webhook payloads
    2. A human-readable terminal summary with emoji indicators for quick scanning

The JSON report serves as the audit trail. Each run generates a timestamped file
in the configured log_dir, enabling historical trend analysis (e.g., "are we
syncing more files over time? are errors increasing?").
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from .sync import SyncResult

logger = logging.getLogger(__name__)


def generate_report(
    result: SyncResult,
    source: Path,
    target: Path,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    """Generate a sync report as a dict and optionally persist to JSON.

    Args:
        result: The SyncResult from a completed sync operation.
        source: Source directory path (included in report for context).
        target: Target directory path (included in report for context).
        log_dir: Directory to save JSON report to. If None, skips file output.

    Returns:
        Report data as a dictionary. If log_dir was provided, the dict also
        contains a "report_file" key with the path to the saved JSON.
    """
    timestamp = datetime.now()

    report: dict[str, Any] = {
        "timestamp": timestamp.isoformat(),
        "source": str(source),
        "target": str(target),
        "dry_run": result.dry_run,
        "summary": {
            "synced": result.synced,
            "new": result.new,
            "modified": result.modified,
            "deleted": result.deleted,
            "errors": len(result.errors) if result.errors else 0,
            "duration_seconds": round(result.duration_seconds, 2),
        },
        "errors": result.errors or [],
    }

    # Persist JSON report if a log directory is configured
    report_path = None
    if log_dir:
        report_path = _save_json_report(report, log_dir, timestamp)
        report["report_file"] = str(report_path)

    return report


def format_terminal_report(
    result: SyncResult,
    source: Path,
    target: Path,
    report_path: str | None = None,
) -> str:
    """Format a human-readable terminal report with visual indicators.

    Args:
        result: The SyncResult from a completed sync operation.
        source: Source directory path.
        target: Target directory path.
        report_path: Path where JSON report was saved (displayed if provided).

    Returns:
        Multi-line formatted string ready for printing to stdout.

    Note:
        Dry-run output intentionally uses different framing ("Would sync...")
        to make it unambiguous that nothing actually happened.
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    separator = "━" * 36

    if result.dry_run:
        # Dry-run: emphasize that this is a preview, not a result
        lines = [
            "",
            f"🔍 Dry Run — no changes will be made",
            separator,
            f"  Would sync: {result.total_files} files",
            f"  Would create: {result.new} new files",
            f"  Would update: {result.modified} modified files",
            f"  Would remove: {result.deleted} deleted files",
            "",
            "  Run without --dry-run to execute.",
            "",
        ]
    else:
        # Actual run: show full stats with source/target context
        lines = [
            "",
            f"📁 Sync Report — {timestamp}",
            separator,
            f"  Source: {source}",
            f"  Target: {target}",
            "",
            f"  ✅ Synced:      {result.synced} files",
            f"  ➕ New:          {result.new}",
            f"  📝 Modified:     {result.modified}",
            f"  🗑️  Removed:     {result.deleted}",
            f"  ⚠️  Errors:      {len(result.errors) if result.errors else 0}",
            f"  ⏱️  Duration:    {result.duration_seconds:.1f}s",
        ]

        if report_path:
            lines.append("")
            lines.append(f"  Report saved: {report_path}")

        lines.append("")

    return "\n".join(lines)


def _save_json_report(
    report: dict[str, Any], log_dir: Path, timestamp: datetime
) -> Path:
    """Save report data to a timestamped JSON file.

    Args:
        report: The report dict to serialize.
        log_dir: Directory to write the file into (created if needed).
        timestamp: Used to generate a unique, sortable filename.

    Returns:
        Path to the written JSON file.
    """
    log_dir = Path(log_dir).expanduser()
    log_dir.mkdir(parents=True, exist_ok=True)

    # Filename format ensures chronological sorting in `ls` output
    filename = f"sync_{timestamp.strftime('%Y-%m-%d_%H%M%S')}.json"
    report_path = log_dir / filename

    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    logger.info("Report saved to: %s", report_path)
    return report_path
