#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# run_sync.sh — Cron-safe wrapper for file-sync-automator
#
# Purpose:
#   Provides a stable entry point for cron/systemd that handles virtualenv
#   activation, logging, and log rotation. This script is the recommended
#   way to run file-sync in production — it captures all output to a
#   timestamped log file while also printing to stdout (useful for
#   debugging cron issues via `cron | mail`).
#
# Usage:
#   ./scripts/run_sync.sh                             # uses default config
#   ./scripts/run_sync.sh /path/to/custom_config.yaml # override config
#
# Crontab example (sync every 6 hours):
#   0 */6 * * * /home/user/file-sync-automator/scripts/run_sync.sh
#
# Exit codes:
#   0 — sync completed successfully (or no changes needed)
#   1 — sync encountered errors (check log file for details)
# ─────────────────────────────────────────────────────────────

# Fail on any error, undefined variable, or pipe failure.
# This ensures we don't silently continue after a broken step.
set -euo pipefail

# ─── Path Resolution ──────────────────────────────────────────
# Resolve paths relative to this script's location so it works
# regardless of the cwd when cron invokes it.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Config: use first argument if provided, otherwise default to project config
CONFIG="${1:-$PROJECT_DIR/config/sync_config.yaml}"

# ─── Logging Setup ────────────────────────────────────────────
# Each run gets its own timestamped log file for audit/debugging.
LOG_DIR="$PROJECT_DIR/logs"
TIMESTAMP=$(date +"%Y-%m-%d_%H%M%S")
LOG_FILE="$LOG_DIR/sync_${TIMESTAMP}.log"

mkdir -p "$LOG_DIR"

# ─── Virtual Environment ──────────────────────────────────────
# Activate project venv if it exists. This is critical for cron,
# which runs with a minimal PATH and won't find the venv's Python.
if [ -f "$PROJECT_DIR/.venv/bin/activate" ]; then
    source "$PROJECT_DIR/.venv/bin/activate"
fi

# ─── Execute Sync ─────────────────────────────────────────────
# `tee` duplicates output to both the log file and stdout.
# PIPESTATUS captures the exit code of the python command (not tee).
echo "[$TIMESTAMP] Starting file sync..." | tee "$LOG_FILE"
echo "Config: $CONFIG" | tee -a "$LOG_FILE"
echo "─────────────────────────────────────" | tee -a "$LOG_FILE"

# `set -e` plus `pipefail` would abort the script the moment this pipeline
# fails — before PIPESTATUS is ever read. That meant a FAILED sync skipped the
# completion log line and the log rotation below, which is precisely the run
# you most need a log for. Disable errexit across the one command whose
# non-zero exit is an expected outcome we handle ourselves.
set +e
python -m file_sync --config "$CONFIG" 2>&1 | tee -a "$LOG_FILE"
EXIT_CODE=${PIPESTATUS[0]}
set -e

echo "─────────────────────────────────────" | tee -a "$LOG_FILE"
echo "[$TIMESTAMP] Sync completed with exit code: $EXIT_CODE" | tee -a "$LOG_FILE"

# ─── Log Rotation ─────────────────────────────────────────────
# Keep 30 days of logs. `|| true` prevents set -e from failing
# if no old logs exist yet.
find "$LOG_DIR" -name "sync_*.log" -mtime +30 -delete 2>/dev/null || true

exit "$EXIT_CODE"
