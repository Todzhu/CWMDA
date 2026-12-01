import json
from pathlib import Path


def collect_result_manifest(output_dir: str, config: dict | None) -> dict:
    root = Path(output_dir).resolve()
    config = config or {}
    if isinstance(config, str):
        config = json.loads(config)
    files = {p.relative_to(root).as_posix(): p.stat().st_size
             for p in root.rglob('*') if p != root / '.execution.lock' and p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root)}
    missing_required = []
    missing_optional = []
    for output in config.get('outputs', []):
        path = output.get('path')
        if path and not files.get(path):
            (missing_required if output.get('required') else missing_optional).append(path)
    for alternatives in config.get('required_any', []):
        if not any(files.get(path) for path in alternatives):
            missing_required.append(' | '.join(alternatives))
    return {'files': files, 'missing_required': missing_required, 'missing_optional': missing_optional}
