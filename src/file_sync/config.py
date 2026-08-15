"""
YAML configuration loader for sync settings.

Owns the translation from a user-facing YAML file into a validated, typed
SyncConfig dataclass. The YAML schema uses nested sections (sync, options,
notification) for readability, but the dataclass flattens them into a single
object for simpler downstream access.

Why YAML over TOML/JSON:
    - Supports inline comments (users need to document their config)
    - More readable for non-developers who may need to edit paths
    - PyYAML is the only runtime dependency we add beyond stdlib
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Only these two are actually implemented in diff.compute_hash. Anything else
# used to fall through to sha256 silently, so a config asking for "MD5" or
# "sha-256" got a different algorithm than it requested with no warning.
VALID_HASH_ALGORITHMS = ("md5", "sha256")


@dataclass
class SyncConfig:
    """Parsed sync configuration — single source of truth for all settings.

    All path fields are expanded (~ → home dir) during __post_init__ so
    downstream code never has to worry about tilde expansion.
    """

    source: Path
    target: Path
    exclude_patterns: list[str] = field(default_factory=list)
    hash_algorithm: str = "sha256"
    delete: bool = True
    dry_run: bool = False
    verbose: bool = False
    webhook_url: str | None = None
    log_dir: Path | None = None

    def __post_init__(self) -> None:
        # Eagerly resolve paths so consumers don't need to handle ~ or relative paths
        self.source = Path(self.source).expanduser()
        self.target = Path(self.target).expanduser()
        if self.log_dir:
            self.log_dir = Path(self.log_dir).expanduser()


def load_config(config_path: Path) -> SyncConfig:
    """Load and validate a YAML config file into a SyncConfig.

    Args:
        config_path: Path to the YAML configuration file.

    Returns:
        Parsed SyncConfig object with all fields populated and paths expanded.

    Raises:
        FileNotFoundError: If config file doesn't exist at the given path.
        ValueError: If required fields (sync.source, sync.target) are missing
                    or the file is empty.
    """
    config_path = Path(config_path).expanduser().resolve()

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path) as f:
        raw: dict[str, Any] = yaml.safe_load(f)

    if not raw:
        raise ValueError("Config file is empty")
    if not isinstance(raw, dict):
        raise ValueError("Config root must be a mapping, got " + type(raw).__name__)

    # Validate required fields — fail loudly so users don't get silent no-ops.
    # `raw.get("sync", {})` returns None when the key is present but empty
    # (`sync:` with nothing under it), which raised AttributeError instead of
    # the intended ValueError. `or {}` covers both missing and empty.
    sync_section = raw.get("sync") or {}
    if not isinstance(sync_section, dict):
        raise ValueError("Config section 'sync' must be a mapping")
    if not sync_section.get("source"):
        raise ValueError("Config missing required field: sync.source")
    if not sync_section.get("target"):
        raise ValueError("Config missing required field: sync.target")

    # Map the nested YAML structure into a flat dataclass.
    # Defaults here mirror the dataclass defaults — we're explicit about it
    # so that removing a field from YAML doesn't silently change behavior.
    options = raw.get("options") or {}
    notification = raw.get("notification") or {}

    # Normalise case for convenience, but reject anything unimplemented rather
    # than quietly substituting sha256.
    algorithm = str(options.get("hash_algorithm", "sha256")).strip().lower()
    if algorithm not in VALID_HASH_ALGORITHMS:
        raise ValueError(
            f"Unsupported hash_algorithm: {options.get('hash_algorithm')!r}. "
            f"Valid options are: {', '.join(VALID_HASH_ALGORITHMS)}"
        )

    return SyncConfig(
        source=sync_section["source"],
        target=sync_section["target"],
        exclude_patterns=sync_section.get("exclude", []),
        hash_algorithm=algorithm,
        delete=options.get("delete", True),
        dry_run=options.get("dry_run", False),
        verbose=options.get("verbose", False),
        webhook_url=notification.get("webhook_url"),
        log_dir=options.get("log_dir"),
    )
