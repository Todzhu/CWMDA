"""Subprocess environment sanitization utilities."""

from __future__ import annotations

import os

from collections.abc import Mapping

SECRET_ENV_SUBSTRINGS: tuple[str, ...] = (
    'SECRET',
    'PASSWORD',
    'TOKEN',
    'PRIVATE_KEY',
    'API_KEY',
    'ACCESS_KEY',
)

SECRET_ENV_PREFIXES: tuple[str, ...] = (
    'DATABASE_',
    'REDIS_',
    'LIMS_DB_',
    'EMAIL_',
    'OAUTH2_',
    'CELERY_BROKER',
    'CELERY_RESULT',
    'SINGLECELL_LAB_',
)


def sanitized_subprocess_env(
    *,
    extra: Mapping[str, str] | None = None,
    single_thread: bool = False,
) -> dict[str, str]:
    """Return a copy of os.environ stripped of backend secrets and credentials."""
    clean_env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(SECRET_ENV_PREFIXES)
        and not any(token in key.upper() for token in SECRET_ENV_SUBSTRINGS)
    }
    if single_thread:
        clean_env.update({
            'OMP_NUM_THREADS': '1',
            'OPENBLAS_NUM_THREADS': '1',
            'MKL_NUM_THREADS': '1',
            'VECLIB_MAXIMUM_THREADS': '1',
        })
    if extra:
        clean_env.update(extra)
    return clean_env
