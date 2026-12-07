"""Service-level tests for fakenodo.

The HTTP contract (status codes, errors, DOIs) is covered by
test_integration.py; these only check what the HTTP layer does not show.
"""

import pytest

from app.features.fakenodo.services import FakenodoError, FakenodoService

pytestmark = pytest.mark.service

METADATA = {"title": "Service test", "upload_type": "dataset"}


@pytest.fixture
def service(clean_database):
    return FakenodoService()


def test_create_sets_conceptrecid_to_own_id(service):
    deposition = service.create_deposition(METADATA)

    assert deposition.id is not None
    assert deposition.conceptrecid == deposition.id
    assert deposition.state == "unsubmitted"
    assert deposition.doi is None


@pytest.mark.parametrize("metadata", [None, "title", ["title"]])
def test_create_rejects_missing_or_invalid_metadata(service, metadata):
    with pytest.raises(FakenodoError) as error:
        service.create_deposition(metadata)
    assert error.value.status == 400


def test_upload_file_stores_descriptor(service):
    deposition = service.create_deposition(METADATA)

    descriptor = service.upload_file(deposition.id, "games.csv", b"abc")

    assert descriptor["filename"] == "games.csv"
    assert descriptor["filesize"] == 3
    assert descriptor["checksum"] == "900150983cd24fb0d6963f7d28e17f72"  # md5("abc")
    assert service.get_deposition(deposition.id).files == [descriptor]


def test_update_metadata_does_not_change_published_identifiers(service):
    deposition = service.create_deposition(METADATA)
    service.upload_file(deposition.id, "games.csv", b"abc")
    published = service.publish(deposition.id)
    doi = published.doi
    conceptdoi = published.conceptdoi

    updated = service.update_metadata(deposition.id, {"title": "Updated"})

    assert updated.deposition_metadata == {"title": "Updated"}
    assert updated.doi == doi
    assert updated.conceptdoi == conceptdoi


def test_published_deposition_rejects_file_changes(service):
    deposition = service.create_deposition(METADATA)
    service.upload_file(deposition.id, "games.csv", b"abc")
    service.publish(deposition.id)

    with pytest.raises(FakenodoError) as error:
        service.upload_file(deposition.id, "replacement.csv", b"new")

    assert error.value.status == 400


def test_new_version_copies_content_and_preserves_concept(service):
    deposition = service.create_deposition(METADATA)
    service.upload_file(deposition.id, "games.csv", b"abc")
    published = service.publish(deposition.id)

    draft = service.create_new_version(deposition.id)

    assert draft.id != published.id
    assert draft.state == "unsubmitted"
    assert draft.doi is None
    assert draft.conceptrecid == published.conceptrecid
    assert draft.conceptdoi == published.conceptdoi
    assert draft.deposition_metadata == published.deposition_metadata
    assert draft.files == published.files


def test_published_new_version_gets_its_own_doi(service):
    deposition = service.create_deposition(METADATA)
    service.upload_file(deposition.id, "games.csv", b"abc")
    published = service.publish(deposition.id)
    draft = service.create_new_version(deposition.id)

    new_version = service.publish(draft.id)

    assert new_version.doi != published.doi
    assert new_version.conceptdoi == published.conceptdoi
