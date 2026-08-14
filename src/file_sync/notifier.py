"""
Webhook notification — posts sync summary to a configured URL.

This module provides fire-and-forget webhook integration for post-sync
notifications. It's designed to work with any service that accepts a JSON POST
(Slack Incoming Webhooks, Discord, custom endpoints, etc.).

The `requests` library is an optional dependency — the notifier degrades
gracefully if it's not installed (logs a warning and returns False). This keeps
the core sync tool usable without pulling in a network dependency when webhooks
aren't needed.

Why not urllib: requests gives us timeout handling, raise_for_status(), and
cleaner error messages with minimal code. Worth the optional dep.
"""

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def send_notification(webhook_url: str, report: dict[str, Any]) -> bool:
    """Post sync report summary to a webhook URL.

    The payload includes both a human-readable `text` field (for Slack/Discord
    rendering) and structured `summary` data (for custom integrations that want
    to parse the numbers).

    Args:
        webhook_url: The URL to POST the notification to (e.g., Slack webhook).
        report: The full sync report dict as produced by reporter.generate_report().

    Returns:
        True if notification sent successfully, False on any failure.
        Failures are logged but never raise — notification is best-effort.
    """
    try:
        import requests
    except ImportError:
        logger.warning(
            "requests library not installed — skipping webhook notification. "
            "Install with: pip install requests"
        )
        return False

    summary = report.get("summary", {})
    payload = {
        "text": _format_message(report),  # Human-readable for chat integrations
        "timestamp": report.get("timestamp"),
        "source": report.get("source"),
        "target": report.get("target"),
        "summary": summary,  # Structured data for programmatic consumers
    }

    try:
        response = requests.post(
            webhook_url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10,  # Don't let a slow webhook block the sync process
        )
        response.raise_for_status()
        logger.info("Webhook notification sent successfully")
        return True
    except requests.RequestException as e:
        # Log and move on — sync already succeeded, notification is bonus
        logger.error("Failed to send webhook notification: %s", e)
        return False


def _format_message(report: dict[str, Any]) -> str:
    """Format a concise text summary for the webhook payload.

    Args:
        report: The full sync report dict.

    Returns:
        One-line summary string suitable for chat display.
    """
    summary = report.get("summary", {})
    dry_run = report.get("dry_run", False)
    prefix = "[DRY RUN] " if dry_run else ""

    return (
        f"{prefix}File Sync Complete: "
        f"{summary.get('synced', 0)} synced "
        f"({summary.get('new', 0)} new, "
        f"{summary.get('modified', 0)} modified, "
        f"{summary.get('deleted', 0)} deleted) "
        f"in {summary.get('duration_seconds', 0):.1f}s"
    )
