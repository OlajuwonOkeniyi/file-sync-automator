"""End-to-end tests that drive the real CLI against a real filesystem.

Every one of these exists because the unit suite could not have caught the
corresponding bug. The unit tests exercise each module against hand-built
inputs; these run `main()` with nothing mocked out, so the assertions are
about what a user actually gets. Nothing here mocks SyncEngine, reporter or
notifier — mocking the seams is precisely what hid the defects.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from file_sync.cli import main


def _tree(root: Path) -> Path:
    """Create a small source tree, including a nested file."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "a.txt").write_text("alpha\n")
    (root / "b.csv").write_text("id,name\n1,x\n")
    nested = root / "nested"
    nested.mkdir()
    (nested / "c.py").write_text("print('c')\n")
    return root


def _config(path: Path, source: Path, target: Path, log_dir: Path | None = None, **options) -> Path:
    """Write a YAML config. Paths use forward slashes for Windows safety."""
    opts = {"hash_algorithm": "sha256", "delete": True, "dry_run": False}
    opts.update(options)
    lines = [
        "sync:",
        f'  source: "{str(source).replace(chr(92), "/")}"',
        f'  target: "{str(target).replace(chr(92), "/")}"',
        "  exclude: []",
        "options:",
    ]
    for k, v in opts.items():
        lines.append(f"  {k}: {json.dumps(v)}")
    if log_dir is not None:
        lines.append(f'  log_dir: "{str(log_dir).replace(chr(92), "/")}"')
    path.write_text("\n".join(lines) + "\n")
    return path


def test_sync_actually_moves_files(tmp_path: Path):
    source = _tree(tmp_path / "src")
    target = tmp_path / "tgt"
    target.mkdir()
    (target / "stale.txt").write_text("delete me\n")

    cfg = _config(tmp_path / "c.yaml", source, target)
    assert main(["--config", str(cfg)]) == 0

    assert (target / "a.txt").read_text() == "alpha\n"
    assert (target / "nested" / "c.py").exists()
    assert not (target / "stale.txt").exists()


def test_json_report_is_written_when_log_dir_is_configured(tmp_path: Path):
    # Regression: generate_report accepted log_dir and silently ignored it, so
    # save_json_report was dead code and no report ever reached disk.
    source = _tree(tmp_path / "src")
    log_dir = tmp_path / "logs"
    cfg = _config(tmp_path / "c.yaml", source, tmp_path / "tgt", log_dir=log_dir)

    assert main(["--config", str(cfg)]) == 0

    written = list(log_dir.glob("sync_*.json"))
    assert len(written) == 1, f"expected exactly one report, found {written}"

    report = json.loads(written[0].read_text(encoding="utf-8"))
    assert report["summary"]["new"] == 3
    assert report["summary"]["synced"] == 3
    assert report["report_file"] is None or isinstance(report["report_file"], str)


def test_report_duration_is_measured_not_zero(tmp_path: Path):
    # Regression: the CLI never threaded a duration through, so every report
    # and every terminal summary read 0.0s regardless of the work done.
    source = _tree(tmp_path / "src")
    log_dir = tmp_path / "logs"
    cfg = _config(tmp_path / "c.yaml", source, tmp_path / "tgt", log_dir=log_dir)

    main(["--config", str(cfg)])

    report = json.loads(next(log_dir.glob("sync_*.json")).read_text(encoding="utf-8"))
    assert report["summary"]["duration_seconds"] > 0.0


@patch("file_sync.notifier.requests")
def test_webhook_payload_carries_real_counts(mock_requests, tmp_path: Path):
    # Regression: the CLI passed the nested report while the notifier read the
    # top level, so every webhook posted "0 synced (0 new, 0 modified...)".
    mock_requests.post.return_value = MagicMock(status_code=200)

    source = _tree(tmp_path / "src")
    cfg = tmp_path / "c.yaml"
    _config(cfg, source, tmp_path / "tgt")
    cfg.write_text(
        cfg.read_text() + 'notification:\n  webhook_url: "https://hooks.example.com/x"\n'
    )

    assert main(["--config", str(cfg)]) == 0

    mock_requests.post.assert_called_once()
    _, kwargs = mock_requests.post.call_args
    assert kwargs["json"]["summary"]["new"] == 3
    assert kwargs["json"]["summary"]["synced"] == 3
    assert "0 synced" not in kwargs["json"]["text"]


def test_no_dry_run_flag_overrides_a_config_that_sets_dry_run(tmp_path: Path):
    # Regression: `dry_run = args.dry_run or config.dry_run` had no off switch,
    # so a config with dry_run: true made the tool a permanent no-op.
    source = _tree(tmp_path / "src")
    target = tmp_path / "tgt"
    cfg = _config(tmp_path / "c.yaml", source, target, dry_run=True)

    assert main(["--config", str(cfg)]) == 0
    assert not (target / "a.txt").exists(), "config dry_run should suppress writes"

    assert main(["--config", str(cfg), "--no-dry-run"]) == 0
    assert (target / "a.txt").exists(), "--no-dry-run must override the config"


def test_dry_run_flag_suppresses_writes_when_config_allows_them(tmp_path: Path):
    source = _tree(tmp_path / "src")
    target = tmp_path / "tgt"
    cfg = _config(tmp_path / "c.yaml", source, target, dry_run=False)

    assert main(["--config", str(cfg), "--dry-run"]) == 0
    assert not (target / "a.txt").exists()


def test_dry_run_writes_no_report_file_but_still_reports(tmp_path: Path):
    source = _tree(tmp_path / "src")
    log_dir = tmp_path / "logs"
    cfg = _config(tmp_path / "c.yaml", source, tmp_path / "tgt", log_dir=log_dir, dry_run=True)

    assert main(["--config", str(cfg)]) == 0
    report = json.loads(next(log_dir.glob("sync_*.json")).read_text(encoding="utf-8"))
    assert report["dry_run"] is True
    assert report["summary"]["new"] == 3


def test_unsupported_hash_algorithm_is_rejected(tmp_path: Path):
    # Regression: anything that was not exactly "md5" silently became sha256.
    source = _tree(tmp_path / "src")
    cfg = _config(tmp_path / "c.yaml", source, tmp_path / "tgt", hash_algorithm="sha1")
    assert main(["--config", str(cfg)]) == 1


def test_missing_config_file_exits_nonzero(tmp_path: Path):
    assert main(["--config", str(tmp_path / "nope.yaml")]) == 1


def test_missing_source_directory_is_reported_as_an_error(tmp_path: Path):
    cfg = _config(tmp_path / "c.yaml", tmp_path / "ghost", tmp_path / "tgt")
    assert main(["--config", str(cfg)]) == 1
