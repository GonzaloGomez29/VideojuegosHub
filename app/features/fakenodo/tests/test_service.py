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
