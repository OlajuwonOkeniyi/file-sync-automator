"""
Core sync engine — copies, updates, and removes files to mirror source to target.

This module implements the "apply" phase of the sync pipeline. It receives a
DiffResult from diff.py and executes the corresponding filesystem operations
(copy, overwrite, delete). Every operation is wrapped in try/except so that a
single file failure doesn't abort the entire sync — errors are collected and
reported at the end.

Key design decisions:
    - shutil.copy2 preserves metadata (mtime, permissions) — important for
      backup scenarios where you want the mirror to be a true replica
    - Empty parent directories are cleaned up after deletions to prevent
      accumulating ghost directory trees
    - Dry-run mode is a first-class concept: the engine reports exactly what
      it *would* do, which makes it safe to run in cron with dry_run=True as
      a monitoring/alerting mechanism
"""

import logging
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from .diff import DiffResult, FileChange, HashAlgorithm, compare_directories

logger = logging.getLogger(__name__)


@dataclass
class SyncResult:
    """Results of a sync operation — the output contract for consumers.

    Attributes:
        synced: Total files processed (new + modified + deleted).
        new: Count of newly copied files.
        modified: Count of overwritten files.
        deleted: Count of removed files.
        errors: List of error messages for operations that failed.
        duration_seconds: Wall-clock time for the entire sync.
        dry_run: Whether this was a simulated run.
    """

    synced: int = 0
    new: int = 0
    modified: int = 0
    deleted: int = 0
    errors: list[str] | None = None
    duration_seconds: float = 0.0
    dry_run: bool = False

    def __post_init__(self) -> None:
        if self.errors is None:
            self.errors = []

    @property
    def total_files(self) -> int:
        return self.new + self.modified + self.deleted

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)


class SyncEngine:
    """Performs directory synchronization based on hash comparison.

    The engine is stateless between runs — each call to run() performs a fresh
    diff and applies changes. This makes it safe for repeated cron invocations
    without worrying about stale state.

    Args:
        source: Source directory path (the "truth").
        target: Target directory path (the mirror/backup).
        exclude_patterns: File/directory patterns to skip during scanning.
        algorithm: Hash algorithm for change detection ('sha256' or 'md5').
        delete: Whether to remove files from target that don't exist in source.
                Set to False for append-only backup scenarios.
    """

    def __init__(
        self,
        source: Path,
        target: Path,
        exclude_patterns: list[str] | None = None,
        algorithm: HashAlgorithm = "sha256",
        delete: bool = True,
    ) -> None:
        # Resolve paths eagerly so all downstream operations use absolute paths
        self.source = Path(source).expanduser().resolve()
        self.target = Path(target).expanduser().resolve()
        self.exclude_patterns = exclude_patterns or []
        self.algorithm = algorithm
        self.delete = delete

    def run(self, dry_run: bool = False) -> SyncResult:
        """Execute the full sync pipeline: diff → apply → report.

        Args:
            dry_run: If True, computes the diff and reports what would change
                     but does not touch the filesystem.

        Returns:
            SyncResult with counts of operations performed and any errors.
        """
        # perf_counter, not time(): it is monotonic and high-resolution.
        # Wall-clock time can be stepped backwards by an NTP correction during
        # a long sync, which would report a negative duration.
        start_time = time.perf_counter()
        result = SyncResult(dry_run=dry_run)

        # Fail fast: source must exist (target can be created)
        if not self.source.exists():
            result.errors.append(f"Source directory does not exist: {self.source}")
            result.duration_seconds = time.perf_counter() - start_time
            return result

        # Auto-create target directory tree — common for first-run scenarios
        if not self.target.exists():
            if dry_run:
                logger.info("Would create target directory: %s", self.target)
            else:
                self.target.mkdir(parents=True, exist_ok=True)
                logger.info("Created target directory: %s", self.target)

        # Phase 1: Detect what changed
        diff = compare_directories(self.source, self.target, self.exclude_patterns, self.algorithm)

        # Phase 2: Apply changes (or simulate them in dry-run mode)
        result.new = self._sync_new_files(diff.new, dry_run, result)
        result.modified = self._sync_modified_files(diff.modified, dry_run, result)

        if self.delete:
            result.deleted = self._sync_deleted_files(diff.deleted, dry_run, result)

        result.synced = result.new + result.modified + result.deleted
        result.duration_seconds = time.perf_counter() - start_time

        return result

    def get_diff(self) -> DiffResult:
        """Get the diff without performing any sync.

        Returns:
            DiffResult showing what would change. Useful for preview UIs
            or integration testing without side effects.
        """
        return compare_directories(self.source, self.target, self.exclude_patterns, self.algorithm)

    def _sync_new_files(self, changes: list[FileChange], dry_run: bool, result: SyncResult) -> int:
        """Copy new files from source to target.

        Args:
            changes: List of FileChange objects classified as "new".
            dry_run: Whether to simulate or actually copy.
            result: Mutable SyncResult to append errors to.

        Returns:
            Count of successfully processed files.
        """
        count = 0
        for change in changes:
            src = self.source / change.path
            dst = self.target / change.path

            if dry_run:
                logger.info("Would copy (new): %s", change.path)
                count += 1
                continue

            try:
                # Ensure parent dirs exist (handles nested new files)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)  # copy2 preserves mtime + permissions
                logger.debug("Copied (new): %s", change.path)
                count += 1
            except (OSError, shutil.Error) as e:
                error_msg = f"Failed to copy {change.path}: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)

        return count

    def _sync_modified_files(
        self, changes: list[FileChange], dry_run: bool, result: SyncResult
    ) -> int:
        """Overwrite modified files in target with source versions.

        Args:
            changes: List of FileChange objects classified as "modified".
            dry_run: Whether to simulate or actually overwrite.
            result: Mutable SyncResult to append errors to.

        Returns:
            Count of successfully processed files.
        """
        count = 0
        for change in changes:
            src = self.source / change.path
            dst = self.target / change.path

            if dry_run:
                logger.info("Would update (modified): %s", change.path)
                count += 1
                continue

            try:
                shutil.copy2(src, dst)
                logger.debug("Updated (modified): %s", change.path)
                count += 1
            except (OSError, shutil.Error) as e:
                error_msg = f"Failed to update {change.path}: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)

        return count

    def _sync_deleted_files(
        self, changes: list[FileChange], dry_run: bool, result: SyncResult
    ) -> int:
        """Remove files from target that no longer exist in source.

        Args:
            changes: List of FileChange objects classified as "deleted".
            dry_run: Whether to simulate or actually delete.
            result: Mutable SyncResult to append errors to.

        Returns:
            Count of successfully processed files.
        """
        count = 0
        for change in changes:
            dst = self.target / change.path

            if dry_run:
                logger.info("Would remove (deleted): %s", change.path)
                count += 1
                continue

            try:
                dst.unlink()
                logger.debug("Removed (deleted): %s", change.path)
                # Clean up empty parent directories left behind
                self._cleanup_empty_parents(dst.parent)
                count += 1
            except (OSError, FileNotFoundError) as e:
                error_msg = f"Failed to remove {change.path}: {e}"
                logger.error(error_msg)
                result.errors.append(error_msg)

        return count

    def _cleanup_empty_parents(self, directory: Path) -> None:
        """Remove empty parent directories up to (but not including) the target root.

        This prevents ghost directory trees from accumulating when all files in
        a subdirectory are deleted. Walks upward from the given directory, removing
        each empty dir until it hits a non-empty one or the target root.

        Args:
            directory: Starting directory to check (typically the parent of a
                       just-deleted file).
        """
        try:
            while directory != self.target and not any(directory.iterdir()):
                directory.rmdir()
                logger.debug("Removed empty directory: %s", directory)
                directory = directory.parent
        except OSError:
            pass  # Directory not empty or permission issue — both acceptable
