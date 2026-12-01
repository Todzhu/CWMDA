import pytest

from backend.app.scPipeline.service import output_manifest


@pytest.fixture(autouse=True)
def isolate_pipeline_output_storage(tmp_path, monkeypatch):
    """All implicit pipeline paths used by workers and APIs stay inside each test."""
    monkeypatch.setattr(output_manifest, 'BASE_PATH', tmp_path / 'backend')
