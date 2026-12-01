"""Tests use dummy services and never load the deployment's .env or app lifespan."""

import os
import socket
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

_test_environment = TemporaryDirectory(prefix='fba-tests-')
test_env_path = Path(_test_environment.name) / '.env'
test_env_path.write_text('', encoding='utf-8')
os.environ['FBA_ENV_FILE'] = str(test_env_path)
os.environ.update({
    'ENVIRONMENT': 'dev',
    'DATABASE_TYPE': 'mysql',
    'DATABASE_HOST': '127.0.0.1',
    'DATABASE_PORT': '1',
    'DATABASE_USER': 'test',
    'DATABASE_PASSWORD': 'test',
    'DATABASE_SCHEMA': 'fba_test',
    'REDIS_HOST': '127.0.0.1',
    'REDIS_PORT': '1',
    'REDIS_PASSWORD': 'test',
    'REDIS_DATABASE': '15',
    'TOKEN_SECRET_KEY': 'isolated-test-key-not-for-deployment',
    'CELERY_BROKER': 'redis',
    'CELERY_BROKER_REDIS_DATABASE': '15',
    'CELERY_RABBITMQ_HOST': '127.0.0.1',
    'CELERY_RABBITMQ_PORT': '1',
    'CELERY_RABBITMQ_USERNAME': 'test',
    'CELERY_RABBITMQ_PASSWORD': 'test',
    'EMAIL_USERNAME': 'test',
    'EMAIL_PASSWORD': 'test',
    'OAUTH2_GITHUB_CLIENT_ID': 'test',
    'OAUTH2_GITHUB_CLIENT_SECRET': 'test',
    'OAUTH2_GOOGLE_CLIENT_ID': 'test',
    'OAUTH2_GOOGLE_CLIENT_SECRET': 'test',
    'LIMS_DB_HOST': '127.0.0.1',
    'LIMS_DB_PORT': '1',
    'LIMS_DB_USER': 'test',
    'LIMS_DB_PASSWORD': 'test',
})


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture(autouse=True)
def block_network_connections(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError('Tests must mock external database, Redis and network connections')

    monkeypatch.setattr(socket.socket, 'connect', reject_connection)
    monkeypatch.setattr(socket.socket, 'connect_ex', reject_connection)
