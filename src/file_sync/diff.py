"""
Change detection via file hash comparison.

This module is the "brain" of the sync tool — it compares source and target
directory trees by computing content hashes, then classifies every file as
new, modified, or deleted. The sync engine (sync.py) then acts on these diffs.

Algorithm:
    1. Recursively walk both source and target, computing a hash per file
    2. Files in source but not target → "new"
    3. Files in both but with different hashes → "modified"
    4. Files in target but not source → "deleted"

Why content hashing instead of mtime:
    - mtimes are unreliable across filesystems (FAT32, network drives, WSL)
    - Hashing gives us deterministic, content-based change detection
    - SHA-256 default trades ~10% speed vs MD5 for collision resistance

Performance note:
    For very large directories (100k+ files), consider using MD5 via config.
    The 64KB read buffer balances memory usage vs syscall overhead.
"""

import hashlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)

# Type alias constraining valid hash algorithms
HashAlgorithm = Literal["md5", "sha256"]


@dataclass
class FileChange:
    """Represents a single detected file change.

    Attributes:
        path: Relative path from the root directory (e.g., "subdir/file.txt").
        change_type: Classification of the change.
        source_hash: Hash of the file in source (None for deleted files).
        target_hash: Hash of the file in target (None for new files).
        size_bytes: File size — used for reporting, not for diff logic.
    """

    path: str
    change_type: Literal["new", "modified", "deleted"]
    source_hash: str | None = None
    target_hash: str | None = None
    size_bytes: int = 0


@dataclass
class DiffResult:
    """Aggregated results of a directory comparison.

    This is the contract between the diff module and the sync engine —
    sync.py consumes these lists to decide what operations to perform.
    """

    new: list[FileChange] = field(default_factory=list)
    modified: list[FileChange] = field(default_factory=list)
    deleted: list[FileChange] = field(default_factory=list)

    @property
    def total_changes(self) -> int:
        return len(self.new) + len(self.modified) + len(self.deleted)

    @property
    def has_changes(self) -> bool:
        return self.total_changes > 0


def compute_hash(filepath: Path, algorithm: HashAlgorithm = "sha256") -> str:
    """Compute the content hash of a file using streaming reads.

    Args:
        filepath: Path to the file to hash.
        algorithm: Hash algorithm to use ('md5' or 'sha256').

    Returns:
        Hex digest string of the file's content hash.

    Note:
        Uses 64KB chunks to avoid loading entire files into memory.
        This is important for large binary files (media, archives).
    """
    hash_func = hashlib.md5() if algorithm == "md5" else hashlib.sha256()
    buffer_size = 65536  # 64KB — sweet spot between memory and syscall count

    with open(filepath, "rb") as f:
        while chunk := f.read(buffer_size):
            hash_func.update(chunk)

    return hash_func.hexdigest()


def collect_file_hashes(
    directory: Path,
    exclude_patterns: list[str] | None = None,
    algorithm: HashAlgorithm = "sha256",
) -> dict[str, str]:
    """Walk a directory tree and compute hashes for all non-excluded files.

    Args:
        directory: Root directory to scan.
        exclude_patterns: Glob patterns for files/dirs to skip (e.g., "*.log", ".git").
        algorithm: Hash algorithm to use.

    Returns:
        Dict mapping relative file paths (as strings) to their hash digests.
        Empty dict if directory doesn't exist.
    """
    exclude_patterns = exclude_patterns or []
    hashes: dict[str, str] = {}

    if not directory.exists():
        logger.warning("Directory does not exist: %s", directory)
        return hashes

    for filepath in directory.rglob("*"):
        if not filepath.is_file():
            continue

        # Use relative path as the canonical key — this makes source/target
        # comparison possible regardless of where they're mounted
        relative = str(filepath.relative_to(directory))

        if _should_exclude(relative, exclude_patterns):
            logger.debug("Excluding: %s", relative)
            continue

        try:
            hashes[relative] = compute_hash(filepath, algorithm)
        except (OSError, PermissionError) as e:
            # Log and skip — one unreadable file shouldn't abort the entire scan
            logger.warning("Could not hash %s: %s", relative, e)

    return hashes


def compare_directories(
    source: Path,
    target: Path,
    exclude_patterns: list[str] | None = None,
    algorithm: HashAlgorithm = "sha256",
) -> DiffResult:
    """Compare source and target directories to produce a complete diff.

    This is the main entry point for change detection. It hashes both trees
    independently, then performs set-difference operations to classify each file.

    Args:
        source: Source directory (the "truth" — what target should look like).
        target: Target directory (the mirror/backup being synchronized).
        exclude_patterns: Glob patterns to skip during scanning.
        algorithm: Hash algorithm for content comparison.

    Returns:
        DiffResult containing categorized lists of all detected changes.
    """
    logger.info("Comparing %s -> %s", source, target)

    # Hash both trees independently — O(n) disk reads per tree
    source_hashes = collect_file_hashes(source, exclude_patterns, algorithm)
    target_hashes = collect_file_hashes(target, exclude_patterns, algorithm)

    result = DiffResult()

    # Pass 1: Iterate source to find new and modified files
    for rel_path, src_hash in source_hashes.items():
        source_file = source / rel_path

        if rel_path not in target_hashes:
            # File exists in source but not target → needs to be copied
            result.new.append(
                FileChange(
                    path=rel_path,
                    change_type="new",
                    source_hash=src_hash,
                    size_bytes=source_file.stat().st_size,
                )
            )
        elif target_hashes[rel_path] != src_hash:
            # File exists in both but content differs → needs update
            result.modified.append(
                FileChange(
                    path=rel_path,
                    change_type="modified",
                    source_hash=src_hash,
                    target_hash=target_hashes[rel_path],
                    size_bytes=source_file.stat().st_size,
                )
            )

    # Pass 2: Iterate target to find deleted files (in target but gone from source)
    for rel_path in target_hashes:
        if rel_path not in source_hashes:
            target_file = target / rel_path
            result.deleted.append(
                FileChange(
                    path=rel_path,
                    change_type="deleted",
                    target_hash=target_hashes[rel_path],
                    size_bytes=target_file.stat().st_size,
                )
            )

    logger.info(
        "Diff complete: %d new, %d modified, %d deleted",
        len(result.new),
        len(result.modified),
        len(result.deleted),
    )
    return result


def _should_exclude(relative_path: str, patterns: list[str]) -> bool:
    """Check if a relative path matches any exclusion pattern.

    Matching is done at two levels:
        1. Against the full relative path (catches patterns like "logs/*.log")
        2. Against each individual path component (catches dir names like ".git"
           regardless of depth)

    Args:
        relative_path: File path relative to the scanned root.
        patterns: List of glob patterns to check against.

    Returns:
        True if the path should be excluded from processing.
    """
    from fnmatch import fnmatch

    path_parts = Path(relative_path).parts
    for pattern in patterns:
        # Match against full relative path (e.g., "subdir/file.log" vs "*.log")
        if fnmatch(relative_path, pattern):
            return True
        # Match against individual components (e.g., ".git" in "src/.git/config")
        for part in path_parts:
            if fnmatch(part, pattern):
                return True
    return False
