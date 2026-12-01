"""Per-run output views. The database publishes a view only after a successful run."""

from datetime import datetime
import json
import os
from pathlib import Path
import shutil

from backend.app.scPipeline.service.common import BASE_PATH, ScPipelineRunnerError
from backend.common.execution.locks import execution_lock


STEP_DIRECTORIES = {
    'data_load': ('01-CellRanger', '02-Data_QC'),
    'cell_filter': ('03-Cell_filter',),
    'cluster': ('04-Dimension_reduction_cluster',),
    'marker_gene': ('05-Marker_gene_analysis',),
    'cell_annotation': ('06-Cell_type_annotation',),
    'report': (),
}
MANIFEST_NAME = '.output_manifest.json'


def _median_root() -> Path:
    configured = os.environ.get('MEDIAN_DIR', '').strip()
    if not configured:
        try:
            from backend.core.conf import settings

            configured = (settings.MEDIAN_DIR or '').strip()
        except ModuleNotFoundError:
            configured = ''
    return Path(configured) if configured else BASE_PATH / 'median'


def pipeline_output_root(pipeline, user_id: int) -> Path:
    return _median_root() / str(user_id) / 'sc-pipeline' / str(pipeline.id)


def output_version_root(root: Path, version: str | None) -> Path:
    if version is None:
        return root
    if not version or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in version):
        raise ScPipelineRunnerError('结果版本不合法')
    return root / '.runs' / version


def current_output_root(pipeline, user_id: int) -> Path:
    return output_version_root(pipeline_output_root(pipeline, user_id), (pipeline.metadata_json or {}).get('output_version'))


def _copy_editable_file(source, destination):
    source = Path(source)
    if source.suffix in {'.h5ad', '.rds'}:
        # These large artifacts are always replaced atomically by their writers.
        os.link(source, destination, follow_symlinks=True)
    else:
        shutil.copy2(source, destination)
    return str(destination)


def prepare_output_run(root: Path, task_id: str, step_type: str, params: dict, *, source_version: str | None = None) -> Path:
    source = output_version_root(root, source_version)
    destination = output_version_root(root, task_id)
    destination.mkdir(parents=True, exist_ok=False)
    auxiliary = step_type == 'cell_annotation' and params.get('annotation_action') == 'plot_marker_expression'
    reuse_current = step_type == 'cluster' or (
        step_type == 'cell_annotation' and params.get('annotation_action') in {'manual_revision', 'plot_marker_expression'}
    )
    order = list(STEP_DIRECTORIES)
    current_index = order.index(step_type)
    for index, kind in enumerate(order):
        for name in STEP_DIRECTORIES[kind]:
            existing = source / name
            if not existing.is_dir():
                continue
            if index < current_index or (auxiliary and index > current_index):
                (destination / name).symlink_to(existing.resolve(), target_is_directory=True)
            elif index == current_index and reuse_current:
                shutil.copytree(existing, destination / name, copy_function=_copy_editable_file)
    # Annotation parameters describe the successful primary annotation, not an auxiliary plot.
    if step_type == 'report' or auxiliary:
        for name in ('parameters.json', 'result.rds', 'report.html'):
            existing = source / name
            if existing.is_file():
                _copy_editable_file(existing, destination / name)
        stamp = source / '.downloads/result_rds_stamp.json'
        if stamp.is_file():
            (destination / '.downloads').mkdir()
            shutil.copy2(stamp, destination / '.downloads' / stamp.name)
    (destination / '.run_context.json').write_text(json.dumps({
        'version': task_id, 'source_version': source_version, 'step_type': step_type,
        'params': params, 'created_at': datetime.now().isoformat(),
    }, ensure_ascii=False), encoding='utf-8')
    return destination


def _walk_visible(root: Path):
    # Links to upstream runs are allowed only inside this pipeline; never traverse cycles.
    boundary = (root.parent.parent if root.parent.name == '.runs' else root).resolve()
    seen = set()
    for directory, directories, filenames in os.walk(root, followlinks=True):
        real_directory = Path(directory).resolve()
        if real_directory in seen or not real_directory.is_relative_to(boundary):
            directories.clear()
            continue
        seen.add(real_directory)
        directories[:] = sorted(name for name in directories if not name.startswith('.'))
        for name in sorted(filenames):
            path = Path(directory) / name
            if not name.startswith('.') and path.resolve().is_relative_to(boundary):
                yield path


def output_files(root: Path) -> list[Path]:
    manifest = root / MANIFEST_NAME
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding='utf-8'))
        return [root / name for name in data['files']]
    if root.parent.name == '.runs':
        return []
    return list(_walk_visible(root))


def finalize_output_run(root: Path, step_type: str, params: dict) -> None:
    context = json.loads((root / '.run_context.json').read_text(encoding='utf-8'))
    files = [path.relative_to(root).as_posix() for path in _walk_visible(root)]
    payload = {**context, 'step_type': step_type, 'params': params, 'files': files,
               'completed_at': datetime.now().isoformat()}
    (root / MANIFEST_NAME).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')


def checked_output_path(root: Path, file_path: str) -> Path:
    relative = Path(file_path)
    if relative.is_absolute() or any(part.startswith('.') for part in relative.parts):
        raise ScPipelineRunnerError('无权访问该文件')
    full_path = root / relative
    # A view may refer to an older run, but never outside this pipeline's storage.
    boundary = root.parent.parent if root.parent.name == '.runs' else root
    if not full_path.resolve().is_relative_to(boundary.resolve()):
        raise ScPipelineRunnerError('无权访问该文件')
    if not full_path.is_file():
        raise ScPipelineRunnerError('文件不存在')
    return full_path


def resolve_output_file(root: Path, file_path: str) -> Path:
    full_path = checked_output_path(root, file_path)
    manifest = root / MANIFEST_NAME
    if root.parent.name == '.runs' and not manifest.is_file():
        raise ScPipelineRunnerError('结果尚未发布')
    if manifest.exists() and Path(file_path).as_posix() not in json.loads(manifest.read_text())['files']:
        raise ScPipelineRunnerError('文件不属于当前结果版本')
    return full_path
