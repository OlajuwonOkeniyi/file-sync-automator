Markdown
# File Sync Automator

I kept losing track of which files I'd updated across my laptop, my cloud server, and my backup drive. After one too many "wait, which version is current?" moments, I wrote this.

It's a hash-based file sync tool that compares directories, figures out what's changed, and mirrors your source to your target. No cloud service dependencies, no daemon running in the background - just a Python script you run when you need it (or stick in a cron job and forget about it).

---

## Features

* **Hash-based change detection** — compares files by content (SHA256 or MD5), not timestamps
* **Dry-run mode** — see exactly what would happen before committing to anything
* **Exclusion patterns** — skip `.git`, `node_modules`, logs, whatever you want
* **JSON + terminal reports** — machine-readable logs and a clean terminal summary
* **Webhook notifications** — optional POST to Slack/Discord/wherever after sync
* **YAML config** — one config file, multiple machines, easy to version control
* **Cron-ready** — includes a bash wrapper script with log rotation

---

## Tech Stack

| Component | Technology |
| :--- | :--- |
| **Language** | Python 3.11+ |
| **Automation** | Bash (cron wrapper) |
| **Config format** | YAML |
| **Hashing** | `hashlib` (SHA256/MD5) |
| **CLI** | `argparse` |
| **Testing** | `pytest` (89%+ coverage) |
| **Linting** | `ruff` |
| **Notifications** | `requests` (optional) |

---

## Quick Start

```bash
# Clone
git clone [https://github.com/yourusername/file-sync-automator.git](https://github.com/yourusername/file-sync-automator.git)
cd file-sync-automator

# Install
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Configure
cp config/sync_config.yaml config/my_config.yaml
# Edit my_config.yaml with your source/target paths

# Run
python -m file_sync --config config/my_config.yaml
Usage Examples
Basic sync
Bash
$ python -m file_sync --config config/sync_config.yaml

📁 Sync Report — 2026-08-15 14:30:22
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Source: ~/projects/
  Target: ~/backup/projects/

  ✅ Synced:      12 files
  ➕ New:          3
  📝 Modified:     7
  🗑️  Removed:     2
  ⚠️  Errors:      0
  ⏱️  Duration:    1.4s

  Report saved: logs/sync_2026-08-15.json
Dry run (preview changes)
Bash
$ python -m file_sync --config config/sync_config.yaml --dry-run

🔍 Dry Run — no changes will be made
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Would sync: 12 files
  Would create: 3 new files
  Would update: 7 modified files
  Would remove: 2 deleted files

  Run without --dry-run to execute.
Verbose mode
Bash
$ python -m file_sync --config config/sync_config.yaml --verbose
Via cron (every 6 hours)
Bash
# Add to crontab
0 */6 * * * /path/to/file-sync-automator/scripts/run_sync.sh
Configuration
The YAML config has three sections:

YAML
sync:
  source: "~/projects/"          # Directory to sync FROM
  target: "~/backup/projects/"   # Directory to sync TO
  exclude:                       # Glob patterns to skip
    - "*.log"
    - ".git"
    - "__pycache__"
    - "node_modules"

options:
  hash_algorithm: sha256   # sha256 (secure) or md5 (faster)
  delete: true             # Remove target files not in source
  dry_run: false           # Default mode
  verbose: false           # Extra logging detail
  log_dir: "~/backup/sync_logs/"

notification:
  webhook_url: null        # Set to a URL to enable notifications
The exclude patterns use glob syntax and match against both full relative paths and individual directory/file names — so .git will skip the .git directory anywhere in the tree.

Testing
Bash
# Run tests
pytest

# With coverage report
pytest --cov=file_sync --cov-report=term-missing

# Lint
ruff check src/ tests/
ruff format --check src/ tests/
Test Status: 46 / 46 passed (100% pass rate)

Total Coverage: 89.17%

Project Structure
Plaintext
file-sync-automator/
├── README.md
├── LICENSE
├── .gitignore
├── pyproject.toml
├── src/
│   └── file_sync/
│       ├── __init__.py
│       ├── __main__.py      # python -m file_sync entry point
│       ├── sync.py          # core sync engine
│       ├── diff.py          # change detection (hash comparison)
│       ├── reporter.py      # generate sync reports (JSON + terminal)
│       ├── notifier.py      # webhook notification
│       ├── config.py        # YAML config loader
│       └── cli.py           # CLI with argparse
├── scripts/
│   └── run_sync.sh          # cron wrapper with logging + log rotation
├── config/
│   └── sync_config.yaml     # example config
├── tests/
│   ├── conftest.py          # shared fixtures (temp directory trees)
│   ├── test_cli.py          # CLI integration and main function tests
│   ├── test_config.py       # YAML configuration unit tests
│   ├── test_diff.py         # hashing & diff detection tests
│   ├── test_sync.py         # sync execution unit tests
│   ├── test_reporter.py     # report formatting tests
│   └── test_notifier.py     # webhook alert tests
├── docs/
│   └── USAGE.md
└── sample_output/
    └── sync_report.json     # example JSON report
Lessons Learned
Hash comparison vs. timestamps: I started with mtime comparison but quickly hit issues - copying files between machines often resets timestamps. Hashing the actual content is slower but eliminates false positives entirely.

Dry-run as a first-class feature: I added --dry-run early and I'm glad I did. It's saved me from accidentally wiping files more than once during development. Now it's the first thing I run after changing my config.

Exclusion patterns matter more than you'd think: The first version synced everything, including .git directories and node_modules. Learned that one the hard way when a 200MB backup took 20 minutes.

Cron + logging: Running things in cron without proper logging is basically asking to debug blind. The bash wrapper captures everything with timestamps so when something goes wrong at 3am, I can actually figure out what happened.

License
MIT — do whatever you want with it.