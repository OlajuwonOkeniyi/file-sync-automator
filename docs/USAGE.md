# Usage Guide

## Installation

### From source (recommended for personal use)

```bash
git clone https://github.com/OlajuwonOkeniyi/file-sync-automator.git
cd file-sync-automator

python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

pip install -e ".[dev]"
```

### With notification support

```bash
pip install -e ".[notify]"
```

## CLI Reference

```
usage: file_sync [-h] [--config CONFIG] [--dry-run | --no-dry-run] [--verbose]
                 [--version]

Hash-based file synchronization tool.

options:
  -h, --help            show this help message and exit
  --config, -c CONFIG   Path to YAML config file (default: config/sync_config.yaml)
  --dry-run, -n         Show what would happen without making changes
  --no-dry-run          Force a real run even if the config sets dry_run: true
  --verbose, -v         Enable verbose logging output
  --version             show program's version number and exit
```

## Configuration Reference

### `sync` section

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `source` | string | ✅ | Source directory path (supports `~`) |
| `target` | string | ✅ | Target directory path (supports `~`) |
| `exclude` | list[string] | ❌ | Glob patterns to exclude |

### `options` section

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `hash_algorithm` | string | `sha256` | `sha256` or `md5`. Any other value is rejected at load time rather than silently falling back |
| `delete` | bool | `true` | Remove orphaned files from target |
| `dry_run` | bool | `false` | Don't make changes (preview only). Override per-run with `--dry-run` / `--no-dry-run` |
| `verbose` | bool | `false` | Enable debug-level logging |
| `log_dir` | string | `null` | Directory for JSON report files |

### `notification` section

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `webhook_url` | string | `null` | URL to POST sync summary to |

## Common Patterns

### Backup projects to external drive

```yaml
sync:
  source: "~/code/"
  target: "/mnt/external/code-backup/"
  exclude:
    - ".git"
    - "node_modules"
    - ".venv"
    - "target"  # Rust build output
    - "dist"
```

### Sync config files between machines

```yaml
sync:
  source: "~/.config/"
  target: "~/dotfiles-backup/.config/"
  exclude:
    - "*.sock"
    - "*.pid"
    - "Cache"
    - "CachedData"
```

### Mirror with Slack notification

```yaml
sync:
  source: "~/important-docs/"
  target: "/backup/docs/"

notification:
  webhook_url: "https://hooks.slack.com/services/T.../B.../..."
```

## Cron Setup

The included `scripts/run_sync.sh` handles:
- Virtualenv activation
- Logging with timestamps
- Log rotation (keeps last 30 days)

### Example crontab entries

```bash
# Every 6 hours
0 */6 * * * /home/user/file-sync-automator/scripts/run_sync.sh

# Daily at 2am
0 2 * * * /home/user/file-sync-automator/scripts/run_sync.sh

# Every hour with custom config
0 * * * * /home/user/file-sync-automator/scripts/run_sync.sh /path/to/other_config.yaml
```

## Troubleshooting

### "Source directory does not exist"

The path in your config doesn't resolve to an existing directory. Check:
- Is the path correct? (use `ls` to verify)
- Is `~` expanding properly? (it should - the tool handles this)
- Is the drive/mount available?

### Sync seems slow

- Switch from `sha256` to `md5` for faster hashing (slightly less collision-resistant, fine for personal backups)
- Add more exclusion patterns for large directories you don't need backed up
- Check if you're syncing binary files that change frequently

### Permission errors

The tool logs permission errors but continues syncing other files. Check that your user has read access to source files and write access to the target directory.
