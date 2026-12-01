from pathlib import Path

import pytest

from backend.app.reporting.service.reporting_service import ReportingService


def test_resolve_report_file_rejects_parent_directory(tmp_path: Path) -> None:
    service = ReportingService()
    output_dir = tmp_path / "job"
    output_dir.mkdir()

    with pytest.raises(ValueError, match="Invalid report file path"):
        service.resolve_report_file(output_dir, "../secret.txt")


def test_resolve_report_file_allows_file_inside_output_dir(tmp_path: Path) -> None:
    service = ReportingService()
    output_dir = tmp_path / "job"
    output_dir.mkdir()
    report = output_dir / "report.html"
    report.write_text("<html></html>", encoding="utf-8")

    assert service.resolve_report_file(output_dir, "report.html") == report.resolve()
