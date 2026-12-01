from pathlib import Path
from typing import Iterable

from backend.core.conf import settings

DEFAULT_SCRNA_DATA_ROOT = '/mnt/NexData_file/nas/outputdata/cellranger_out'
MATRIX_FILE_OPTIONS = {
    'barcodes.tsv[.gz]': ('barcodes.tsv.gz', 'barcodes.tsv'),
    'features.tsv[.gz] 或 genes.tsv[.gz]': ('features.tsv.gz', 'features.tsv', 'genes.tsv.gz', 'genes.tsv'),
    'matrix.mtx[.gz]': ('matrix.mtx.gz', 'matrix.mtx'),
}
DEFAULT_SOURCE_PROJECT_LIMIT = 20
MATRIX_DIR_NAMES = {'filtered_feature_bc_matrix', 'filter_matrix'}
MAX_MATRIX_SEARCH_DEPTH = 5
PLATFORM_10X = '10x'
PLATFORM_C4 = 'c4'
PLATFORM_SEEKSOUL = 'seeksoul'
IGNORED_PROJECT_DIR_NAMES = {
    'cache',
    'report',
    'reports',
    'log',
    'logs',
    'tmp',
    'temp',
}


class SourceProjectService:
    """扫描服务器上的 CellRanger 项目目录。"""

    @property
    def data_root(self) -> Path:
        root = getattr(settings, 'SC_PIPELINE_DATA_ROOT', DEFAULT_SCRNA_DATA_ROOT)
        return Path(root).expanduser().resolve()

    def _resolve_project_path(self, project_id: str) -> Path:
        if not project_id or '/' in project_id or '\\' in project_id or project_id in {'.', '..'}:
            raise ValueError('项目编号不合法')

        project_path = (self.data_root / project_id).resolve()
        if self.data_root not in project_path.parents and project_path != self.data_root:
            raise ValueError('项目路径不合法')
        return project_path

    @staticmethod
    def _safe_iter_dirs(path: Path) -> Iterable[Path]:
        try:
            children = list(path.iterdir())
        except OSError:
            return []

        dirs = []
        for item in children:
            try:
                if item.is_dir():
                    dirs.append(item)
            except OSError:
                continue
        return dirs

    @staticmethod
    def _sample_dirs(project_path: Path) -> list[Path]:
        return [
            sample_path
            for sample_path in SourceProjectService._safe_iter_dirs(project_path)
            if sample_path.name.strip().lower() not in IGNORED_PROJECT_DIR_NAMES
            and not sample_path.name.startswith('.')
        ]

    @staticmethod
    def _has_required_matrix_files(path: Path) -> bool:
        try:
            existing_files = {item.name for item in path.iterdir() if item.is_file()}
        except OSError:
            return False
        return all(any(filename in existing_files for filename in options) for options in MATRIX_FILE_OPTIONS.values())

    @staticmethod
    def _normalize_platform(platform: str | None) -> str:
        return str(platform or '').strip().lower()

    @staticmethod
    def _allow_recursive_matrix_search(platform: str | None) -> bool:
        normalized_platform = SourceProjectService._normalize_platform(platform)
        return normalized_platform not in {
            '',
            PLATFORM_10X,
            PLATFORM_C4,
            PLATFORM_SEEKSOUL,
            'cellranger',
            'cellranger_10x',
        }

    @staticmethod
    def _matrix_dir_candidates(sample_path: Path, platform: str | None = None) -> list[Path]:
        nested_sample_path = sample_path / sample_path.name
        common_10x_candidates = [
            sample_path,
            sample_path / 'filtered_feature_bc_matrix',
            sample_path / 'outs' / 'filtered_feature_bc_matrix',
        ]
        c4_candidates = [
            sample_path / 'output' / 'filter_matrix',
            sample_path / '02.count' / 'filter_matrix',
            sample_path / 'filter_matrix',
        ]
        seeksoul_candidates = [
            nested_sample_path / 'Outs' / 'filtered_feature_bc_matrix',
            nested_sample_path / 'outs' / 'filtered_feature_bc_matrix',
            sample_path / 'Outs' / 'filtered_feature_bc_matrix',
            sample_path / 'outs' / 'filtered_feature_bc_matrix',
            sample_path / 'Analysis' / 'step3' / 'filtered_feature_bc_matrix',
            sample_path / 'filtered_feature_bc_matrix',
        ]
        normalized_platform = SourceProjectService._normalize_platform(platform)
        if normalized_platform == PLATFORM_C4:
            return c4_candidates
        if normalized_platform == PLATFORM_SEEKSOUL:
            return seeksoul_candidates
        if normalized_platform in {'', PLATFORM_10X, 'cellranger', 'cellranger_10x'}:
            return common_10x_candidates
        return common_10x_candidates + c4_candidates + seeksoul_candidates

    @staticmethod
    def _path_depth(path: Path, root: Path) -> int:
        try:
            return len(path.relative_to(root).parts)
        except ValueError:
            return MAX_MATRIX_SEARCH_DEPTH + 1

    @staticmethod
    def _find_matrix_dir(sample_path: Path, platform: str | None = None) -> Path | None:
        valid_candidates: list[Path] = []
        pending = list(SourceProjectService._safe_iter_dirs(sample_path))
        normalized_platform = SourceProjectService._normalize_platform(platform)
        allowed_matrix_dir_names = {'filtered_feature_bc_matrix'}
        if normalized_platform == PLATFORM_C4:
            allowed_matrix_dir_names = {'filter_matrix'}
        elif normalized_platform == PLATFORM_SEEKSOUL:
            allowed_matrix_dir_names = {'filtered_feature_bc_matrix'}
        elif normalized_platform not in {'', PLATFORM_10X, 'cellranger', 'cellranger_10x'}:
            allowed_matrix_dir_names = MATRIX_DIR_NAMES
        while pending:
            item = pending.pop(0)
            depth = SourceProjectService._path_depth(item, sample_path)
            if depth > MAX_MATRIX_SEARCH_DEPTH:
                continue
            if item.name in allowed_matrix_dir_names and SourceProjectService._has_required_matrix_files(item):
                valid_candidates.append(item)
                continue
            if depth < MAX_MATRIX_SEARCH_DEPTH:
                pending.extend(SourceProjectService._safe_iter_dirs(item))
        if not valid_candidates:
            return None
        return sorted(valid_candidates, key=lambda item: (SourceProjectService._path_depth(item, sample_path), str(item)))[0]

    @staticmethod
    def _matrix_dir(sample_path: Path, platform: str | None = None, allow_recursive: bool = True) -> Path:
        for candidate in SourceProjectService._matrix_dir_candidates(sample_path, platform):
            if candidate.exists() and candidate.is_dir() and SourceProjectService._has_required_matrix_files(candidate):
                return candidate

        if allow_recursive and SourceProjectService._allow_recursive_matrix_search(platform):
            found = SourceProjectService._find_matrix_dir(sample_path, platform)
            if found is not None:
                return found

        candidates = SourceProjectService._matrix_dir_candidates(sample_path, platform)
        for candidate in candidates:
            if any((candidate / filename).is_file() for options in MATRIX_FILE_OPTIONS.values() for filename in options):
                return candidate
        return candidates[0] if candidates else sample_path / 'outs' / 'filtered_feature_bc_matrix'

    @staticmethod
    def _exists_in_sample_or_outs(sample_path: Path, filename: str) -> bool:
        nested_sample_path = sample_path / sample_path.name
        return any(
            (base / filename).exists()
            for base in (
                sample_path,
                sample_path / 'outs',
                sample_path / 'Outs',
                sample_path / 'output',
                nested_sample_path / 'outs',
                nested_sample_path / 'Outs',
            )
        )

    def inspect_sample(self, sample_path: Path, platform: str | None = None, allow_recursive: bool = True) -> dict:
        matrix_dir = self._matrix_dir(sample_path, platform, allow_recursive=allow_recursive)
        try:
            existing_files = {item.name for item in matrix_dir.iterdir() if item.is_file()} if matrix_dir.exists() else set()
            read_error = None
        except OSError as exc:
            existing_files = set()
            read_error = str(exc)
        missing_files = [
            label for label, options in MATRIX_FILE_OPTIONS.items()
            if not any(filename in existing_files for filename in options)
        ]
        return {
            'sample': sample_path.name,
            'path': str(sample_path),
            'matrix_path': str(matrix_dir),
            'valid': not missing_files and read_error is None,
            'missing_files': missing_files,
            'has_metrics_summary': self._exists_in_sample_or_outs(sample_path, 'metrics_summary.csv'),
            'has_web_summary': self._exists_in_sample_or_outs(sample_path, 'web_summary.html'),
            'error': read_error or (f'缺少矩阵文件: {"、".join(missing_files)}' if missing_files else None),
        }

    def inspect_project(self, project_id: str, platform: str | None = None) -> dict:
        project_path = self._resolve_project_path(project_id)
        if not project_path.exists() or not project_path.is_dir():
            raise FileNotFoundError('项目不存在')

        project_as_sample = self.inspect_sample(project_path, platform, allow_recursive=False)
        excluded_samples = []
        if project_as_sample['valid']:
            samples = [project_as_sample]
        else:
            inspected_samples = [
                self.inspect_sample(sample_path, platform)
                for sample_path in sorted(self._sample_dirs(project_path), key=lambda item: item.name)
            ]
            samples = [sample for sample in inspected_samples if sample['valid']]
            excluded_samples = [sample for sample in inspected_samples if not sample['valid']]
        return {
            'project_id': project_path.name,
            'path': str(project_path),
            'sample_count': len(samples),
            'valid_sample_count': len(samples),
            'valid': bool(samples),
            'samples': samples,
            'excluded_samples': excluded_samples,
        }

    def summarize_project(self, project_path: Path) -> dict:
        return {
            'project_id': project_path.name,
            'path': str(project_path),
            'sample_count': 0,
            'valid_sample_count': 0,
            'valid': True,
            'samples': [],
        }

    def list_projects(self, keyword: str | None = None, limit: int = DEFAULT_SOURCE_PROJECT_LIMIT) -> list[dict]:
        root = self.data_root
        if not root.exists() or not root.is_dir():
            return []

        normalized_keyword = (keyword or '').strip().lower()
        max_count = max(1, min(limit or DEFAULT_SOURCE_PROJECT_LIMIT, 200))
        projects: list[dict] = []
        project_paths = sorted(self._safe_iter_dirs(root), key=lambda item: item.name, reverse=True)
        for project_path in project_paths:
            if normalized_keyword and normalized_keyword not in project_path.name.lower():
                continue
            projects.append(self.summarize_project(project_path))
            if len(projects) >= max_count:
                break
        return projects


source_project_service = SourceProjectService()
