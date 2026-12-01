import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from backend.app.cloudTools.api.v1 import execute
from backend.common.exception import errors


def make_database(tasks, *, batch=False, fail_commit=False):
    result = Mock()
    result.scalar_one_or_none.return_value = tasks[0]
    result.scalars.return_value.all.return_value = tasks
    return SimpleNamespace(execute=AsyncMock(return_value=result), delete=AsyncMock(),
                           commit=AsyncMock(side_effect=RuntimeError('commit failed') if fail_commit else None))


@pytest.mark.anyio
@pytest.mark.parametrize('status', ['pending', 'running'])
@pytest.mark.parametrize('batch', [False, True])
async def test_active_tasks_cannot_be_deleted(tmp_path, monkeypatch, status, batch):
    output = tmp_path / 'result.txt'
    output.write_text('keep')
    tasks = [SimpleNamespace(status=status, output_dir=str(tmp_path))]
    if batch:
        tasks.insert(0, SimpleNamespace(status='completed', output_dir=str(tmp_path)))
    db = make_database(tasks)
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    with pytest.raises(errors.ConflictError):
        if batch:
            await execute.delete_tasks_batch(db, request, [1, 2])
        else:
            await execute.delete_task(db, request, 1)
    assert 'FOR UPDATE' in str(db.execute.call_args.args[0])
    db.delete.assert_not_awaited()
    db.commit.assert_not_awaited()
    assert output.read_text() == 'keep'


@pytest.mark.anyio
@pytest.mark.parametrize('batch', [False, True])
@pytest.mark.parametrize('fail_commit', [False, True])
async def test_task_files_are_removed_only_after_commit(tmp_path, batch, fail_commit):
    directory = tmp_path / 'output'
    directory.mkdir()
    output = directory / 'result.txt'
    output.write_text('keep')
    db = make_database([SimpleNamespace(status='completed', output_dir=str(directory))], fail_commit=fail_commit)
    request = SimpleNamespace(user=SimpleNamespace(id=7))
    async def remove():
        if batch:
            await execute.delete_tasks_batch(db, request, [1])
        else:
            await execute.delete_task(db, request, 1)
    if fail_commit:
        with pytest.raises(RuntimeError, match='commit failed'):
            await remove()
        assert output.read_text() == 'keep'
    else:
        await remove()
        assert not directory.exists()


def test_csv_read_limit_applies_to_the_total_without_truncating(tmp_path, monkeypatch):
    monkeypatch.setattr(execute.settings, 'ANALYSIS_INLINE_CONTENT_SIZE_MAX', 8)
    first, second = tmp_path / 'first.csv', tmp_path / 'second.csv'
    first.write_bytes(b'a,b\n1,2\n')
    second.write_bytes(b'x')
    assert execute._read_input_csv_files({'a': str(first)}) == {'a': 'a,b\n1,2\n'}
    with pytest.raises(errors.PayloadTooLargeError):
        execute._read_input_csv_files({'a': str(first), 'b': str(second)})
    first.write_bytes(b'x' * 9)
    with pytest.raises(errors.PayloadTooLargeError):
        execute._read_input_csv_files({'a': str(first)})


@pytest.mark.anyio
async def test_csv_disk_read_does_not_block_requests(monkeypatch):
    entered, release = threading.Event(), threading.Event()
    def read_files(files):
        entered.set()
        assert release.wait(2)
        return {'data': 'a,b'}
    monkeypatch.setattr(execute, '_read_input_csv_files', read_files)
    db = make_database([SimpleNamespace(input_files={}, input_params={'alpha': 1})])
    pending = asyncio.create_task(execute.get_task_input_data(db, SimpleNamespace(user=SimpleNamespace(id=7)), 1))
    try:
        assert await asyncio.wait_for(asyncio.to_thread(entered.wait, 1), 1.5)
        assert not pending.done()
    finally:
        release.set()
    response = await pending
    assert response.data == {'file_contents': {'data': 'a,b'}, 'input_params': {'alpha': 1}}
