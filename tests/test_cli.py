from pathlib import Path
from unittest.mock import MagicMock, patch
from file_sync.cli import main


def test_main_missing_config():
    # Calling main with no arguments should fail cleanly (missing --config)
    exit_code = main([])
    assert exit_code != 0


@patch("file_sync.cli.SyncEngine")
def test_main_cli_execution_with_config(mock_engine_cls, tmp_path: Path):
    config_file = tmp_path / "sync_config.yaml"
    source = tmp_path / "src"
    target = tmp_path / "dst"
    source.mkdir()
    target.mkdir()

    # Use forward slashes to avoid Windows backslash YAML escape errors
    source_str = str(source).replace("\\", "/")
    target_str = str(target).replace("\\", "/")

    config_file.write_text(
        f"""
sync:
  source: "{source_str}"
  target: "{target_str}"
"""
    )

    # Set up proper integer list return values on the mock SyncResult
    mock_result = MagicMock()
    mock_result.new = []
    mock_result.modified = []
    mock_result.deleted = []
    mock_result.errors = []
    mock_result.has_errors = False

    # Attach mock_result to SyncEngine.run() (or sync() depending on your class method name)
    mock_engine_instance = mock_engine_cls.return_value
    mock_engine_instance.run.return_value = mock_result
    mock_engine_instance.sync.return_value = mock_result

    exit_code = main(["--config", str(config_file), "--dry-run"])
    assert exit_code == 0
    assert mock_engine_cls.called