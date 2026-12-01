import gzip
from types import SimpleNamespace

from backend.app.scPipeline.service.io import PipelineIOMixin
from backend.app.scPipeline.service.steps.data_load import ScanpyDataLoadStepMixin


class SampleResolver(PipelineIOMixin):
    def __init__(self) -> None:
        self.pipeline = SimpleNamespace(
            metadata_json={
                'samples': [
                    {'sample': 'LXB966496', 'path': '/data/LXB966496'},
                    {'sample': 'LXJ', 'path': '/data/LXJ'},
                ]
            }
        )


class FakeObs(dict):
    def __setitem__(self, key, value) -> None:
        super().__setitem__(key, FakeSeries(value))


class FakeSeries:
    def __init__(self, value) -> None:
        self.value = value

    def nunique(self) -> int:
        return 1

    def __eq__(self, other) -> bool:
        return self.value == other


class FakeAnnData:
    def __init__(self) -> None:
        self.obs = FakeObs()
        self.uns = {}
        self.n_obs = 2
        self.n_vars = 3

    def var_names_make_unique(self) -> None:
        pass

    def obs_names_make_unique(self) -> None:
        pass


class FakeDataFrame:
    def __init__(self, rows) -> None:
        self.rows = rows

    def to_csv(self, path, **_kwargs) -> None:
        path.write_text('sample groups', encoding='utf-8')


class FakePandas:
    DataFrame = FakeDataFrame

    @staticmethod
    def read_csv(_path):
        raise AssertionError('metrics_summary.csv should not exist in this test')


class DataLoadRunner(SampleResolver, ScanpyDataLoadStepMixin):
    sample_obs_col = 'Sample'
    group_obs_col = 'Group'

    def __init__(self, tmp_path) -> None:
        super().__init__()
        self.output_root = tmp_path
        for sample in self.pipeline.metadata_json['samples']:
            sample_path = tmp_path / sample['sample']
            sample_path.mkdir()
            sample['path'] = str(sample_path)
            sample['matrix_path'] = str(sample_path)
        self.loaded_paths = []
        self.written = None

    def _scanpy(self):
        return SimpleNamespace()

    def _pandas(self):
        return FakePandas

    def _step_dir(self, _step_type):
        out = self.output_root / '01-CellRanger'
        out.mkdir()
        return out

    def _pipeline_platform(self):
        return '10x'

    def _read_sample_matrix(self, _sc, _pd, matrix_path, _platform):
        self.loaded_paths.append(matrix_path.name)
        return FakeAnnData()

    def _write_h5ad(self, adata, path):
        self.written = adata
        path.touch()

    def _collect_cellranger_metadata(self, _samples, _out_dir, _sample_names=None):
        pass

    def _run_data_qc_analysis(self, adata, _params):
        self.written = adata
        return SimpleNamespace(
            result_path=str(self.output_root / '02-Data_QC' / 'qc.h5ad'),
            result_data={
                'stats': {'median_genes': 1, 'median_counts': 1, 'median_mt_pct': 0},
                'files': [],
                'images': {},
            },
        )

    def _file_item(self, *args, **_kwargs):
        return {'path': args[0]}

    def _logs(self, _step_type):
        return []

    def _log(self, _message):
        pass


def test_renamed_samples_are_selected_by_source_folder_and_labelled_by_display_name() -> None:
    resolver = SampleResolver()
    params = {
        'samples': [
            {'folderName': 'LXB966496', 'sampleName': 'A1', 'group': 'A', 'enabled': True},
            {'folderName': 'LXJ', 'sampleName': 'A2', 'group': 'A', 'enabled': True},
        ]
    }

    assert [item['sample'] for item in resolver._selected_samples(params)] == ['LXB966496', 'LXJ']
    assert resolver._sample_names(params) == {'LXB966496': 'A1', 'LXJ': 'A2'}
    assert resolver._sample_groups(params) == {'LXB966496': 'A', 'LXJ': 'A'}


def test_disabled_renamed_sample_is_not_selected() -> None:
    resolver = SampleResolver()
    params = {
        'samples': [
            {'folderName': 'LXB966496', 'sampleName': 'A1', 'group': 'A', 'enabled': False},
            {'folderName': 'LXJ', 'sampleName': 'A2', 'group': 'A', 'enabled': True},
        ]
    }

    assert [item['sample'] for item in resolver._selected_samples(params)] == ['LXJ']


def test_legacy_sample_parameter_remains_supported() -> None:
    resolver = SampleResolver()
    params = {'sample_groups': [{'sample': 'LXJ', 'group': 'case'}]}

    assert [item['sample'] for item in resolver._selected_samples(params)] == ['LXJ']
    assert resolver._sample_names(params) == {'LXJ': 'LXJ'}
    assert resolver._sample_groups(params) == {'LXJ': 'case'}


def test_data_load_reads_source_folder_but_writes_renamed_sample_to_obs(tmp_path) -> None:
    runner = DataLoadRunner(tmp_path)
    params = {
        'samples': [
            {'folderName': 'LXB966496', 'sampleName': 'A1', 'group': 'A', 'enabled': True},
        ]
    }

    runner.run_data_load(params)

    assert runner.loaded_paths == ['LXB966496']
    assert runner.written.obs['Sample'] == 'A1'
    assert runner.written.obs['Group'] == 'A'


class TwoColumnAnnData:
    def __init__(self) -> None:
        self.n_obs = 3
        self.n_vars = 2
        self.obs_names = []
        self.var_names = []
        self.var = {}
        self.made_var_names_unique = False

    def var_names_make_unique(self) -> None:
        self.made_var_names_unique = True


class TwoColumnScanpy:
    def __init__(self, adata: TwoColumnAnnData) -> None:
        self.adata = adata
        self.read_mtx_path = None

    def read_mtx(self, path):
        self.read_mtx_path = path
        return SimpleNamespace(T=self.adata)

    @staticmethod
    def read_10x_mtx(*_args, **_kwargs):
        raise AssertionError('two-column features must use the compatibility reader')


class MatrixReader(ScanpyDataLoadStepMixin):
    def __init__(self) -> None:
        self.logs = []

    def _log(self, message) -> None:
        self.logs.append(message)


def _write_gzip_text(path, content: str) -> None:
    with gzip.open(path, 'wt', encoding='utf-8') as handle:
        handle.write(content)


def test_read_sample_matrix_supports_two_column_10x_features(tmp_path) -> None:
    matrix_dir = tmp_path / 'filtered_feature_bc_matrix'
    matrix_dir.mkdir()
    (matrix_dir / 'matrix.mtx.gz').touch()
    _write_gzip_text(
        matrix_dir / 'features.tsv.gz',
        'ENSG000001\tGENE1\nENSG000002\tGENE2\n',
    )
    _write_gzip_text(
        matrix_dir / 'barcodes.tsv.gz',
        'CELL1-1\nCELL2-1\nCELL3-1\n',
    )
    adata = TwoColumnAnnData()
    scanpy = TwoColumnScanpy(adata)
    runner = MatrixReader()

    result = runner._read_sample_matrix(scanpy, None, matrix_dir, '10x')

    assert result is adata
    assert scanpy.read_mtx_path == str(matrix_dir / 'matrix.mtx.gz')
    assert adata.obs_names == ['CELL1-1', 'CELL2-1', 'CELL3-1']
    assert adata.var_names == ['GENE1', 'GENE2']
    assert adata.var == {
        'gene_ids': ['ENSG000001', 'ENSG000002'],
        'gene_symbols': ['GENE1', 'GENE2'],
        'feature_types': ['Gene Expression', 'Gene Expression'],
    }
    assert adata.made_var_names_unique is True
    assert runner.logs == [
        f'检测到两列 10x 特征文件，按纯 Gene Expression 矩阵兼容读取: {matrix_dir / "features.tsv.gz"}'
    ]


def test_read_sample_matrix_keeps_scanpy_reader_for_three_column_features(tmp_path) -> None:
    matrix_dir = tmp_path / 'filtered_feature_bc_matrix'
    matrix_dir.mkdir()
    _write_gzip_text(
        matrix_dir / 'features.tsv.gz',
        'ENSG000001\tGENE1\tGene Expression\n',
    )
    _write_gzip_text(matrix_dir / 'matrix.mtx.gz', '%%MatrixMarket matrix coordinate integer general\n1 1 1\n1 1 3\n')
    _write_gzip_text(matrix_dir / 'barcodes.tsv.gz', 'cell1\n')
    expected = object()
    calls = []

    class StandardScanpy:
        @staticmethod
        def read_10x_mtx(path, **kwargs):
            calls.append((path, kwargs))
            return expected

    result = MatrixReader()._read_sample_matrix(StandardScanpy(), None, matrix_dir, '10x')

    assert result is expected
    assert calls == [(str(matrix_dir), {'var_names': 'gene_symbols', 'cache': False})]


def test_copy_sample_matrix_result_reuses_up_to_date_destination(tmp_path) -> None:
    source_dir = tmp_path / 'src' / 'filtered_feature_bc_matrix'
    source_dir.mkdir(parents=True)
    for name in ('barcodes.tsv.gz', 'features.tsv.gz', 'matrix.mtx.gz'):
        (source_dir / name).write_text(name, encoding='utf-8')

    sample_out = tmp_path / '01-CellRanger' / 'S1'
    sample_out.mkdir(parents=True)
    runner = MatrixReader()

    dest_first = runner._copy_sample_matrix_result(source_dir, sample_out, '10x')
    assert dest_first == sample_out / 'filtered_feature_bc_matrix'
    assert '已复制样本矩阵结果' in runner.logs[-1]

    dest_second = runner._copy_sample_matrix_result(source_dir, sample_out, '10x')
    assert dest_second == dest_first
    assert '复用已同步的样本矩阵结果' in runner.logs[-1]
