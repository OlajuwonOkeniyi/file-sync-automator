from pathlib import Path
from file_sync.reporter import format_terminal_report, generate_report, save_json_report


def test_generates_correct_structure(tmp_path):
    summary = {
        "source": str(Path("/src")),
        "target": str(Path("/tgt")),
        "synced": 5,
        "new": 2,
        "modified": 3,
        "deleted": 1,
        "errors": [],
        "dry_run": False,
    }

    report = generate_report(summary, 1.2)
    assert Path(report["summary"]["source"]) == Path("/src")
    assert Path(report["summary"]["target"]) == Path("/tgt")
    assert report["summary"]["synced"] == 5


def test_format_terminal_report():
    summary = {
        "source": str(Path("/src")),
        "target": str(Path("/tgt")),
        "synced": 5,
        "new": 2,
        "modified": 3,
        "deleted": 1,
        "errors": [],
        "dry_run": False,
    }
    out = format_terminal_report(summary, 1.2)
    assert "Sync Report" in out
    assert "Synced:      5 files" in out


def test_save_json_report(tmp_path):
    summary = {"source": str(Path("/src")), "target": str(Path("/tgt")), "synced": 1}
    path = save_json_report(summary, 0.5, tmp_path)
    assert path is not None
    assert path.exists()