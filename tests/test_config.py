from pathlib import Path

import pytest
import yaml

from file_sync.config import load_config


def test_load_config_valid_yaml(tmp_path: Path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        """
sync:
  source: "./src"
  target: "./dst"
  algorithm: "md5"
  exclude:
    - "*.tmp"
  delete: false
logging:
  dir: "./logs"
"""
    )

    config = load_config(config_file)
    assert config is not None


def test_load_config_nonexistent_file():
    with pytest.raises(FileNotFoundError):
        load_config("nonexistent_file.yaml")


def test_load_config_invalid_yaml(tmp_path: Path):
    config_file = tmp_path / "invalid.yaml"
    config_file.write_text("sync: [unclosed list")

    with pytest.raises((yaml.parser.ParserError, yaml.scanner.ScannerError, ValueError)):
        load_config(config_file)


def test_load_config_missing_required_fields(tmp_path: Path):
    config_file = tmp_path / "missing.yaml"
    config_file.write_text(
        """
sync:
  algorithm: "sha256"
"""
    )

    with pytest.raises(ValueError, match="Config missing required field: sync.source"):
        load_config(config_file)


def test_load_config_default_values(tmp_path: Path):
    config_file = tmp_path / "minimal.yaml"
    config_file.write_text(
        """
sync:
  source: "./src"
  target: "./dst"
"""
    )

    config = load_config(config_file)
    assert config is not None
