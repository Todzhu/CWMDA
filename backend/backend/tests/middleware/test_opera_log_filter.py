from backend.middleware.opera_log_middleware import OperaLogMiddleware


def test_public_tool_data_download_is_excluded_from_operation_log() -> None:
    path = '/api/v1/sys/analysis-tools/tools/data/scRNA/monocle/data/fib.rds'

    assert OperaLogMiddleware.should_log_operation(path) is False


def test_authenticated_api_paths_still_write_operation_log() -> None:
    path = '/api/v1/sys/analysis-tools/tasks'

    assert OperaLogMiddleware.should_log_operation(path) is True
