import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from backend.app.scPipeline.service.common import ScPipelineRunnerError
from backend.app.scPipeline.service.report import RDS_EXPORT_CONTRACT, ReportMixin, _resource_root


class ReportRunner(ReportMixin):
    def __init__(self, output_root):
        self.output_root = output_root
        self.pipeline = SimpleNamespace(species='human', metadata_json={'tissue': '10x'})
        self._log = Mock()
        self._saved_cluster_params = lambda _: {'compute_tsne': False}
        self._sample_col = lambda _: 'Sample'
        self._r_render_env = lambda: os.environ.copy()


def test_report_uses_selected_cluster_and_rejects_missing_cluster(tmp_path):
    runner = ReportRunner(tmp_path)
    adata = SimpleNamespace(n_obs=4, n_vars=20, obs=pd.DataFrame({
        'Sample': ['S1'] * 4,
        'leiden_0.5': ['0', '0', '1', '1'],
        'leiden_1.2': ['0', '1', '2', '3'],
    }))
    runner._cluster_key = Mock(return_value='leiden_1.2')
    context = runner._report_context(adata, 'P1', 'title', 'unit', 'name', '')
    assert context['cluster_num'] == '4'
    assert context['cluster_method'] == 'leiden_1.2'
    runner._cluster_key.assert_called_once_with({}, adata)

    runner._cluster_key = Mock(side_effect=ScPipelineRunnerError('当前聚类不存在'))
    with pytest.raises(ScPipelineRunnerError, match='当前聚类不存在'):
        runner._report_context(adata, 'P1', 'title', 'unit', 'name', '')


def test_report_values_are_data_and_template_is_unchanged(tmp_path):
    runner = ReportRunner(tmp_path)
    title = '项目 "A"\n`r stop("must not execute")` <script>alert(1)</script>'
    runner._write_report_rmd({'report_title': title, 'ptitle': title})
    context = json.loads((tmp_path / 'report_context.json').read_text())
    assert context['report_title'] == title
    assert context['ptitle'] == title
    assert (tmp_path / 'report.rmd').read_bytes() == (_resource_root() / 'template/report.rmd').read_bytes()
    assert title not in (tmp_path / 'report.rmd').read_text()


def test_old_rds_stamp_requires_conversion_and_current_stamp_reuses_result(tmp_path, monkeypatch):
    runner = ReportRunner(tmp_path)
    h5ad_path = tmp_path / '06-Cell_type_annotation/result.h5ad'
    h5ad_path.parent.mkdir()
    h5ad_path.write_bytes(b'h5ad')
    rds_path = tmp_path / 'result.rds'
    rds_path.write_bytes(b'old-rds')
    stamp_path = runner._rds_stamp_path(rds_path)
    stamp_path.parent.mkdir()
    legacy_payload = runner._rds_stamp_payload(h5ad_path, rds_path)
    legacy_payload.pop('conversion_contract')
    stamp_path.write_text(json.dumps(legacy_payload))
    runner._seurat_rds_rscript_executable = lambda: '/test/Rscript'

    def convert(command, **kwargs):
        Path(command[3]).write_bytes(b'new-rds-with-counts')
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    converter = Mock(side_effect=convert)
    monkeypatch.setattr('backend.app.scPipeline.service.report.subprocess.run', converter)
    runner._convert_result_h5ad_to_seurat_rds(rds_path)
    assert converter.call_count == 1
    assert json.loads(stamp_path.read_text())['conversion_contract'] == RDS_EXPORT_CONTRACT
    runner._convert_result_h5ad_to_seurat_rds(rds_path)
    assert converter.call_count == 1


SCIENTIFIC_PYTHON = Path(os.environ.get('SCPIPELINE_PYTHON_EXE', str(Path.home() / 'mambaforge/envs/spRNA/bin/python')))
RDS_RSCRIPT = Path(os.environ.get('SCPIPELINE_RDS_RSCRIPT_EXE', str(Path.home() / 'mambaforge/envs/rpy/bin/Rscript')))
REPORT_RSCRIPT = Path(os.environ.get('SCPIPELINE_RSCRIPT_EXE', str(Path.home() / 'mambaforge/envs/spRNA/bin/Rscript')))


@pytest.fixture(scope='module')
def expression_fixtures(tmp_path_factory):
    if not SCIENTIFIC_PYTHON.exists() or not RDS_RSCRIPT.exists():
        pytest.skip('Requires configured single-cell Python and Seurat R environments')
    directory = tmp_path_factory.mktemp('seurat-roundtrip')
    code = '''
import sys
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse

directory = Path(sys.argv[1])
counts = np.array([[3, 0, 5, 1], [0, 7, 2, 0], [9, 1, 0, 4]], dtype=float)
normalized = np.log1p(counts / counts.sum(axis=1, keepdims=True) * 10000)
for encoding in ('csr', 'csc', 'dense', 'missing', 'fractional'):
    matrix = lambda values: values if encoding == 'dense' else getattr(sparse, encoding + '_matrix', sparse.csr_matrix)(values)
    adata = ad.AnnData(X=matrix(normalized), obs=pd.DataFrame({
        'Sample': ['S1', 'S1', 'S2'], 'cell_type': ['T', 'B', 'T'],
        'resolution.1': ['10', '2', '0'],
    }, index=['cell3', 'cell1', 'cell2']), var=pd.DataFrame(index=['GENE_A', 'GENE-A', 'GENE_B', 'GENE_C']))
    if encoding != 'missing':
        adata.layers['counts'] = matrix(counts + 0.5 if encoding == 'fractional' else counts)
    adata.obsm['X_pca'] = np.array([[1., 2.], [3., 4.], [5., 6.]])
    adata.obsm['X_umap'] = np.array([[7., 8.], [9., 10.], [11., 12.]])
    adata.write_h5ad(directory / (encoding + '.h5ad'))
'''
    completed = subprocess.run([str(SCIENTIFIC_PYTHON), '-c', code, str(directory)], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    return directory


@pytest.mark.parametrize('encoding,script_name', [
    ('csr', 'convert_h5ad_to_seurat.R'),
    ('csc', 'convert_h5ad_to_seurat.R'),
    ('dense', 'convert_h5ad_to_seurat.R'),
    ('csr', 'convert_annotated_h5ad_to_seurat.R'),
])
def test_real_seurat_export_preserves_counts_data_and_axes(expression_fixtures, tmp_path, encoding, script_name):
    import numpy as np

    output = tmp_path / 'result.rds'
    previous_output = tmp_path / 'previous-result.rds'
    previous_output.write_bytes(b'previous-result-must-remain-unchanged')
    output.hardlink_to(previous_output)
    completed = subprocess.run([
        str(RDS_RSCRIPT), str(_resource_root() / 'scripts' / script_name),
        str(expression_fixtures / f'{encoding}.h5ad'), str(output),
    ], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    assert previous_output.read_bytes() == b'previous-result-must-remain-unchanged'

    inspect = '''
obj <- readRDS(commandArgs(trailingOnly=TRUE)[[1]])
cat(jsonlite::toJSON(list(
  counts=as.matrix(SeuratObject::GetAssayData(obj, layer="counts")),
  data=as.matrix(SeuratObject::GetAssayData(obj, layer="data")),
  cells=colnames(obj), features=rownames(obj),
  original_features=obj[["RNA"]][[]]$original_feature,
  metadata=names(obj@meta.data), resolution_levels=levels(obj$resolution.1.0),
  reductions=names(obj@reductions), umap=obj[["umap"]]@cell.embeddings,
  contract=obj@misc$scpipeline_export$contract
), auto_unbox=TRUE, digits=16))
'''
    inspected = subprocess.run([str(RDS_RSCRIPT), '-e', inspect, str(output)], capture_output=True, text=True)
    assert inspected.returncode == 0, inspected.stderr
    actual = json.loads(inspected.stdout)
    counts = np.array([[3, 0, 5, 1], [0, 7, 2, 0], [9, 1, 0, 4]], dtype=float)
    normalized = np.log1p(counts / counts.sum(axis=1, keepdims=True) * 10000)
    np.testing.assert_array_equal(actual['counts'], counts.T)
    np.testing.assert_allclose(actual['data'], normalized.T, rtol=1e-12)
    assert actual['cells'] == ['cell3', 'cell1', 'cell2']
    assert actual['features'] == ['GENE-A', 'GENE-A.1', 'GENE-B', 'GENE-C']
    assert actual['original_features'] == ['GENE_A', 'GENE-A', 'GENE_B', 'GENE_C']
    assert 'Celltype' in actual['metadata'] and 'cell_type' not in actual['metadata']
    assert actual['resolution_levels'] == ['0', '2', '10']
    assert actual['reductions'] == ['pca', 'umap']
    np.testing.assert_array_equal(actual['umap'], [[7, 8], [9, 10], [11, 12]])
    assert actual['contract'] == RDS_EXPORT_CONTRACT


@pytest.mark.parametrize('encoding,message', [
    ('missing', 'Missing layers/counts'),
    ('fractional', 'non-negative integer counts'),
])
def test_real_seurat_export_rejects_missing_or_non_count_layer(expression_fixtures, tmp_path, encoding, message):
    output = tmp_path / 'result.rds'
    completed = subprocess.run([
        str(RDS_RSCRIPT), str(_resource_root() / 'scripts/convert_h5ad_to_seurat.R'),
        str(expression_fixtures / f'{encoding}.h5ad'), str(output),
    ], capture_output=True, text=True)
    assert completed.returncode != 0
    assert message in completed.stderr
    assert not output.exists()


def test_real_report_renders_user_text_without_evaluating_it(tmp_path):
    if not REPORT_RSCRIPT.exists():
        pytest.skip('Requires configured R Markdown environment')
    runner = ReportRunner(tmp_path)
    runner._rscript_executable = lambda: str(REPORT_RSCRIPT)
    runner._cluster_key = lambda *_: 'leiden_1.2'
    title = '项目 "A" `r file.create("executed")` <script>alert("x")</script>\n第二行'
    adata = SimpleNamespace(n_obs=1, n_vars=2, obs=pd.DataFrame({
        'Sample': ['S1'], 'cell_type': ['Unknown'], 'leiden_1.2': ['0'],
    }))
    context = runner._report_context(adata, 'P1', title, '客户 "单位"', "O'Reilly", 'Unknown')
    runner._write_report_rmd(context)
    previous_html = tmp_path / 'previous.html'
    previous_html.write_bytes(b'old-report')
    report_path = tmp_path / 'report.html'
    report_path.hardlink_to(previous_html)
    runner._render_report_html(report_path)
    html = report_path.read_text()
    assert '第二行' in html and 'Reilly' in html
    assert '<script>alert("x")</script>' not in html
    assert not (tmp_path / 'executed').exists()
    assert previous_html.read_bytes() == b'old-report'
