from pathlib import Path

from backend.app.task.tasks.reporting import cleanup_report_output_dir


def test_cleanup_report_output_dir_keeps_only_report_html(tmp_path: Path) -> None:
    output_dir = tmp_path / 'job'
    output_dir.mkdir()
    report = output_dir / 'report.html'
    report.write_text('<html></html>', encoding='utf-8')
    (output_dir / 'run.log').write_text('log', encoding='utf-8')
    (output_dir / 'sample.txt').write_text('sample', encoding='utf-8')
    nested = output_dir / 'plots'
    nested.mkdir()
    (nested / 'figure.png').write_bytes(b'png')

    cleanup_report_output_dir(output_dir)

    assert report.exists()
    assert [item.name for item in output_dir.iterdir()] == ['report.html']
