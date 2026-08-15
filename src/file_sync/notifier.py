"""Optional webhook notification after a sync run.

Posts a compact JSON payload to any URL that accepts one — Slack incoming
webhooks, Discord, or an internal endpoint. ``requests`` is an optional
dependency; without it the notifier degrades to a warning rather than an
import error, so the core sync tool keeps working on a bare stdlib install.

This module reads the canonical report dict produced by ``reporter.py``.
It deliberately does not accept a flattened summary: reading counts from a
shape the pipeline never produces is what made every webhook report zeroes.
"""

import logging
from datetime import UTC, datetime
from typing import Any

try:
    import requests
except ImportError:  # pragma: no cover - exercised via patching in tests
    requests = None  # type: ignore

logger = logging.getLogger(__name__)


def _summary_of(report: dict[str, Any]) -> dict[str, Any]:
    """Return the report's summary block, tolerating a bare summary dict.

    A caller that already holds just the summary still gets sensible output,
    but the counts are always read from one place rather than guessed at.
    """
    summary = report.get("summary")
    return summary if isinstance(summary, dict) else report


def _format_message(report: dict[str, Any]) -> str:
    """Build the one-line human-readable notification text."""
    s = _summary_of(report)
    prefix = "[DRY RUN] " if report.get("dry_run") else ""
    return (
        f"{prefix}File Sync Complete: {s.get('synced', 0)} synced "
        f"({s.get('new', 0)} new, {s.get('modified', 0)} modified, "
        f"{s.get('deleted', 0)} deleted) "
        f"in {float(s.get('duration_seconds', 0.0)):.1f}s"
    )


def send_notification(webhook_url: str | None, report: dict[str, Any]) -> bool:
    """POST a sync report to a webhook.

    Args:
        webhook_url: Destination URL. Falsy disables notification.
        report: Canonical report dict from ``reporter.generate_report``.

    Returns:
        True when the endpoint accepted the payload (200/204), False for a
        disabled webhook, a dry run, a missing ``requests``, or any failure.
        Notification problems never fail a sync that already succeeded.
    """
    if not webhook_url or report.get("dry_run"):
        return False

    if requests is None:
        logger.warning("requests library not installed — skipping webhook notification")
        return False

    s = _summary_of(report)
    payload = {
        "text": _format_message(report),
        "timestamp": datetime.now(UTC).isoformat(),
        "source": report.get("source"),
        "target": report.get("target"),
        "summary": {
            "synced": s.get("synced", 0),
            "new": s.get("new", 0),
            "modified": s.get("modified", 0),
            "deleted": s.get("deleted", 0),
            "errors": s.get("errors", 0),
            "duration_seconds": s.get("duration_seconds", 0.0),
        },
    }

    try:
        response = requests.post(webhook_url, json=payload, timeout=10)
        return response.status_code in (200, 204)
    except Exception as e:
        logger.error("Webhook notification failed: %s", e)
        return False
