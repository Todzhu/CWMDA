from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.scPipeline.api.v1 import sc_pipeline as api
from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.io import PipelineIOMixin
from backend.app.scPipeline.service.output_manifest import (
    finalize_output_run,
    output_files,
    prepare_output_run,
    resolve_output_file,
)


def write(root, name, content='original'):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_data_reload_does_not_package_disabled_samples(tmp_path):
    write(tmp_path, '01-CellRanger/A/metrics.csv')
    old_b = write(tmp_path, '01-CellRanger/B/metrics.csv')
    write(tmp_path, '06-Cell_type_annotation/result.h5ad')
    write(tmp_path, 'report.html')
    view = prepare_output_run(tmp_path, 'reload', 'data_load', {})
    write(view, '01-CellRanger/A/metrics.csv', 'new')
    assert output_files(view) == []  # Private attempts are not browsable.
    finalize_output_run(view, 'data_load', {})
    assert [name for _, name in api._collect_download_entries(view)] == ['分析结果/01-CellRanger/A/metrics.csv']
    assert old_b.read_text() == 'original'


def test_reclustering_reads_previous_input_and_replaces_only_new_h5ad(tmp_path):
    write(tmp_path, '03-Cell_filter/filtered.h5ad')
    old = write(tmp_path, '04-Dimension_reduction_cluster/cluster.h5ad')
    write(tmp_path, '04-Dimension_reduction_cluster/cluster_params.json', '{}')
    write(tmp_path, '05-Marker_gene_analysis/old.csv')
    view = prepare_output_run(tmp_path, 'recluster', 'cluster', {})
    assert (view / '03-Cell_filter/filtered.h5ad').read_text() == 'original'
    assert not (view / '05-Marker_gene_analysis').exists()

    class Matrix:
        def write_h5ad(self, path, **_):
            Path(path).write_text('new clustering')

    PipelineIOMixin()._write_h5ad(Matrix(), view / '04-Dimension_reduction_cluster/cluster.h5ad')
    assert old.read_text() == 'original'
    assert (view / '04-Dimension_reduction_cluster/cluster.h5ad').read_text() == 'new clustering'


def test_auxiliary_view_retains_primary_annotation_report_and_logical_file_paths(tmp_path):
    source = prepare_output_run(tmp_path, 'annotation', 'cell_annotation', {})
    write(source, '06-Cell_type_annotation/result.h5ad')
    write(source, '04-Dimension_reduction_cluster/cluster.h5ad')
    write(source, 'parameters.json', '{}')
    write(source, 'report.html')
    finalize_output_run(source, 'cell_annotation', {})
    params = {'annotation_action': 'plot_marker_expression'}
    view = prepare_output_run(tmp_path, 'plot', 'cell_annotation', params, source_version='annotation')
    write(view, '06-Cell_type_annotation/marker_expression_dotplot.png', 'new plot')
    finalize_output_run(view, 'cell_annotation', params)
    assert resolve_output_file(view, '06-Cell_type_annotation/result.h5ad').read_text() == 'original'
    assert resolve_output_file(view, 'report.html').read_text() == 'original'
    names = [item['path'] for item in api._list_pipeline_output_files(view, 1)]
    assert '04-Dimension_reduction_cluster/cluster.h5ad' in names
    assert all('.runs' not in name for name in names)
    assert all('?version=plot' in item['download_url'] for item in api._list_pipeline_output_files(view, 1))


def test_private_runs_and_paths_outside_pipeline_are_not_downloadable(tmp_path):
    view = prepare_output_run(tmp_path, 'private', 'data_load', {})
    write(view, 'partial.csv')
    with pytest.raises(ScPipelineRunnerError, match='尚未发布'):
        resolve_output_file(view, 'partial.csv')
    outside = tmp_path.parent / 'external.txt'
    outside.write_text('secret')
    (view / 'external.txt').symlink_to(outside)
    finalize_output_run(view, 'data_load', {})
    for name in ('external.txt', '../external.txt', '.run_context.json'):
        with pytest.raises(ScPipelineRunnerError):
            resolve_output_file(view, name)


def test_cluster_reference_is_explicit_and_missing_requested_resolution_fails():
    import pandas as pd

    resolver = PipelineIOMixin()
    data = SimpleNamespace(obs=pd.DataFrame({'leiden_0.5': ['0'], 'leiden_1.2': ['1']}),
                           uns={'active_cluster_key': 'leiden_1.2'})
    assert resolver._cluster_key({}, data) == 'leiden_1.2'
    with pytest.raises(ScPipelineRunnerError):
        resolver._cluster_key({'resolution': 9.9}, data)
    data.uns = {}
    with pytest.raises(ScPipelineRunnerError):
        resolver._cluster_key({}, data)


def test_table_missing_numeric_values_are_json_null():
    import json
    import pandas as pd

    data = PipelineIOMixin()._table(pd.DataFrame({'score': [1.0, None], 'candidate': ['T', None]}))
    assert data['data'][1] == {'score': None, 'candidate': None}
    json.dumps(data, allow_nan=False)
