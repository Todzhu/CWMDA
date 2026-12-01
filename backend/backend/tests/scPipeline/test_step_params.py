import pytest
from pydantic import ValidationError

from backend.app.scPipeline.schema.step_params import validate_step_params


@pytest.mark.parametrize('step,params,expected', [
    ('cluster', {'n_top_genes': 1000, 'remove_batch': 'Harmony'}, {'n_hvg': 1000, 'batch_effect': 'harmony'}),
    ('cell_filter', {'upper_lim': 8000, 'max_counts': 40000}, {'max_genes': 8000, 'total_counts': 40000}),
    ('marker_gene', {'rank_genes_groups_fc': 0, 'fdr': 0.01}, {'logfc': 0.0, 'fdr': 0.01}),
    ('cell_annotation', {}, {}),
])
def test_submitted_fields_are_canonical_without_injecting_defaults(step, params, expected):
    assert validate_step_params(step, params) == expected


@pytest.mark.parametrize('step,params', [
    ('cluster', {'compute_tsne': 'false'}),
    ('cluster', {'resolution': float('nan')}),
    ('cluster', {'n_neighbors': 1}),
    ('cluster', {'unrecognized_setting': True}),
    ('cell_filter', {'min_genes': 500, 'max_genes': 200}),
    ('cell_filter', {'doublet_rate': 0}),
    ('cell_filter', {'doublet_rate': 100}),
    ('marker_gene', {'fdr': 1.1}),
    ('marker_gene', {'logfc': True}),
    ('cell_annotation', {'celltypist_model': '/tmp/user.pkl'}),
    ('cell_annotation', {'celltypist_model': '../Immune_All_High.pkl'}),
    ('cell_annotation', {'celltypist_model': 'Immune_All_High.pkl', 'organism': 'mouse'}),
    ('cell_annotation', {'annotation_action': 'manual_revision'}),
    ('report', {'project_title': '  ', 'customer_unit': 'unit', 'customer_name': 'name'}),
])
def test_invalid_parameters_fail_at_submission(step, params):
    with pytest.raises(ValidationError):
        validate_step_params(step, params)


def test_report_aliases_preserve_quoted_text():
    assert validate_step_params('report', {
        'project_name': ' 项目 "A" ', 'paddress': '单位', 'pcustmor': '姓名',
    }) == {'project_title': '项目 "A"', 'customer_unit': '单位', 'customer_name': '姓名'}


def test_sample_editor_and_custom_qc_payload_remain_supported():
    rows = [{'folderName': 'S1', 'sampleName': '病例 1', 'group': '病例', 'enabled': True}]
    result = validate_step_params('data_load', {
        'samples': rows, 'sample_groups': rows,
        'qc_gene_sets': [{'name': 'Stress', 'genes': 'FOS,JUN,fos'}],
    })
    assert result['samples'] == rows
    assert result['qc_gene_sets'] == [{'key': 'custom_1', 'name': 'Stress', 'genes': ['FOS', 'JUN']}]


def test_invalid_custom_qc_fails_before_analysis():
    with pytest.raises(ValidationError, match='至少需要一个基因'):
        validate_step_params('data_load', {'qc_gene_sets': [{'name': 'Empty', 'genes': []}]})
