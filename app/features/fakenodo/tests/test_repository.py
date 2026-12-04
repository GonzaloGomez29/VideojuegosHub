"""Repository-level tests for fakenodo."""

import pytest

from app.features.fakenodo.repositories import FakenodoRepository

pytestmark = pytest.mark.repository


def test_create_and_read_back_deposition(clean_database):
    repository = FakenodoRepository()

    created = repository.create(deposition_metadata={"title": "Repo test"}, files=[])
    fetched = repository.get_by_id(created.id)

    assert fetched is not None
    assert fetched.deposition_metadata == {"title": "Repo test"}
    assert fetched.files == []
    assert fetched.state == "unsubmitted"
    assert fetched.created_at is not None


def test_get_all_is_ordered_by_id(clean_database):
    repository = FakenodoRepository()
    first = repository.create(deposition_metadata={}, files=[])
    second = repository.create(deposition_metadata={}, files=[])

    assert [d.id for d in repository.get_all()] == [first.id, second.id]
