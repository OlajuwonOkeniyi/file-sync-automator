import logging
from datetime import datetime, timezone
from typing import Any

try:
    import requests
except ImportError:
    requests = None  # type: ignore

logger = logging.getLogger("file_sync")


def _format_message(summary: dict[str, Any], duration: float = 0.0) -> str:
    prefix = "[DRY RUN] " if summary.get("dry_run") else ""
    return (
        f"{prefix}File Sync Complete: {summary.get('synced', 0)} synced "
        f"({summary.get('new', 0)} new, {summary.get('modified', 0)} modified, {summary.get('deleted', 0)} deleted) "
        f"in {duration:.1f}s"
    )


def send_notification(
    webhook_url: str | None, summary: dict[str, Any], duration: float = 0.0
) -> bool:
    if not webhook_url or summary.get("dry_run"):
        return False

    if requests is None:
        logger.warning("requests library not installed — skipping webhook notification")
        return False

    payload = {
        "text": _format_message(summary, duration),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": summary.get("source"),
        "target": summary.get("target"),
        "summary": {
            "synced": summary.get("synced", 0),
            "new": summary.get("new", 0),
            "modified": summary.get("modified", 0),
            "deleted": summary.get("deleted", 0),
            "errors": len(summary.get("errors", [])),
            "duration_seconds": round(duration, 3),
        },
    }

    try:
        response = requests.post(webhook_url, json=payload, timeout=10)
        return response.status_code in (200, 204)
    except Exception as e:
        logger.error(f"Webhook notification failed: {e}")
        return False