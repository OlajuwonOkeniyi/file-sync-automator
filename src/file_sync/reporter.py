import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def generate_report(
    summary: Any = None, duration: float = 0.0, **kwargs: Any
) -> dict[str, Any]:
    # Handle positional or keyword duration
    dur = kwargs.pop("duration", duration)

    # Handle both dict and dataclass/object for summary
    if isinstance(summary, dict):
        sum_dict = summary
    elif summary is not None:
        sum_dict = {
            "synced": getattr(summary, "synced", 0),
            "new": getattr(summary, "new", 0),
            "modified": getattr(summary, "modified", 0),
            "deleted": getattr(summary, "deleted", 0),
            "errors": getattr(summary, "errors", []),
        }
    else:
        sum_dict = {}

    source = kwargs.get("source", sum_dict.get("source"))
    target = kwargs.get("target", sum_dict.get("target"))
    dry_run = kwargs.get("dry_run", sum_dict.get("dry_run", False))

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": round(dur, 3),
        "source": str(source) if source else None,
        "target": str(target) if target else None,
        "dry_run": bool(dry_run),
        "summary": sum_dict,
    }


def format_terminal_report(
    summary: dict[str, Any] | Any, duration: float = 0.0, **kwargs: Any
) -> str:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if isinstance(summary, dict):
        synced = summary.get("synced", 0)
        new = summary.get("new", 0)
        modified = summary.get("modified", 0)
        deleted = summary.get("deleted", 0)
        errors = summary.get("errors", [])
        source = kwargs.get("source") or summary.get("source", "")
        target = kwargs.get("target") or summary.get("target", "")
        is_dry = kwargs.get("dry_run", summary.get("dry_run", False))
    else:
        synced = getattr(summary, "synced", 0)
        new = getattr(summary, "new", 0)
        modified = getattr(summary, "modified", 0)
        deleted = getattr(summary, "deleted", 0)
        errors = getattr(summary, "errors", [])
        source = kwargs.get("source") or getattr(summary, "source", "")
        target = kwargs.get("target") or getattr(summary, "target", "")
        is_dry = kwargs.get("dry_run", getattr(summary, "dry_run", False))

    if is_dry:
        lines = [
            "\n🔍 Dry Run — no changes will be made",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"  Would sync:     {new + modified} files",
            f"  Would create:   {new} new files",
            f"  Would update:   {modified} modified files",
            f"  Would remove:   {deleted} deleted files",
            "\n  Run without --dry-run to execute.",
        ]
    else:
        lines = [
            f"\n📁 Sync Report — {timestamp}",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            f"  Source: {source}",
            f"  Target: {target}",
            "",
            f"  ✅ Synced:      {synced} files",
            f"  ➕ New:          {new}",
            f"  📝 Modified:     {modified}",
            f"  🗑️  Removed:     {deleted}",
            f"  ⚠️  Errors:      {len(errors)}",
            f"  ⏱️  Duration:    {duration:.1f}s",
        ]
    return "\n".join(lines)


def save_json_report(
    summary: dict[str, Any] | Any,
    duration: float = 0.0,
    log_dir: str | Path | None = None,
    **kwargs: Any,
) -> Path | None:
    target_dir = log_dir or kwargs.get("log_directory")
    if not target_dir:
        return None

    path = Path(target_dir)
    path.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    filename = f"sync_{now.strftime('%Y-%m-%d_%H%M%S')}.json"
    file_path = path / filename

    data = generate_report(summary, duration, log_dir=log_dir, **kwargs)

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    return file_path