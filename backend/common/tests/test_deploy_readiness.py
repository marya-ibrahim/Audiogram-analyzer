"""
جاهزية النشر: endpoint الصحة + حماية الإعدادات عند DEBUG=False.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from rest_framework.test import APIClient

BACKEND = Path(__file__).resolve().parents[2]


@pytest.mark.django_db
def test_health_is_public():
    resp = APIClient().get('/api/health/')
    assert resp.status_code == 200
    assert resp.json() == {'status': 'ok'}


@pytest.mark.django_db
def test_health_ignores_invalid_token():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION='Bearer not-a-real-token')
    assert client.get('/api/health/').status_code == 200


def _import_settings(**env_overrides):
    env = {k: v for k, v in os.environ.items() if k not in ('SECRET_KEY', 'DEBUG')}
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, '-c', 'import audiogram.settings'],
        cwd=BACKEND, env=env, capture_output=True, text=True,
    )


def test_production_mode_refuses_default_secret_key():
    result = _import_settings(DEBUG='False')
    assert result.returncode != 0
    assert 'SECRET_KEY' in result.stderr


def test_production_mode_accepts_custom_secret_key():
    assert _import_settings(DEBUG='False', SECRET_KEY='x' * 50).returncode == 0


def test_development_mode_keeps_working_without_env():
    assert _import_settings().returncode == 0
