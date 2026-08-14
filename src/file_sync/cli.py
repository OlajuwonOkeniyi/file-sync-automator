"""
CLI entry point for file-sync-automator.

This module owns the full orchestration pipeline: parse args → load config →
run sync → generate report → send notification. It's intentionally a thin
orchestrator — all domain logic lives in dedicated modules.

Design choice: CLI flags override YAML config values. This lets users set
conservative defaults in config (e.g., dry_run: true) while still being able
to run `--no-dry-run` from the command line when they're confident.
"""

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import SyncConfig, load_config
from .notifier import send_notification
from .reporter import format_terminal_report, generate_report
from .sync import SyncEngine


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with all supported flags.

    Returns:
        Configured ArgumentParser instance.
    """
    parser = argparse.ArgumentParser(
        prog="file_sync",
        description="Hash-based file synchronization tool.",
        epilog="Example: python -m file_sync --config config/sync_config.yaml --dry-run",
    )
    parser.add_argument(
        "--config", "-c",
        type=Path,
        default=Path("config/sync_config.yaml"),
        help="Path to YAML config file (default: config/sync_config.yaml)",
    )
    parser.add_argument(
        "--dry-run", "-n",
        action="store_true",
        help="Show what would happen without making changes",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging output",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def setup_logging(verbose: bool = False) -> None:
    """Configure logging based on verbosity level.

    Args:
        verbose: If True, sets DEBUG level. Otherwise INFO.

    Note:
        Using basicConfig here means this should only be called once per process.
        The time-only format (%H:%M:%S) keeps log output compact for terminal use —
        JSON reports already capture full timestamps for audit trails.
    """
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def main(argv: list[str] | None = None) -> int:
    """Main entry point — orchestrates the entire sync pipeline.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]). Accepting this
              parameter explicitly makes the function testable without monkeypatching.

    Returns:
        Exit code: 0 for success, 1 for any errors during sync.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    # Load config — fail fast with a clear message if config is broken
    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    # CLI flags take precedence over config file values (OR semantics: if either
    # requests dry_run/verbose, we enable it). This is the least-surprise behavior.
    dry_run = args.dry_run or config.dry_run
    verbose = args.verbose or config.verbose

    setup_logging(verbose)

    # Wire up the sync engine with all config-derived parameters
    engine = SyncEngine(
        source=config.source,
        target=config.target,
        exclude_patterns=config.exclude_patterns,
        algorithm=config.hash_algorithm,
        delete=config.delete,
    )

    result = engine.run(dry_run=dry_run)

    # Generate structured report (optionally persisted to disk as JSON)
    report = generate_report(
        result,
        source=config.source,
        target=config.target,
        log_dir=config.log_dir,
    )

    # Print human-readable summary to terminal
    report_path = report.get("report_file")
    terminal_output = format_terminal_report(
        result,
        source=config.source,
        target=config.target,
        report_path=report_path,
    )
    print(terminal_output)

    # Webhook fires only on real runs — no point notifying about dry runs
    if config.webhook_url and not dry_run:
        send_notification(config.webhook_url, report)

    return 1 if result.has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
