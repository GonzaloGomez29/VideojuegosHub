"""Unit tests for the zenodo feature — pure logic, no Flask app, no DB.

Covers how ``ZenodoService`` resolves its API URL from the environment and how
it wires the access token into the request parameters. No HTTP is performed:
these tests only exercise configuration logic.
"""

from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from app.features.zenodo.services import ZenodoService
from app.features.zenodo.urls import get_zenodo_record_url

pytestmark = pytest.mark.unit

SANDBOX_URL = "https://sandbox.zenodo.org/api/deposit/depositions"
PRODUCTION_URL = "https://zenodo.org/api/deposit/depositions"


def _service(monkeypatch, **env):
    """Build a ZenodoService with a controlled environment."""
    for key in ("FLASK_ENV", "ZENODO_API_URL", "ZENODO_ACCESS_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return ZenodoService()


def test_development_environment_uses_sandbox_url(monkeypatch):
    service = _service(monkeypatch, FLASK_ENV="development")
    assert service.ZENODO_API_URL == SANDBOX_URL


def test_production_environment_uses_live_url(monkeypatch):
    service = _service(monkeypatch, FLASK_ENV="production")
    assert service.ZENODO_API_URL == PRODUCTION_URL


def test_unknown_environment_falls_back_to_sandbox_url(monkeypatch):
    service = _service(monkeypatch, FLASK_ENV="staging")
    assert service.ZENODO_API_URL == SANDBOX_URL


def test_missing_flask_env_defaults_to_sandbox_url(monkeypatch):
    service = _service(monkeypatch)
    assert service.ZENODO_API_URL == SANDBOX_URL


def test_explicit_api_url_overrides_the_environment_default(monkeypatch):
    service = _service(
        monkeypatch,
        FLASK_ENV="production",
        ZENODO_API_URL="https://example.test/api/deposit/depositions",
    )
    assert service.ZENODO_API_URL == "https://example.test/api/deposit/depositions"


def test_access_token_is_read_from_the_environment(monkeypatch):
    service = _service(monkeypatch, FLASK_ENV="development", ZENODO_ACCESS_TOKEN="s3cr3t")
    assert service.ZENODO_ACCESS_TOKEN == "s3cr3t"
    assert service.params == {"access_token": "s3cr3t"}
    assert service.headers == {"Content-Type": "application/json"}


@pytest.mark.parametrize("env", [{}, {"ZENODO_ACCESS_TOKEN": ""}, {"ZENODO_ACCESS_TOKEN": "   "}])
def test_missing_or_blank_access_token_omits_the_param(monkeypatch, env):
    service = _service(monkeypatch, **env)
    assert service.ZENODO_ACCESS_TOKEN is None
    assert service.params == {}


@pytest.mark.parametrize("suffix", ["", "/"])
@pytest.mark.parametrize(
    "api_base, depositions_url, record_url",
    [
        ("https://zenodo.org/api", PRODUCTION_URL, "https://zenodo.org/records/42"),
        ("https://sandbox.zenodo.org/api", SANDBOX_URL, "https://sandbox.zenodo.org/records/42"),
        (PRODUCTION_URL, PRODUCTION_URL, "https://zenodo.org/records/42"),
        (
            "http://localhost:5000/fakenodo/api",
            "http://localhost:5000/fakenodo/api",
            "http://localhost:5000/fakenodo/api/records/42",
        ),
        (
            "http://localhost/fakenodo/api",
            "http://localhost/fakenodo/api",
            "http://localhost/fakenodo/api/records/42",
        ),
    ],
)
def test_urls_for_the_configured_backend(monkeypatch, suffix, api_base, depositions_url, record_url):
    service = _service(monkeypatch, ZENODO_API_URL=f"{api_base}{suffix}")

    assert service.ZENODO_API_URL == depositions_url
    assert get_zenodo_record_url(42) == record_url


@pytest.mark.parametrize(
    "api_base, expected_params",
    [
        ("https://zenodo.org/api", {"access_token": ["test-token"]}),
        ("https://sandbox.zenodo.org/api", {"access_token": ["test-token"]}),
        ("http://localhost:5000/fakenodo/api", {}),
    ],
)
def test_token_on_prepared_requests(monkeypatch, api_base, expected_params):
    service = _service(monkeypatch, ZENODO_API_URL=api_base, ZENODO_ACCESS_TOKEN="test-token")

    def check_request(adapter, request, **kwargs):
        assert request.method == "GET"
        assert request.url.split("?", 1)[0] == service.ZENODO_API_URL
        assert parse_qs(urlsplit(request.url).query) == expected_params
        response = requests.Response()
        response.status_code = 200
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", check_request)
    assert service.test_connection()
