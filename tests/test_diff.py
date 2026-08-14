"""
Tests for the diff/change detection module.

Covers the three layers of diff.py:
    1. compute_hash     — single-file hashing correctness
    2. collect_file_hashes — directory scanning with exclusions
    3. compare_directories — full diff classification logic

Test strategy: We use pytest's tmp_path for isolated filesystem tests.
Each test creates exactly the file state it needs, which makes tests
self-documenting and independent of execution order.
"""

from pathlib import Path

from file_sync.diff import (
    FileChange,
    collect_file_hashes,
    compare_directories,
    compute_hash,
    _should_exclude,
)


class TestComputeHash:
    """Verify hash computation produces correct, deterministic digests."""

    def test_sha256_consistent(self, tmp_path: Path) -> None:
        """Same content should always produce the same hash (determinism check)."""
        f = tmp_path / "test.txt"
        f.write_text("hello world")

        hash1 = compute_hash(f, "sha256")
        hash2 = compute_hash(f, "sha256")
        assert hash1 == hash2

    def test_md5_produces_32_char_hex(self, tmp_path: Path) -> None:
        """MD5 digest should be exactly 32 hex characters."""
        f = tmp_path / "test.txt"
        f.write_text("test content")

        result = compute_hash(f, "md5")
        assert len(result) == 32
        assert all(c in "0123456789abcdef" for c in result)

    def test_sha256_produces_64_char_hex(self, tmp_path: Path) -> None:
        """SHA-256 digest should be exactly 64 hex characters."""
        f = tmp_path / "test.txt"
        f.write_text("test content")

        result = compute_hash(f, "sha256")
        assert len(result) == 64

    def test_different_content_different_hash(self, tmp_path: Path) -> None:
        """Different content must produce different hashes (collision sanity)."""
        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("content A")
        f2.write_text("content B")

        assert compute_hash(f1) != compute_hash(f2)


class TestCollectFileHashes:
    """Verify recursive directory scanning and pattern exclusion."""

    def test_finds_all_files(self, source_dir: Path) -> None:
        """Should hash every file in the tree, including nested ones."""
        hashes = collect_file_hashes(source_dir)
        # source_dir fixture has: readme.txt, data.csv, subdir/script.py, subdir/config.json
        assert len(hashes) == 4

    def test_excludes_patterns(self, source_dir: Path) -> None:
        """Files matching exclusion globs should be omitted from results."""
        # Add a .log file that should be filtered out
        (source_dir / "debug.log").write_text("log content")

        hashes = collect_file_hashes(source_dir, exclude_patterns=["*.log"])
        assert "debug.log" not in hashes
        assert len(hashes) == 4  # Original 4 files only; .log excluded

    def test_nonexistent_directory_returns_empty(self, tmp_path: Path) -> None:
        """Gracefully return empty dict for missing directory (don't crash)."""
        hashes = collect_file_hashes(tmp_path / "nope")
        assert hashes == {}

    def test_relative_paths_as_keys(self, source_dir: Path) -> None:
        """Dict keys must be relative paths from the scanned root."""
        hashes = collect_file_hashes(source_dir)
        assert "readme.txt" in hashes
        assert any("script.py" in key for key in hashes)


class TestCompareDirectories:
    """Verify the three-way classification: new, modified, deleted."""

    def test_all_new_when_target_empty(self, source_dir: Path, target_dir: Path) -> None:
        """All source files should be classified as 'new' against an empty target."""
        result = compare_directories(source_dir, target_dir)

        assert len(result.new) == 4
        assert len(result.modified) == 0
        assert len(result.deleted) == 0

    def test_no_changes_when_identical(self, source_dir: Path, populated_target: Path) -> None:
        """Identical trees should produce zero changes (idempotency baseline)."""
        result = compare_directories(source_dir, populated_target)

        assert result.total_changes == 0
        assert not result.has_changes

    def test_detects_modified_file(self, source_dir: Path, populated_target: Path) -> None:
        """A file with changed content should be detected as 'modified'."""
        (source_dir / "readme.txt").write_text("Updated content!")

        result = compare_directories(source_dir, populated_target)
        assert len(result.modified) == 1
        assert result.modified[0].path == "readme.txt"

    def test_detects_deleted_file(self, source_dir: Path, populated_target: Path) -> None:
        """Files in target but missing from source should be classified as 'deleted'."""
        (source_dir / "data.csv").unlink()

        result = compare_directories(source_dir, populated_target)
        assert len(result.deleted) == 1
        assert result.deleted[0].path == "data.csv"

    def test_mixed_changes(self, source_dir: Path, populated_target: Path) -> None:
        """Should correctly classify new + modified + deleted in a single pass."""
        # Set up all three change types simultaneously
        (source_dir / "new_file.txt").write_text("brand new")
        (source_dir / "readme.txt").write_text("changed")
        (source_dir / "data.csv").unlink()

        result = compare_directories(source_dir, populated_target)
        assert len(result.new) == 1
        assert len(result.modified) == 1
        assert len(result.deleted) == 1
        assert result.total_changes == 3


class TestShouldExclude:
    """Verify glob-based exclusion matching at both path and component levels."""

    def test_matches_glob_pattern(self) -> None:
        """Extension glob should match against filename."""
        assert _should_exclude("debug.log", ["*.log"]) is True

    def test_matches_directory_component(self) -> None:
        """Directory name pattern should match anywhere in the path."""
        assert _should_exclude(".git/config", [".git"]) is True

    def test_no_match_returns_false(self) -> None:
        """Non-matching paths should pass through."""
        assert _should_exclude("src/main.py", ["*.log", ".git"]) is False

    def test_nested_path_component_match(self) -> None:
        """Should match directory patterns even when deeply nested."""
        assert _should_exclude("src/__pycache__/module.pyc", ["__pycache__"]) is True
