from datetime import date, datetime, timezone

from backend.app.reporting.api.v1.reporting import _build_report_job_detail
from backend.app.reporting.schema import SingleCellQcDetail


class DetachedSingleCellJob:
    id = 299
    user_id = 1
    project_type = 'single_cell_qc'
    project_name = 'Single-cell QC project'
    project_id = 'SC2607305636'
    report_date = date(2026, 8, 17)
    client_org = 'Example Hospital'
    client_name = 'Researcher'
    remark = None
    case_name = None
    n_case = None
    control_name = None
    n_control = None
    status = 'running'
    output_dir = '/tmp/reporting/299'
    report_html_path = None
    report_pdf_path = None
    error_message = None
    task_id = 'task-299'
    created_time = datetime(2026, 8, 17, tzinfo=timezone.utc)
    updated_time = None
    completed_at = None

    @property
    def single_cell_qc(self):
        raise AssertionError('detail serialization must not access the ORM relationship')


def test_build_report_job_detail_uses_prepared_single_cell_data() -> None:
    single_cell_detail = SingleCellQcDetail(
        report_no='BZ202608170001',
        report_title='Single-cell QC report',
        main_project_no='SC2607305636',
        species='mouse',
        platform='Illumina',
        stage='fastp',
        current_sample='WT_Sham_pleen',
        completed_samples=0,
        total_samples=2,
        samples=[],
    )

    detail = _build_report_job_detail(DetachedSingleCellJob(), single_cell_detail)

    assert detail.id == 299
    assert detail.single_cell_qc is single_cell_detail
    assert detail.single_cell_qc.current_sample == 'WT_Sham_pleen'
    assert detail.pdf_ready is False
