"""
Tests for the webhook notifier module.

Tests cover three scenarios:
    1. Successful POST → returns True
    2. Network/HTTP failure → returns False (graceful degradation)
    3. Missing `requests` library → returns False with warning

We mock the `requests` library throughout since these are unit tests —
we don't want real HTTP calls. The notifier is intentionally best-effort,
so all failure modes should return False without raising.
"""

from unittest.mock import MagicMock, patch

from file_sync.notifier import _format_message, send_notification


class TestFormatMessage:
    """Verify the one-line summary text used in webhook payloads."""

    def test_normal_message(self) -> None:
        """Should produce a readable one-liner with all sync counts."""
        report = {
            "dry_run": False,
            "summary": {
                "synced": 10,
                "new": 3,
                "modified": 5,
                "deleted": 2,
                "duration_seconds": 1.5,
            },
        }
        msg = _format_message(report)

        assert "File Sync Complete" in msg
        assert "10 synced" in msg
        assert "3 new" in msg
        assert "5 modified" in msg
        assert "2 deleted" in msg
        assert "1.5s" in msg

    def test_dry_run_prefix(self) -> None:
        """Dry run messages should be visually tagged with [DRY RUN] prefix."""
        report = {
            "dry_run": True,
            "summary": {"synced": 5, "new": 5, "modified": 0, "deleted": 0, "duration_seconds": 0.3},
        }
        msg = _format_message(report)
        assert msg.startswith("[DRY RUN]")


class TestSendNotification:
    """Verify webhook POST behavior under success and failure conditions."""

    @patch("file_sync.notifier.requests")
    def test_successful_notification(self, mock_requests: MagicMock) -> None:
        """Should POST to webhook URL and return True on HTTP 2xx."""
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_requests.post.return_value = mock_response

        report = {
            "timestamp": "2026-08-15T14:30:00",
            "source": "/src",
            "target": "/tgt",
            "dry_run": False,
            "summary": {"synced": 5, "new": 5, "modified": 0, "deleted": 0, "duration_seconds": 1.0},
        }

        result = send_notification("https://hooks.example.com/sync", report)

        assert result is True
        mock_requests.post.assert_called_once()
        call_kwargs = mock_requests.post.call_args
        assert call_kwargs[0][0] == "https://hooks.example.com/sync"

    @patch("file_sync.notifier.requests")
    def test_failed_notification_returns_false(self, mock_requests: MagicMock) -> None:
        """Should return False (not raise) on network/HTTP failure."""
        import requests as real_requests

        # Wire up the exception class so the except clause works with mock
        mock_requests.RequestException = real_requests.RequestException
        mock_requests.post.side_effect = real_requests.RequestException("timeout")

        report = {"summary": {}, "dry_run": False}
        result = send_notification("https://hooks.example.com/sync", report)

        assert result is False

    def test_missing_requests_library(self) -> None:
        """Should handle missing requests library gracefully (optional dep)."""
        import sys

        # Simulate ImportError by patching the import mechanism.
        # The notifier does `import requests` inside the function body,
        # so we intercept that specific import.
        with patch("builtins.__import__", side_effect=ImportError("no requests")):
            report = {"summary": {}, "dry_run": False}
            result = send_notification("https://example.com", report)
            assert result is False
