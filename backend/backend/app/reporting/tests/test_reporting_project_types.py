import pytest
from pydantic import ValidationError

from backend.app.reporting.schema.reporting import ReportJobCreate
from backend.app.task.tasks.reporting import get_report_config


@pytest.mark.parametrize("project_type", ["metabolism", "rnaseq"])
def test_report_job_create_accepts_extended_project_types(project_type: str) -> None:
    payload = {
        "project_type": project_type,
        "project_name": "Mock Report Project",
        "project_id": "REP-MOCK-001",
        "client_org": "Client Org",
        "client_name": "Client User",
        "case_name": "A",
        "n_case": 3,
        "control_name": "B",
        "n_control": 3,
    }

    try:
        job = ReportJobCreate(**payload)
    except ValidationError as exc:  # pragma: no cover - keeps assertion output clear
        raise AssertionError(f"{project_type} should be accepted as a report project type") from exc

    assert job.project_type == project_type


@pytest.mark.parametrize(
    ("project_type", "work_dir_name"),
    [
        ("metabolism", "Metabolism"),
        ("rnaseq", "RNAseq"),
    ],
)
def test_report_task_has_extended_generator_configs(project_type: str, work_dir_name: str) -> None:
    config = get_report_config(project_type)

    assert config is not None
    assert config["script"].name == "mock_report_generator.py"
    assert work_dir_name in str(config["work_dir"])
    assert config["source_report"].name == "report"
