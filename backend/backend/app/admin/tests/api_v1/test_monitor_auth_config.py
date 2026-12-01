from backend.core.conf import settings


def test_monitor_routes_are_not_jwt_excluded() -> None:
    monitor_paths = [
        f'{settings.FASTAPI_API_V1_PATH}/monitors/redis',
        f'{settings.FASTAPI_API_V1_PATH}/monitors/server',
    ]

    for path in monitor_paths:
        assert path not in settings.TOKEN_REQUEST_PATH_EXCLUDE
        assert not any(pattern.match(path) for pattern in settings.TOKEN_REQUEST_PATH_EXCLUDE_PATTERN)
