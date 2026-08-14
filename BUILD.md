# BUILD.md — Setup & Run Guide

Step-by-step instructions to get file-sync-automator running from zero.

---

## Prerequisites

- **Python 3.11+** (uses `X | Y` union syntax and walrus operator)
- **pip** (bundled with Python 3.11+)
- **Git** (for cloning)
- **Linux/macOS** recommended for cron integration (works on Windows but cron steps differ)

Verify your Python version:
```bash
python3 --version  # Should show 3.11.x or higher
```

---

## Step 1: Clone the Repo

```bash
git clone https://github.com/your-org/file-sync-automator.git
cd file-sync-automator
```

---

## Step 2: Create a Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

> **Why a venv?** Keeps dependencies isolated from your system Python. The cron wrapper script (`scripts/run_sync.sh`) automatically activates this venv if it exists at `.venv/`.

---

## Step 3: Install in Development Mode

```bash
pip install -e ".[dev]"
```

This installs:
- The `file_sync` package in editable mode (changes to source are reflected immediately)
- Runtime dependency: `pyyaml`
- Dev dependencies: `pytest`, `pytest-cov`, `ruff`, `requests`

To install without dev tools (production):
```bash
pip install -e .
```

To add webhook notification support only:
```bash
pip install -e ".[notify]"
```

---

## Step 4: Configure `sync_config.yaml`

Copy the sample config and edit it:
```bash
cp config/sync_config.yaml config/my_config.yaml
```

### Config Field Reference

```yaml
sync:
  # Source directory — the "truth". This is your active working directory.
  # The tool will make the target look exactly like this.
  source: "~/projects/"

  # Target directory — the mirror/backup location.
  # Will be created automatically if it doesn't exist.
  target: "~/backup/projects/"

  # Glob patterns to skip. Matched against both filenames and directory names.
  # Common patterns: build artifacts, VCS dirs, editor temp files.
  exclude:
    - "*.log"
    - "*.tmp"
    - ".git"
    - ".DS_Store"
    - "__pycache__"
    - "node_modules"
    - ".venv"
    - "*.pyc"

options:
  # "sha256" — slower but collision-resistant (recommended for important data)
  # "md5" — faster, fine for large media directories where integrity < speed
  hash_algorithm: sha256

  # true = remove files from target that no longer exist in source (true mirror)
  # false = append-only mode; target accumulates files but never loses them
  delete: true

  # If true, the tool reports what it *would* do without touching the filesystem.
  # Useful as a default for monitoring — override with CLI `--dry-run` flag.
  dry_run: false

  # Enable DEBUG-level logging (shows every file scanned/hashed)
  verbose: false

  # Directory to save JSON reports after each run. Set to null to disable.
  # Reports are timestamped: sync_2026-08-13_143000.json
  log_dir: "~/backup/sync_logs/"

notification:
  # Optional webhook URL for post-sync notifications.
  # Compatible with Slack Incoming Webhooks, Discord webhooks, or any
  # endpoint that accepts a JSON POST with a "text" field.
  # Set to null to disable.
  webhook_url: null
  # webhook_url: "https://hooks.slack.com/services/T.../B.../..."
```

---

## Step 5: Run a Dry-Run First

Always preview before syncing:

```bash
python -m file_sync --config config/my_config.yaml --dry-run
```

This shows you exactly what would be copied, updated, or deleted — without touching any files. Review the output before proceeding.

---

## Step 6: Run Actual Sync

```bash
python -m file_sync --config config/my_config.yaml
```

Or use the installed CLI entry point:
```bash
file-sync --config config/my_config.yaml
```

Add `--verbose` for detailed per-file logging:
```bash
python -m file_sync --config config/my_config.yaml --verbose
```

---

## Step 7: Set Up Cron for Automated Runs

The included `scripts/run_sync.sh` handles virtualenv activation, logging, and log rotation.

### Make it executable:
```bash
chmod +x scripts/run_sync.sh
```

### Add to crontab:
```bash
crontab -e
```

Example schedules:
```cron
# Every 6 hours
0 */6 * * * /home/user/file-sync-automator/scripts/run_sync.sh

# Every day at 2 AM
0 2 * * * /home/user/file-sync-automator/scripts/run_sync.sh

# Every 30 minutes (aggressive — for small directories only)
*/30 * * * * /home/user/file-sync-automator/scripts/run_sync.sh

# Custom config
0 */6 * * * /home/user/file-sync-automator/scripts/run_sync.sh /path/to/custom.yaml
```

### Verify cron is working:
```bash
# Check logs directory after the scheduled time
ls -la logs/
cat logs/sync_*.log  # Most recent log
```

---

## Step 8: Run Tests

```bash
# Run full test suite with coverage report
pytest --cov

# Run with verbose output
pytest -v --cov --cov-report=term-missing

# Run a specific test file
pytest tests/test_diff.py -v

# Run a specific test class or method
pytest tests/test_sync.py::TestSyncEngine::test_idempotent_sync -v
```

### Coverage requirement:
The project is configured to fail if coverage drops below **80%** (see `pyproject.toml`).

### Linting:
```bash
ruff check src/ tests/
ruff format --check src/ tests/
```

---

## Step 9: Optional — Configure Webhook Notifications

### Slack
1. Create an [Incoming Webhook](https://api.slack.com/messaging/webhooks) in your Slack workspace
2. Copy the webhook URL
3. Set it in your config:
   ```yaml
   notification:
     webhook_url: "https://hooks.slack.com/services/T.../B.../..."
   ```

### Discord
1. In your channel → Settings → Integrations → Webhooks → New Webhook
2. Copy the webhook URL and append `/slack` for Slack-compatible format:
   ```yaml
   notification:
     webhook_url: "https://discord.com/api/webhooks/.../..../slack"
   ```

### Custom Endpoint
The notifier POSTs a JSON payload with this structure:
```json
{
  "text": "File Sync Complete: 10 synced (3 new, 5 modified, 2 deleted) in 1.5s",
  "timestamp": "2026-08-13T14:30:00.000000",
  "source": "/home/user/projects",
  "target": "/home/user/backup/projects",
  "summary": {
    "synced": 10,
    "new": 3,
    "modified": 5,
    "deleted": 2,
    "errors": 0,
    "duration_seconds": 1.5
  }
}
```

> **Note:** Webhooks only fire on actual runs (not dry-runs). Install the optional dependency: `pip install -e ".[notify]"`

---

## Troubleshooting

### "Config file not found"
```
Error: Config file not found: /absolute/path/to/sync_config.yaml
```
- The `--config` path is resolved relative to your **current working directory**, not the project root
- Use an absolute path or `cd` into the project first
- Verify: `ls -la config/sync_config.yaml`

### "Source directory does not exist"
```
Source directory does not exist: /home/user/projects
```
- Check for typos in `sync.source` in your config
- Tilde (`~`) expansion works — but environment variables (`$HOME`) do not
- Verify the path exists: `ls -la ~/projects/`

### Permission Errors During Sync
```
Failed to copy subdir/file.txt: [Errno 13] Permission denied
```
- The tool continues syncing other files when one fails (doesn't abort)
- Check file permissions on both source and target
- For cron: ensure the cron user has read access to source and write access to target

### Cron Runs but Nothing Happens
1. Check the log file in `logs/` — if it doesn't exist, cron isn't finding the script
2. Use absolute paths in crontab (cron has a minimal `$PATH`)
3. Verify the venv exists at `.venv/` (the script looks for `.venv/bin/activate`)
4. Test manually: `/full/path/to/scripts/run_sync.sh` (not just `./scripts/...`)

### "requests library not installed"
```
requests library not installed — skipping webhook notification
```
- Install with: `pip install requests` (or `pip install -e ".[notify]"`)
- This is intentionally a soft failure — sync still completes, only notification is skipped

### Sync Takes Too Long
- Switch to MD5 in config: `hash_algorithm: md5` (2-3x faster, slightly less secure)
- Add more exclusion patterns (skip `node_modules`, `.git`, build artifacts)
- For 100k+ files, consider running the initial sync with `rsync` and using this tool for ongoing monitoring

### Tests Fail with Import Errors
```
ModuleNotFoundError: No module named 'file_sync'
```
- Make sure you installed in dev mode: `pip install -e ".[dev]"`
- Verify you're in the venv: `which python` should point to `.venv/bin/python`
- The `pyproject.toml` configures `pythonpath = ["src"]` for pytest — this is already handled

---

## Project Structure

```
file-sync-automator/
├── src/file_sync/        # Main package
│   ├── __init__.py       # Package metadata + version
│   ├── __main__.py       # python -m file_sync entry point
│   ├── cli.py            # Argument parsing + pipeline orchestration
│   ├── config.py         # YAML config loading + validation
│   ├── diff.py           # Change detection (hashing + comparison)
│   ├── sync.py           # File copy/update/delete engine
│   ├── reporter.py       # JSON + terminal report generation
│   └── notifier.py       # Optional webhook notifications
├── tests/                # pytest test suite
├── config/               # Sample YAML config
├── scripts/              # Cron wrapper
├── pyproject.toml        # Build config, deps, tool settings
└── BUILD.md              # ← You are here
```
