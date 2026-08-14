from unittest.mock import MagicMock, patch
from file_sync.notifier import _format_message, send_notification


class TestFormatMessage:
    def test_normal_message(self):
        report = {
            "synced": 5,
            "new": 2,
            "modified": 3,
            "deleted": 1,
            "dry_run": False,
        }
        msg = _format_message(report, 1.5)
        assert "5 synced" in msg
        assert "2 new" in msg
        assert "3 modified" in msg
        assert "1 deleted" in msg

    def test_dry_run_prefix(self):
        report = {
            "synced": 0,
            "new": 2,
            "modified": 0,
            "deleted": 0,
            "dry_run": True,
        }
        msg = _format_message(report)
        assert msg.startswith("[DRY RUN]")


class TestSendNotification:
    @patch("file_sync.notifier.requests")
    def test_successful_notification(self, mock_requests):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_requests.post.return_value = mock_response

        report = {
            "source": "/src",
            "target": "/tgt",
            "synced": 5,
            "new": 2,
            "modified": 3,
            "deleted": 0,
            "errors": [],
            "dry_run": False,
        }
        result = send_notification("https://hooks.example.com/sync", report, 1.2)
        assert result is True
        mock_requests.post.assert_called_once()

    @patch("file_sync.notifier.requests")
    def test_failed_notification_returns_false(self, mock_requests):
        mock_requests.post.side_effect = Exception("Connection refused")

        report = {
            "source": "/src",
            "target": "/tgt",
            "synced": 1,
            "new": 1,
            "modified": 0,
            "deleted": 0,
            "errors": [],
            "dry_run": False,
        }
        result = send_notification("https://hooks.example.com/sync", report)
        assert result is False

    @patch("file_sync.notifier.requests", None)
    def test_missing_requests_library(self):
        report = {
            "source": "/src",
            "target": "/tgt",
            "synced": 1,
            "new": 1,
            "modified": 0,
            "deleted": 0,
            "errors": [],
            "dry_run": False,
        }
        result = send_notification("https://example.com", report)
        assert result is False