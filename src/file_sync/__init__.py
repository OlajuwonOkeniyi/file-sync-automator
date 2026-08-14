"""
File Sync Automator — hash-based file synchronization tool.

This package implements a unidirectional directory sync engine that uses content
hashing (SHA-256 or MD5) to detect changes between a source and target directory.
It's designed as a lightweight alternative to rsync for environments where you need
deterministic, auditable sync operations with JSON reporting and webhook hooks.

Architecture:
    cli.py      → Argument parsing, orchestration of the sync pipeline
    config.py   → YAML config loading and validation into typed dataclasses
    diff.py     → Change detection via recursive hashing and set comparison
    sync.py     → File copy/update/delete engine that applies diffs
    reporter.py → JSON + terminal report generation
    notifier.py → Optional webhook POST for CI/CD or Slack integration
"""

__version__ = "1.0.0"
