"""HTTP integration tests for the fakenodo API.

Each endpoint is checked against the common contract: status code, returned
fields and error format ``{"status": <code>, "message": "..."}``. The
``test_client`` fixture rebuilds a clean database for every test.
"""

import io
import json

import pytest

pytestmark = pytest.mark.integration

BASE = "/fakenodo/api"
CONTRACT_FIELDS = {"id", "conceptrecid", "doi", "conceptdoi", "state", "metadata", "files", "links"}
METADATA = {
    "title": "Fakenodo test deposition",
    "upload_type": "dataset",
    "description": "Created by the fakenodo test suite",
    "creators": [{"name": "Doe, John"}],
}


def create_deposition(client, metadata=None):
    response = client.post(BASE, json={"metadata": metadata or METADATA})
    assert response.status_code == 201
    return response.get_json()


def upload_file(client, deposition_id, name="games.csv", content=b"title,genre\nGame,RPG\n"):
    return client.post(
        f"{BASE}/{deposition_id}/files",
        data={"name": name, "file": (io.BytesIO(content), name)},
        content_type="multipart/form-data",
    )


def assert_error(response, status):
    assert response.status_code == status
    body = response.get_json()
    assert body["status"] == status
    assert isinstance(body["message"], str) and body["message"]


# --- POST / -----------------------------------------------------------------


def test_create_deposition_returns_201_with_contract_fields(test_client):
    response = test_client.post(BASE, json={"metadata": METADATA})

    assert response.status_code == 201
    body = response.get_json()
    assert CONTRACT_FIELDS <= body.keys()
    assert body["metadata"] == METADATA
    assert body["files"] == []
    assert body["state"] == "unsubmitted"
    assert body["doi"] is None
    assert body["conceptdoi"] is None
    # uvlhub only goes on to upload and publish when conceptrecid is truthy.
    assert body["conceptrecid"] == body["id"]
    assert body["links"]["html"].endswith(f"{BASE}/records/{body['id']}")


@pytest.mark.parametrize("kwargs", [{"json": {}}, {}], ids=["empty-json", "no-body"])
def test_create_deposition_without_metadata_returns_400(test_client, kwargs):
    assert_error(test_client.post(BASE, **kwargs), 400)


@pytest.mark.parametrize(
    "body", [[123], [], "metadata", 42, None], ids=["list", "empty-list", "string", "number", "null"]
)
def test_create_deposition_with_non_object_body_returns_400(test_client, body):
    response = test_client.post(BASE, data=json.dumps(body), content_type="application/json")
    assert_error(response, 400)


# --- GET / ------------------------------------------------------------------


def test_list_depositions_empty(test_client):
    response = test_client.get(BASE)
    assert response.status_code == 200
    assert response.get_json() == []


def test_list_depositions_returns_every_deposition(test_client):
    first = create_deposition(test_client)
    second = create_deposition(test_client)

    response = test_client.get(BASE)

    assert response.status_code == 200
    body = response.get_json()
    assert [d["id"] for d in body] == [first["id"], second["id"]]
    assert all(CONTRACT_FIELDS <= d.keys() for d in body)


# --- GET /<id> --------------------------------------------------------------


def test_get_deposition_returns_200(test_client):
    created = create_deposition(test_client)

    response = test_client.get(f"{BASE}/{created['id']}")

    assert response.status_code == 200
    body = response.get_json()
    assert CONTRACT_FIELDS <= body.keys()
    assert body["id"] == created["id"]
    assert body["metadata"] == METADATA


def test_get_unknown_deposition_returns_404(test_client):
    assert_error(test_client.get(f"{BASE}/9999"), 404)


# --- DELETE /<id> -----------------------------------------------------------


def test_delete_deposition_returns_204_and_removes_it(test_client):
    created = create_deposition(test_client)

    response = test_client.delete(f"{BASE}/{created['id']}")

    assert response.status_code == 204
    assert response.data == b""
    assert_error(test_client.get(f"{BASE}/{created['id']}"), 404)


def test_delete_unknown_deposition_returns_404(test_client):
    assert_error(test_client.delete(f"{BASE}/9999"), 404)


# --- POST /<id>/files -------------------------------------------------------


def test_upload_file_returns_201_with_file_descriptor(test_client):
    created = create_deposition(test_client)
    content = b"title,genre\nGame,RPG\n"

    response = upload_file(test_client, created["id"], name="games.csv", content=content)

    assert response.status_code == 201
    body = response.get_json()
    assert body["filename"] == "games.csv"
    assert body["filesize"] == len(content)
    assert body["id"] and body["checksum"]

    files = test_client.get(f"{BASE}/{created['id']}").get_json()["files"]
    assert [f["filename"] for f in files] == ["games.csv"]


def test_upload_file_to_unknown_deposition_returns_404(test_client):
    assert_error(upload_file(test_client, 9999), 404)


def test_upload_without_file_returns_400(test_client):
    created = create_deposition(test_client)
    response = test_client.post(
        f"{BASE}/{created['id']}/files", data={"name": "games.csv"}, content_type="multipart/form-data"
    )
    assert_error(response, 400)


# --- POST /<id>/actions/publish ---------------------------------------------


def test_publish_returns_202_with_doi(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])

    response = test_client.post(f"{BASE}/{created['id']}/actions/publish")

    assert response.status_code == 202
    body = response.get_json()
    assert CONTRACT_FIELDS <= body.keys()
    assert body["state"] == "done"
    assert body["doi"] == f"10.5072/fakenodo.{created['id']}"
    assert body["conceptdoi"] == f"10.5072/fakenodo.{created['conceptrecid']}"


def test_published_doi_is_returned_by_get(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])
    test_client.post(f"{BASE}/{created['id']}/actions/publish")

    body = test_client.get(f"{BASE}/{created['id']}").get_json()
    assert body["doi"] == f"10.5072/fakenodo.{created['id']}"


def test_publish_with_json_content_type_and_no_body(test_client):
    """uvlhub sends ``Content-Type: application/json`` with an empty body."""
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])

    response = test_client.post(f"{BASE}/{created['id']}/actions/publish", headers={"Content-Type": "application/json"})
    assert response.status_code == 202


def test_publish_without_files_returns_400(test_client):
    created = create_deposition(test_client)

    assert_error(test_client.post(f"{BASE}/{created['id']}/actions/publish"), 400)
    assert test_client.get(f"{BASE}/{created['id']}").get_json()["doi"] is None


def test_publish_unknown_deposition_returns_404(test_client):
    assert_error(test_client.post(f"{BASE}/9999/actions/publish"), 404)


# --- PUT /<id> and POST /<id>/actions/newversion ---------------------------


def test_updating_published_metadata_keeps_the_same_dois(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])
    published = test_client.post(f"{BASE}/{created['id']}/actions/publish").get_json()
    updated_metadata = {**METADATA, "title": "Updated title"}

    response = test_client.put(
        f"{BASE}/{created['id']}",
        json={"metadata": updated_metadata},
    )

    assert response.status_code == 200
    body = response.get_json()
    assert body["metadata"] == updated_metadata
    assert body["doi"] == published["doi"]
    assert body["conceptdoi"] == published["conceptdoi"]

    republished = test_client.post(f"{BASE}/{created['id']}/actions/publish").get_json()
    assert republished["doi"] == published["doi"]
    assert republished["conceptdoi"] == published["conceptdoi"]


def test_uploading_a_file_to_a_published_deposition_returns_400(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])
    test_client.post(f"{BASE}/{created['id']}/actions/publish")

    response = upload_file(test_client, created["id"], name="replacement.csv")

    assert_error(response, 400)


def test_newversion_creates_a_draft_with_the_same_concept(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])
    published = test_client.post(f"{BASE}/{created['id']}/actions/publish").get_json()

    response = test_client.post(f"{BASE}/{created['id']}/actions/newversion")

    assert response.status_code == 201
    draft = response.get_json()
    assert draft["id"] != published["id"]
    assert draft["state"] == "unsubmitted"
    assert draft["doi"] is None
    assert draft["conceptrecid"] == published["conceptrecid"]
    assert draft["conceptdoi"] == published["conceptdoi"]
    assert draft["metadata"] == published["metadata"]
    assert draft["files"] == published["files"]
    assert response.get_json()["links"]["latest_draft"].endswith(f"{BASE}/{draft['id']}")


def test_publishing_newversion_assigns_a_new_doi_and_keeps_conceptdoi(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"])
    published = test_client.post(f"{BASE}/{created['id']}/actions/publish").get_json()
    draft = test_client.post(f"{BASE}/{created['id']}/actions/newversion").get_json()
    replacement = upload_file(
        test_client,
        draft["id"],
        name="replacement.csv",
        content=b"title,genre\nNew Game,Action\n",
    )
    assert replacement.status_code == 201

    response = test_client.post(f"{BASE}/{draft['id']}/actions/publish")

    assert response.status_code == 202
    new_version = response.get_json()
    assert new_version["doi"] != published["doi"]
    assert new_version["doi"] == f"10.5072/fakenodo.{draft['id']}"
    assert new_version["conceptdoi"] == published["conceptdoi"]
    assert [file["filename"] for file in new_version["files"]] == [
        "games.csv",
        "replacement.csv",
    ]


def test_newversion_requires_a_published_deposition(test_client):
    created = create_deposition(test_client)

    assert_error(
        test_client.post(f"{BASE}/{created['id']}/actions/newversion"),
        400,
    )


# --- GET /records/<id> ------------------------------------------------------


def test_record_view_shows_published_deposition(test_client):
    created = create_deposition(test_client)
    upload_file(test_client, created["id"], name="games.csv")
    test_client.post(f"{BASE}/{created['id']}/actions/publish")

    response = test_client.get(f"{BASE}/records/{created['id']}")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert METADATA["title"] in html
    assert f"10.5072/fakenodo.{created['id']}" in html
    assert "games.csv" in html


def test_record_view_of_unknown_deposition_returns_404(test_client):
    assert_error(test_client.get(f"{BASE}/records/9999"), 404)


# --- No token ---------------------------------------------------------------


def test_access_token_is_ignored(test_client):
    """uvlhub sends ``?access_token=...``; fakenodo accepts it and needs none."""
    token = {"access_token": "whatever"}

    created = test_client.post(BASE, json={"metadata": METADATA}, query_string=token)
    assert created.status_code == 201
    deposition_id = created.get_json()["id"]

    assert test_client.get(BASE, query_string=token).status_code == 200
    assert test_client.get(f"{BASE}/{deposition_id}", query_string=token).status_code == 200
    uploaded = test_client.post(
        f"{BASE}/{deposition_id}/files",
        data={"name": "a.csv", "file": (io.BytesIO(b"x"), "a.csv")},
        content_type="multipart/form-data",
        query_string=token,
    )
    assert uploaded.status_code == 201
    published = test_client.post(f"{BASE}/{deposition_id}/actions/publish", query_string=token)
    assert published.status_code == 202
    assert test_client.delete(f"{BASE}/{deposition_id}", query_string=token).status_code == 204
