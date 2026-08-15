"""Sync report generation — JSON artefact plus human-readable terminal output.

The report dict produced by :func:`generate_report` is the single canonical
object that flows through the rest of the pipeline. ``cli.py`` builds it once
and hands the same dict to both :func:`format_terminal_report` and
``notifier.send_notification``. Everything downstream reads the same shape, so
there is no opportunity for two modules to disagree about where a count lives.

Report schema (matches ``sample_output/sync_report.json``)::

    {
      "timestamp":  ISO-8601 UTC string,
      "source":     str | None,
      "target":     str | None,
      "dry_run":    bool,
      "summary": {
        "synced": int, "new": int, "modified": int, "deleted": int,
        "errors": int,              # count, for at-a-glance scanning
        "duration_seconds": float,
      },
      "errors":      [str, ...],    # full messages live at the top level
      "report_file": str | None,    # path written to, when log_dir is set
    }

Why counts in ``summary`` but messages at the top level: the summary block is
what a dashboard or webhook renders, and it should stay flat and numeric. The
error strings can be long and are only read when something has gone wrong, so
they sit outside the block a notifier interpolates into a message.
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _extract(summary: Any) -> dict[str, Any]:
    """Normalise a SyncResult (or a plain dict) into the summary fields.

    Accepting both keeps the function usable from tests and from any caller
    that has already flattened a result, without the caller needing to know
    which form the reporter wants.
    """
    if isinstance(summary, dict):
        get = summary.get
    elif summary is not None:

        def get(key, default=None):
            return getattr(summary, key, default)
    else:

        def get(key, default=None):
            return default

    errors = get("errors", []) or []
    return {
        "synced": get("synced", 0) or 0,
        "new": get("new", 0) or 0,
        "modified": get("modified", 0) or 0,
        "deleted": get("deleted", 0) or 0,
        "errors": list(errors),
        "duration_seconds": get("duration_seconds", None),
        "dry_run": bool(get("dry_run", False)),
    }


def generate_report(
    summary: Any = None,
    duration: float | None = None,
    *,
    source: Any = None,
    target: Any = None,
    log_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build the canonical report dict, persisting it to disk when asked.

    Args:
        summary: A ``SyncResult`` (or an equivalent dict) to report on.
        duration: Wall-clock seconds. When omitted, taken from the result's
            own ``duration_seconds`` — the caller should not have to thread a
            value the result already carries.
        source: Source directory, for the report header.
        target: Target directory, for the report header.
        log_dir: When set, the report is written there as JSON and the path is
            recorded in ``report_file``.

    Returns:
        The report dict described in the module docstring.
    """
    fields = _extract(summary)

    # Prefer an explicit duration, else the one the sync engine measured.
    # Previously neither was consulted from the CLI and every report read 0.0s.
    if duration is None:
        duration = fields["duration_seconds"]
    if duration is None:
        duration = 0.0

    report: dict[str, Any] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "source": str(source) if source is not None else None,
        "target": str(target) if target is not None else None,
        "dry_run": fields["dry_run"],
        "summary": {
            "synced": fields["synced"],
            "new": fields["new"],
            "modified": fields["modified"],
            "deleted": fields["deleted"],
            "errors": len(fields["errors"]),
            # Six decimals, not three: a small sync legitimately finishes in
            # under half a millisecond, and rounding that to 0.0 is
            # indistinguishable from a duration that was never measured — the
            # bug this field used to have.
            "duration_seconds": round(float(duration), 6),
        },
        "errors": fields["errors"],
        "report_file": None,
    }

    # Persisting is part of generating a report, not a separate step a caller
    # has to remember. save_json_report used to exist but nothing ever called
    # it, so log_dir was configured and silently ignored.
    if log_dir:
        path = save_json_report(report, log_dir)
        if path is not None:
            report["report_file"] = str(path)

    return report


def save_json_report(report: dict[str, Any], log_dir: str | Path | None) -> Path | None:
    """Write a report dict to ``log_dir`` as a timestamped JSON file.

    Args:
        report: A report dict from :func:`generate_report`.
        log_dir: Directory to write into; created if missing. ``None`` is a
            no-op so callers can pass an unset config value straight through.

    Returns:
        Path written to, or ``None`` if no ``log_dir`` was given or the write
        failed. A failed report must not fail the sync that already succeeded,
        so write errors are logged and swallowed.
    """
    if not log_dir:
        return None

    directory = Path(log_dir).expanduser()
    now = datetime.now(UTC)
    file_path = directory / f"sync_{now.strftime('%Y-%m-%d_%H%M%S')}.json"

    try:
        directory.mkdir(parents=True, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    except OSError as e:
        logger.error("Could not write report to %s: %s", file_path, e)
        return None

    return file_path


def _format_duration(seconds: float) -> str:
    """Render a duration so a fast run does not look like a broken one.

    A sub-millisecond sync formatted as "%.1f" prints "0.0s", which is
    indistinguishable from a duration that was never measured. Sub-second runs
    are shown in milliseconds so the reader can tell "quick" from "missing".
    """
    if seconds < 1.0:
        return f"{seconds * 1000:.1f}ms"
    return f"{seconds:.1f}s"


def format_terminal_report(report: dict[str, Any]) -> str:
    """Render a report dict as the human-readable terminal summary.

    Args:
        report: A report dict from :func:`generate_report`.

    Returns:
        Multi-line string ready to print.
    """
    s = report.get("summary", {})
    new = s.get("new", 0)
    modified = s.get("modified", 0)
    deleted = s.get("deleted", 0)
    duration = s.get("duration_seconds", 0.0)

    if report.get("dry_run"):
        # "Would sync" counts every planned operation, matching what `synced`
        # means on a real run. Counting only new+modified made the dry-run
        # total disagree with the real-run total for the same changeset.
        lines = [
            "\n🔍 Dry Run — no changes will be made",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"  Source: {report.get('source')}",
            f"  Target: {report.get('target')}",
            "",
            f"  Would sync:     {new + modified + deleted} files",
            f"  Would create:   {new} new files",
            f"  Would update:   {modified} modified files",
            f"  Would remove:   {deleted} deleted files",
            "\n  Re-run with --no-dry-run to execute.",
        ]
    else:
        lines = [
            f"\n📁 Sync Report — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"  Source: {report.get('source')}",
            f"  Target: {report.get('target')}",
            "",
            f"  ✅ Synced:      {s.get('synced', 0)} files",
            f"  ➕ New:          {new}",
            f"  📝 Modified:     {modified}",
            f"  🗑️  Removed:     {deleted}",
            f"  ⚠️  Errors:      {s.get('errors', 0)}",
            f"  ⏱️  Duration:    {_format_duration(duration)}",
        ]

    if report.get("report_file"):
        lines.append(f"\n  Report saved: {report['report_file']}")

    return "\n".join(lines)
