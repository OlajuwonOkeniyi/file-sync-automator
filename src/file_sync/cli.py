"""
CLI entry point for file-sync-automator.

This module owns the full orchestration pipeline: parse args → load config →
run sync → generate report → send notification. It's intentionally a thin
orchestrator — all domain logic lives in dedicated modules.

Design choice: CLI flags override YAML config values in both directions.
`--dry-run` forces a simulation even when the config says otherwise, and
`--no-dry-run` forces a real run even when the config sets `dry_run: true`.
Both directions matter: a config-level `dry_run: true` is a sensible safe
default, but only if something can actually turn it off.
"""

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .config import load_config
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
        "--config",
        "-c",
        type=Path,
        default=Path("config/sync_config.yaml"),
        help="Path to YAML config file (default: config/sync_config.yaml)",
    )
    # Mutually exclusive so `--dry-run --no-dry-run` is rejected at parse time
    # rather than resolving to whichever branch happens to be checked first.
    dry_group = parser.add_mutually_exclusive_group()
    dry_group.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Show what would happen without making changes",
    )
    dry_group.add_argument(
        "--no-dry-run",
        action="store_true",
        help="Force a real run even if the config file sets dry_run: true",
    )
    parser.add_argument(
        "--verbose",
        "-v",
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

    # Explicit CLI flags win over the config in whichever direction they point;
    # with neither flag the config value stands. The previous `args.dry_run or
    # config.dry_run` had no off switch, so `dry_run: true` in a config made the
    # tool a permanent no-op with no way to override it from the command line.
    if args.no_dry_run:
        dry_run = False
    elif args.dry_run:
        dry_run = True
    else:
        dry_run = config.dry_run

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

    # One canonical report object flows to every consumer below. Building it
    # once — rather than letting each consumer re-derive the numbers from a
    # different object — is what keeps the terminal output, the JSON artefact
    # and the webhook payload from drifting apart.
    report = generate_report(
        result,
        source=config.source,
        target=config.target,
        log_dir=config.log_dir,
    )

    print(format_terminal_report(report))

    # Webhook fires only on real runs — no point notifying about dry runs
    if config.webhook_url and not dry_run:
        send_notification(config.webhook_url, report)

    return 1 if result.has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
