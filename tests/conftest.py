"""
Shared fixtures for file sync tests.

These fixtures create temporary directory structures that simulate real-world
sync scenarios. Using pytest's `tmp_path` ensures complete isolation between
tests — each test gets a fresh filesystem sandbox that's automatically cleaned up.

Fixture dependency graph:
    tmp_path (pytest built-in)
    ├── source_dir        → populated source with nested files
    ├── target_dir        → empty target (initial sync scenario)
    ├── populated_target  → target that mirrors source (modification scenario)
    └── config_file       → valid YAML config pointing at source/target
"""

from pathlib import Path

import pytest


@pytest.fixture
def source_dir(tmp_path: Path) -> Path:
    """Create a source directory with a representative file tree.

    Structure:
        source/
        ├── readme.txt
        ├── data.csv
        └── subdir/
            ├── script.py
            └── config.json

    Returns:
        Path to the created source directory.
    """
    src = tmp_path / "source"
    src.mkdir()

    # Top-level files with distinct content (for hash uniqueness)
    (src / "readme.txt").write_text("Hello, world!")
    (src / "data.csv").write_text("id,name\n1,Alice\n2,Bob\n")

    # Nested directory — exercises recursive scanning and path handling
    subdir = src / "subdir"
    subdir.mkdir()
    (subdir / "script.py").write_text("print('hello')\n")
    (subdir / "config.json").write_text('{"key": "value"}')

    return src


@pytest.fixture
def target_dir(tmp_path: Path) -> Path:
    """Create an empty target directory (simulates initial sync).

    Returns:
        Path to the empty target directory.
    """
    tgt = tmp_path / "target"
    tgt.mkdir()
    return tgt


@pytest.fixture
def populated_target(tmp_path: Path, source_dir: Path) -> Path:
    """Create a target directory that mirrors source exactly.

    This simulates the state after a successful initial sync — useful for
    testing modification detection and deletion scenarios.

    Returns:
        Path to the populated target directory.
    """
    import shutil

    # Deliberately NOT tmp_path/"target" — that is target_dir's directory, and
    # a test requesting both fixtures would make copytree fail on an existing
    # path. Distinct names keep the two fixtures independently composable.
    tgt = tmp_path / "target_populated"
    shutil.copytree(source_dir, tgt)
    return tgt


@pytest.fixture
def config_file(tmp_path: Path, source_dir: Path, target_dir: Path) -> Path:
    """Create a temporary YAML config file pointing at test directories.

    Returns:
        Path to the generated config file.
    """
    config_content = f"""sync:
  source: "{source_dir}"
  target: "{target_dir}"
  exclude:
    - "*.log"
    - ".git"
    - "__pycache__"

options:
  hash_algorithm: sha256
  delete: true
  dry_run: false
  verbose: false
  log_dir: "{tmp_path / "logs"}"

notification:
  webhook_url: null
"""
    config_path = tmp_path / "test_config.yaml"
    config_path.write_text(config_content)
    return config_path
