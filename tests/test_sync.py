"""
Tests for the core sync engine.

These tests exercise the SyncEngine's actual file manipulation behavior —
copying, overwriting, deleting — using real filesystem operations against
pytest's tmp_path. This gives us confidence that path handling, directory
creation, and error recovery all work end-to-end.

Test organization:
    TestSyncEngine  → Integration tests for the engine's run() method
    TestSyncResult  → Unit tests for the result dataclass properties
"""

from pathlib import Path

from file_sync.sync import SyncEngine, SyncResult


class TestSyncEngine:
    """Integration tests for the sync engine's run() method."""

    def test_initial_sync_copies_all_files(self, source_dir: Path, target_dir: Path) -> None:
        """First sync against empty target should copy everything."""
        engine = SyncEngine(source=source_dir, target=target_dir)
        result = engine.run()

        assert result.new == 4
        assert result.modified == 0
        assert result.deleted == 0
        assert result.synced == 4
        assert not result.has_errors

        # Verify actual filesystem state — not just counts
        assert (target_dir / "readme.txt").exists()
        assert (target_dir / "subdir" / "script.py").exists()

    def test_dry_run_makes_no_changes(self, source_dir: Path, target_dir: Path) -> None:
        """Dry run should report what would happen without touching the filesystem."""
        engine = SyncEngine(source=source_dir, target=target_dir)
        result = engine.run(dry_run=True)

        assert result.dry_run is True
        assert result.new == 4
        # Critical assertion: target must remain empty
        assert list(target_dir.iterdir()) == []

    def test_syncs_modified_files(self, source_dir: Path, populated_target: Path) -> None:
        """Modified source files should overwrite their target counterparts."""
        new_content = "This content has been updated"
        (source_dir / "readme.txt").write_text(new_content)

        engine = SyncEngine(source=source_dir, target=populated_target)
        result = engine.run()

        assert result.modified == 1
        # Verify content was actually overwritten (not just counted)
        assert (populated_target / "readme.txt").read_text() == new_content

    def test_deletes_removed_files(self, source_dir: Path, populated_target: Path) -> None:
        """Files removed from source should be deleted from target."""
        (source_dir / "data.csv").unlink()

        engine = SyncEngine(source=source_dir, target=populated_target, delete=True)
        result = engine.run()

        assert result.deleted == 1
        assert not (populated_target / "data.csv").exists()

    def test_no_delete_option(self, source_dir: Path, populated_target: Path) -> None:
        """With delete=False, orphaned target files should be preserved."""
        (source_dir / "data.csv").unlink()

        engine = SyncEngine(source=source_dir, target=populated_target, delete=False)
        result = engine.run()

        assert result.deleted == 0
        assert (populated_target / "data.csv").exists()  # Still there

    def test_excludes_patterns(self, source_dir: Path, target_dir: Path) -> None:
        """Excluded files should not be synced even if present in source."""
        (source_dir / "app.log").write_text("log data")

        engine = SyncEngine(
            source=source_dir, target=target_dir, exclude_patterns=["*.log"]
        )
        result = engine.run()

        assert result.new == 4  # Original 4 only; .log not counted
        assert not (target_dir / "app.log").exists()

    def test_nonexistent_source_returns_error(self, tmp_path: Path) -> None:
        """Should report a clear error when source directory doesn't exist."""
        engine = SyncEngine(
            source=tmp_path / "nonexistent",
            target=tmp_path / "target",
        )
        result = engine.run()

        assert result.has_errors
        assert "does not exist" in result.errors[0]

    def test_creates_target_directory(self, source_dir: Path, tmp_path: Path) -> None:
        """Should auto-create deeply nested target directory structure."""
        target = tmp_path / "new" / "nested" / "target"

        engine = SyncEngine(source=source_dir, target=target)
        result = engine.run()

        assert target.exists()
        assert result.new == 4

    def test_idempotent_sync(self, source_dir: Path, target_dir: Path) -> None:
        """Running sync twice with no changes should be a no-op on second run.

        This verifies that hash comparison correctly identifies "no change"
        after the first sync brings target into parity with source.
        """
        engine = SyncEngine(source=source_dir, target=target_dir)

        result1 = engine.run()
        assert result1.synced == 4

        result2 = engine.run()
        assert result2.synced == 0  # Nothing changed between runs

    def test_md5_algorithm(self, source_dir: Path, target_dir: Path) -> None:
        """Should work correctly with MD5 (alternative algorithm path)."""
        engine = SyncEngine(source=source_dir, target=target_dir, algorithm="md5")
        result = engine.run()

        assert result.new == 4
        assert not result.has_errors

    def test_cleans_empty_parent_directories(
        self, source_dir: Path, populated_target: Path
    ) -> None:
        """Removing all files in a subdir should clean up the empty directory.

        This tests the _cleanup_empty_parents cascading logic — when both
        files in subdir/ are deleted, the empty subdir/ itself should be removed.
        """
        (source_dir / "subdir" / "script.py").unlink()
        (source_dir / "subdir" / "config.json").unlink()
        (source_dir / "subdir").rmdir()

        engine = SyncEngine(source=source_dir, target=populated_target)
        result = engine.run()

        assert result.deleted == 2
        assert not (populated_target / "subdir").exists()


class TestSyncResult:
    """Unit tests for SyncResult dataclass computed properties."""

    def test_total_files(self) -> None:
        """total_files should sum new + modified + deleted."""
        result = SyncResult(new=3, modified=5, deleted=2)
        assert result.total_files == 10

    def test_has_errors_false_by_default(self) -> None:
        """Fresh result with no errors should report has_errors=False."""
        result = SyncResult()
        assert result.has_errors is False

    def test_has_errors_true_with_errors(self) -> None:
        """Result with error messages should report has_errors=True."""
        result = SyncResult(errors=["something failed"])
        assert result.has_errors is True
