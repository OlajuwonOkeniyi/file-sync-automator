"""Tests for webhook notification.

Every test here builds its report through generate_report rather than by hand.
Hand-built fixtures are what hid the original defect: the notifier was tested
against a flat dict that the CLI never produced, so it passed while every real
webhook reported zeroes.
"""

from unittest.mock import MagicMock, patch

from file_sync.notifier import _format_message, send_notification
from file_sync.reporter import generate_report
from file_sync.sync import SyncResult

WEBHOOK = "https://hooks.example.com/sync"


def _report(**kw):
    defaults = dict(synced=6, new=2, modified=3, deleted=1, duration_seconds=1.5)
    defaults.update(kw)
    return generate_report(SyncResult(**defaults), source="/src", target="/tgt")


class TestFormatMessage:
    def test_message_reports_the_real_counts(self):
        msg = _format_message(_report())
        assert "6 synced" in msg
        assert "2 new" in msg
        assert "3 modified" in msg
        assert "1 deleted" in msg
        assert "1.5s" in msg

    def test_message_never_reports_zero_for_a_non_empty_sync(self):
        # Regression guard: reading counts from the wrong nesting level yields
        # a plausible-looking message that is entirely zeroes.
        assert "0 synced" not in _format_message(_report())

    def test_dry_run_prefix(self):
        msg = _format_message(_report(dry_run=True))
        assert msg.startswith("[DRY RUN]")


class TestSendNotification:
    @patch("file_sync.notifier.requests")
    def test_posts_real_counts_in_the_payload(self, mock_requests):
        mock_requests.post.return_value = MagicMock(status_code=200)

        assert send_notification(WEBHOOK, _report()) is True

        _, kwargs = mock_requests.post.call_args
        summary = kwargs["json"]["summary"]
        assert summary["synced"] == 6
        assert summary["new"] == 2
        assert summary["modified"] == 3
        assert summary["deleted"] == 1
        assert summary["duration_seconds"] == 1.5
        assert kwargs["json"]["source"] == "/src"
        assert kwargs["json"]["target"] == "/tgt"

    @patch("file_sync.notifier.requests")
    def test_error_count_is_forwarded(self, mock_requests):
        mock_requests.post.return_value = MagicMock(status_code=204)
        send_notification(WEBHOOK, _report(errors=["nope"]))
        _, kwargs = mock_requests.post.call_args
        assert kwargs["json"]["summary"]["errors"] == 1

    @patch("file_sync.notifier.requests")
    def test_dry_run_never_notifies(self, mock_requests):
        assert send_notification(WEBHOOK, _report(dry_run=True)) is False
        mock_requests.post.assert_not_called()

    @patch("file_sync.notifier.requests")
    def test_non_success_status_returns_false(self, mock_requests):
        mock_requests.post.return_value = MagicMock(status_code=500)
        assert send_notification(WEBHOOK, _report()) is False

    @patch("file_sync.notifier.requests")
    def test_transport_failure_returns_false(self, mock_requests):
        mock_requests.post.side_effect = Exception("Connection refused")
        assert send_notification(WEBHOOK, _report()) is False

    @patch("file_sync.notifier.requests", None)
    def test_missing_requests_library_degrades_quietly(self):
        assert send_notification(WEBHOOK, _report()) is False

    def test_no_webhook_url_is_a_no_op(self):
        assert send_notification(None, _report()) is False
