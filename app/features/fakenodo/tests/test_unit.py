"""Unit tests for fakenodo: pure logic, no app and no database."""

import pytest

from app.features.fakenodo.models import FakenodoDeposition, build_doi
from app.features.fakenodo.services import FakenodoError

pytestmark = pytest.mark.unit


def test_build_doi_uses_fakenodo_format():
    assert build_doi(42) == "10.5072/fakenodo.42"


def test_is_published_only_when_state_is_done():
    assert FakenodoDeposition(state="done").is_published
    assert not FakenodoDeposition(state="unsubmitted").is_published


def test_fakenodo_error_carries_status_and_message():
    error = FakenodoError(404, "Deposition 1 not found")
    assert error.status == 404
    assert error.message == "Deposition 1 not found"
    assert str(error) == "Deposition 1 not found"
