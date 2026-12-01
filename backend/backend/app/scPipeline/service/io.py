from __future__ import annotations

import os

from datetime import datetime
from pathlib import Path
from typing import Any

from backend.app.scPipeline.service.common import SCPIPELINE_CONDA_ENV, ScPipelineRunnerError

SAMPLE_LABEL_MAX_LENGTH = 100


class PipelineIOMixin:
    sample_obs_col = 'Sample'
    group_obs_col = 'Group'

    def resolve_output_file(self, file_path: str) -> Path:
        from backend.app.scPipeline.service.output_manifest import resolve_output_file

        return resolve_output_file(self.output_root, file_path)

    def _step_dir(self, step_type: str) -> Path:
        out_dir = self.output_root / self.step_dirs[step_type]
        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir

    def _samples(self) -> list[dict[str, Any]]:
        metadata = self.pipeline.metadata_json or {}
        return list(metadata.get('samples') or [])

    @staticmethod
    def _sample_source_name(item: dict[str, Any]) -> str | None:
        """Return the immutable source folder name used to locate Cell Ranger data."""
        for key in ('folderName', 'folder_name', 'source_sample', 'sample', 'sampleName'):
            val = item.get(key)
            if val is not None and str(val).strip():
                return str(val).strip()
        return None

    @classmethod
    def _sample_display_name(cls, item: dict[str, Any]) -> str | None:
        """Return the editable analysis label, falling back to the source name."""
        for key in ('sampleName', 'sample_name', 'display_name', 'sample'):
            val = item.get(key)
            if val is not None and str(val).strip():
                return str(val).strip()
        return cls._sample_source_name(item)

    @classmethod
    def _sample_params(cls, params: dict[str, Any]) -> list[dict[str, Any]]:
        configured = params.get('samples') or params.get('sample_groups') or []
        return [item for item in configured if isinstance(item, dict) and item.get('enabled') is not False]

    def _selected_samples(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        samples = self._samples()
        raw_list = params.get('samples') if isinstance(params.get('samples'), list) else params.get('sample_groups')
        if not isinstance(raw_list, list) or (raw_list is params.get('sample_groups') and not raw_list):
            return samples
        requested_names = {
            source_name
            for item in self._sample_params(params)
            if (source_name := self._sample_source_name(item))
        }
        return [sample for sample in samples if self._sample_source_name(sample) in requested_names]

    def _sample_names(self, params: dict[str, Any]) -> dict[str, str]:
        names: dict[str, str] = {}
        for item in self._sample_params(params):
            source_name = self._sample_source_name(item)
            display_name = self._sample_display_name(item)
            if source_name and display_name:
                names[source_name] = display_name
        return names

    @staticmethod
    def _validate_sample_label(label: str) -> None:
        """Reject labels that cannot be used safely as a per-sample output directory."""
        if (
            not label
            or label.startswith('.')
            or any(char in label for char in '/\\')
            or any(ord(char) < 32 or ord(char) == 127 for char in label)
        ):
            raise ScPipelineRunnerError(f'样本名称“{label}”不合法：不能以“.”开头，也不能包含 / \\ 或控制字符')
        if len(label) > SAMPLE_LABEL_MAX_LENGTH:
            raise ScPipelineRunnerError(f'样本名称“{label[:20]}…”过长，最多 {SAMPLE_LABEL_MAX_LENGTH} 个字符')

    def _resolved_sample_names(self, params: dict[str, Any], samples: list[dict[str, Any]]) -> dict[str, str]:
        """Map each selected source sample to a validated analysis label that no other sample uses."""
        configured = self._sample_names(params)
        resolved: dict[str, str] = {}
        owners: dict[str, str] = {}
        for sample in samples:
            source_name = self._sample_source_name(sample)
            if not source_name:
                continue
            label = configured.get(source_name, source_name)
            self._validate_sample_label(label)
            owner = owners.setdefault(label, source_name)
            if owner != source_name:
                raise ScPipelineRunnerError(f'样本名称“{label}”重复（{owner}、{source_name}），请为每个样本设置不同名称')
            resolved[source_name] = label
        return resolved

    def validate_sample_names(self, params: dict[str, Any]) -> None:
        self._resolved_sample_names(params, self._selected_samples(params))

    def _sample_groups(self, params: dict[str, Any]) -> dict[str, str]:
        groups: dict[str, str] = {}
        for item in self._sample_params(params):
            source_name = self._sample_source_name(item)
            display_name = self._sample_display_name(item)
            if source_name:
                groups[source_name] = str(item.get('group') or display_name or source_name).strip()
        return groups

    def _standardize_sample_group_obs(self, adata) -> None:
        if self.sample_obs_col not in adata.obs and 'sample' in adata.obs:
            adata.obs[self.sample_obs_col] = adata.obs['sample']
        if self.group_obs_col not in adata.obs and 'group' in adata.obs:
            adata.obs[self.group_obs_col] = adata.obs['group']

    def _sample_col(self, adata) -> str:
        if self.sample_obs_col in adata.obs:
            return self.sample_obs_col
        if 'sample' in adata.obs:
            return 'sample'
        raise ScPipelineRunnerError('AnnData metadata 中缺少 Sample 列')

    def _group_col(self, adata) -> str:
        if self.group_obs_col in adata.obs:
            return self.group_obs_col
        if 'group' in adata.obs:
            return 'group'
        raise ScPipelineRunnerError('AnnData metadata 中缺少 Group 列')

    def _read_h5ad(self, relative_path: str, *, backed: str | None = None):
        sc = self._scanpy()
        file_path = self.output_root / relative_path
        if not file_path.exists():
            raise ScPipelineRunnerError(f'前置结果不存在，请先完成上一步: {relative_path}')
        if backed is not None:
            return sc.read_h5ad(file_path, backed=backed)
        return sc.read_h5ad(file_path)

    def _annotation_result_h5ad_path(self) -> Path:
        return self.output_root / '06-Cell_type_annotation' / 'result.h5ad'

    def _write_h5ad(self, adata, path: Path) -> None:
        from uuid import uuid4

        path.parent.mkdir(parents=True, exist_ok=True)
        compression = os.environ.get('SCPIPELINE_H5AD_COMPRESSION', 'gzip').strip().lower()
        if compression in {'', '0', 'false', 'none', 'off'}:
            compression = None
        temporary = path.with_name(f'.{path.name}.{uuid4().hex}.tmp')
        try:
            adata.write_h5ad(temporary, compression=compression)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _remove_file(path: Path) -> None:
        path.unlink(missing_ok=True)

    @staticmethod
    def _resolution_label(resolution: Any) -> str:
        value = round(float(resolution), 4)
        if value.is_integer():
            return f'{value:.1f}'
        return f'{value:.4f}'.rstrip('0').rstrip('.')

    def _cluster_key(self, params: dict[str, Any], adata) -> str:
        saved = self._saved_cluster_params({}) if hasattr(self, '_saved_cluster_params') else {}
        if params.get('cluster_key'):
            key = params['cluster_key']
        elif params.get('cluster_method') is not None or params.get('resolution') is not None:
            selected = {**saved, **{key: value for key, value in params.items() if value is not None}}
            key = f"{selected.get('cluster_method', 'leiden')}_{self._resolution_label(selected.get('resolution', 0.5))}"
        else:
            key = adata.uns.get('active_cluster_key') or saved.get('active_cluster_key')
            if not key and saved:
                key = f"{saved.get('cluster_method', 'leiden')}_{self._resolution_label(saved.get('resolution', 0.5))}"
            if not key:
                # Legacy objects with exactly one clustering are unambiguous.
                columns = [col for col in adata.obs if col.startswith(('leiden_', 'louvain_'))]
                key = columns[0] if len(columns) == 1 else None
        if key in adata.obs:
            return key
        raise ScPipelineRunnerError(f'当前聚类结果不存在或不明确（{key or "未指定"}），请重新运行聚类步骤')

    def _table(self, df) -> dict[str, Any]:
        if df is None or df.empty:
            return {'columns': [], 'data': []}
        import math
        import numbers

        raw_records = df.astype(object).where(df.notna(), None).to_dict('records')
        data = []
        for record in raw_records:
            cleaned = {}
            for key, value in record.items():
                if isinstance(value, bool) or value is None:
                    cleaned[key] = value
                elif isinstance(value, numbers.Real) and not isinstance(value, numbers.Integral):
                    as_float = float(value)
                    cleaned[key] = as_float if math.isfinite(as_float) else None
                else:
                    cleaned[key] = value
            data.append(cleaned)
        return {'columns': [str(col) for col in df.columns], 'data': data}

    def _file_url(self, relative_path: str) -> str:
        from urllib.parse import quote

        version = f'?version={self.output_root.name}' if self.output_root.parent.name == '.runs' else ''
        return f'/api/v1/sc-pipeline/{self.pipeline.id}/files/{quote(relative_path, safe="/")}{version}'

    def _file_item(self, name: str, relative_path: str, file_type: str | None = None) -> dict[str, str]:
        item = {'name': name, 'path': self._file_url(relative_path)}
        if file_type:
            item['type'] = file_type
        return item

    def _log(self, message: str) -> None:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        line = f'[{timestamp}] {message}'
        self._run_logs.append(line)
        step_type = self._current_step_type
        if step_type:
            log_path = self._live_log_path(step_type)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open('a', encoding='utf-8') as handle:
                handle.write(f'{line}\n')

    def _logs(self, step_type: str) -> list[str]:
        if self._run_logs:
            return self._run_logs
        return [f'{step_type} started in conda env {SCPIPELINE_CONDA_ENV}', f'{step_type} completed']

    def read_step_logs(self, step_type: str) -> list[str]:
        log_path = self._live_log_path(step_type)
        if not log_path.exists():
            return []
        return log_path.read_text(encoding='utf-8', errors='replace').splitlines()

    def _live_log_path(self, step_type: str) -> Path:
        safe_step_type = ''.join(char if char.isalnum() or char in {'_', '-'} else '_' for char in step_type)
        return self.output_root / f'.{safe_step_type}.live.log'


def validate_pipeline_sample_names(pipeline: Any, params: dict[str, Any]) -> None:
    """Validate data-load sample labels before a task is queued, without touching the output tree."""
    resolver = PipelineIOMixin()
    resolver.pipeline = pipeline
    if not resolver._selected_samples(params):
        raise ScPipelineRunnerError('请至少启用一个有效样本')
    resolver.validate_sample_names(params)
