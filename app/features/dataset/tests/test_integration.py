"""HTTP integration tests for dataset via the Flask test client.

Covers the HTML routes (list / DOI landing page / unsynchronized view / temp
file endpoints) as well as the ``/api/v1/datasets`` REST resource.
"""

import hashlib
import io
import os
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from threading import Thread

import pytest
import requests
from bs4 import BeautifulSoup
from werkzeug.serving import make_server

from app.features.auth.repositories import UserRepository
from app.features.dataset.models import DataSet, PublicationType
from app.features.dataset.repositories import DataSetRepository, DOIMappingRepository, DSMetaDataRepository
from app.features.hubfile.repositories import HubfileRepository
from app.features.hubfile.services import HubfileService

pytestmark = pytest.mark.integration
CSV_EXAMPLE = Path(__file__).resolve().parents[4] / "docs" / "datasets" / "examples" / "valid-videogames.csv"


def _signup(test_client, email="owner@example.com", password="ownerpass"):
    """Register a user through the auth blueprint; the response leaves them logged in."""
    response = test_client.post(
        "/signup/",
        data={"email": email, "password": password, "name": "Olivia", "surname": "Owner"},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)
    with test_client.application.app_context():
        return UserRepository().get_by_email(email).id


def _make_dataset(user_id, title="Sample dataset", doi=None, tags="tag1,tag2"):
    meta = DSMetaDataRepository().create(
        title=title,
        description=f"Description for {title}",
        publication_type=PublicationType.DATA_MANAGEMENT_PLAN,
        dataset_doi=doi,
        deposition_id=7,
        tags=tags,
    )
    return DataSetRepository().create(
        user_id=user_id,
        ds_meta_data_id=meta.id,
        created_at=datetime.now(timezone.utc),
    )


def _attach_file(dataset, name="games.csv", size=2048):
    return HubfileRepository().create(
        name=name,
        checksum="deadbeef",
        size=size,
        dataset_id=dataset.id,
    )


def test_upload_page_redirects_anonymous_visitors_to_login(test_client):
    response = test_client.get("/dataset/upload", follow_redirects=False)

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_list_dataset_shows_only_the_logged_in_users_datasets(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        stranger = UserRepository().create(email="stranger@example.com", password="pass")
        _make_dataset(user_id, title="My published dataset", doi="10.1234/mine")
        _make_dataset(user_id, title="My local dataset")
        _make_dataset(stranger.id, title="Somebody elses dataset", doi="10.1234/theirs")

    response = test_client.get("/dataset/list")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "My published dataset" in body
    assert "My local dataset" in body
    assert "Somebody elses dataset" not in body


def test_unsynchronized_dataset_page_renders_for_its_owner(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        dataset_id = _make_dataset(user_id, title="Work in progress").id

    response = test_client.get(f"/dataset/unsynchronized/{dataset_id}/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Work in progress" in body
    assert "Data Management Plan" in body


def test_unsynchronized_dataset_page_404s_once_the_dataset_has_a_doi(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        dataset_id = _make_dataset(user_id, title="Published", doi="10.1234/published").id

    assert test_client.get(f"/dataset/unsynchronized/{dataset_id}/").status_code == 404


def test_doi_landing_page_renders_the_dataset_and_sets_a_view_cookie(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        _make_dataset(user_id, title="Findable dataset", doi="10.1234/findable")

    response = test_client.get("/doi/10.1234/findable/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Findable dataset" in body
    assert "view_cookie" in response.headers.get("Set-Cookie", "")


def test_doi_landing_page_passes_search_filters_to_dataset_service(
    test_client,
    monkeypatch,
):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        _make_dataset(
            user_id,
            title="Searchable dataset",
            doi="10.1234/searchable",
        )

    received = {}

    def fake_get_videogames(dataset, query="", genre="", platform=""):
        received.update(
            {
                "dataset": dataset,
                "query": query,
                "genre": genre,
                "platform": platform,
            }
        )
        return []

    monkeypatch.setattr(
        "app.features.dataset.routes.dataset_service.get_videogames",
        fake_get_videogames,
    )

    response = test_client.get("/doi/10.1234/searchable/" "?query=orbit&genre=Simulation&platform=PC")

    assert response.status_code == 200
    assert received["dataset"].ds_meta_data.title == "Searchable dataset"
    assert received["query"] == "orbit"
    assert received["genre"] == "Simulation"
    assert received["platform"] == "PC"


def test_doi_landing_page_displays_videogame_filters_and_results(
    test_client,
    monkeypatch,
):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        _make_dataset(
            user_id,
            title="Video games dataset",
            doi="10.1234/videogames",
        )

    videogames = [
        {
            "title": "Orbit Garden",
            "developer": "Example Studio",
            "genres": ["Simulation", "Sandbox"],
            "price": Decimal("19.99"),
            "release_date": date(2023, 5, 12),
            "rating": Decimal("8.5"),
            "platforms": ["PC", "PS5"],
        }
    ]

    monkeypatch.setattr(
        "app.features.dataset.routes.dataset_service.get_videogames",
        lambda dataset, query="", genre="", platform="": videogames,
    )

    response = test_client.get("/doi/10.1234/videogames/" "?query=orbit&genre=Simulation&platform=PC")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'id="videogame-filters"' in body
    assert 'name="query"' in body
    assert 'value="orbit"' in body
    assert 'name="genre"' in body
    assert 'name="platform"' in body
    assert 'id="videogame-results"' in body
    assert "Orbit Garden" in body
    assert "Example Studio" in body
    assert "Simulation" in body
    assert "PC" in body
    assert "19.99" in body
    assert "8.5" in body


def test_unsynchronized_dataset_page_passes_search_filters_to_service(
    test_client,
    monkeypatch,
):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        dataset_id = _make_dataset(
            user_id,
            title="Local searchable dataset",
        ).id

    received = {}

    def fake_get_videogames(dataset, query="", genre="", platform=""):
        received.update(
            {
                "dataset": dataset,
                "query": query,
                "genre": genre,
                "platform": platform,
            }
        )
        return []

    monkeypatch.setattr(
        "app.features.dataset.routes.dataset_service.get_videogames",
        fake_get_videogames,
    )

    response = test_client.get(f"/dataset/unsynchronized/{dataset_id}/" "?query=pixel&genre=Arcade&platform=Android")

    assert response.status_code == 200
    body = response.get_data(as_text=True)

    assert 'value="Simulation"' in body
    assert 'value="PC"' in body
    assert received["dataset"].id == dataset_id
    assert received["query"] == "pixel"
    assert received["genre"] == "Arcade"
    assert received["platform"] == "Android"


def test_doi_landing_page_renders_a_dataset_without_tags(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        _make_dataset(user_id, title="Untagged dataset", doi="10.1234/untagged", tags=None)

    response = test_client.get("/doi/10.1234/untagged/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Untagged dataset" in body


def test_doi_landing_page_redirects_a_superseded_doi(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        _make_dataset(user_id, title="Findable dataset", doi="10.5678/new")
        DOIMappingRepository().create(dataset_doi_old="10.1234/old", dataset_doi_new="10.5678/new")

    response = test_client.get("/doi/10.1234/old/", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/doi/10.5678/new/")


def test_doi_landing_page_404s_for_an_unknown_doi(test_client):
    assert test_client.get("/doi/10.1234/does-not-exist/").status_code == 404


def test_upload_dataset_rejects_a_form_that_fails_validation(test_client):
    _signup(test_client)

    response = test_client.post("/dataset/upload", data={"title": "", "desc": ""})

    assert response.status_code == 400
    errors = response.get_json()["message"]
    assert "title" in errors
    assert "desc" in errors


def test_temp_file_upload_rejects_anything_that_is_not_csv(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _signup(test_client)

    response = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(b"not a model"), "notes.txt")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["message"] == "No valid CSV file"


def test_temp_file_upload_rejects_csv_that_breaks_the_contract(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _signup(test_client)
    content = (CSV_EXAMPLE.parent / "invalid-rating.csv").read_bytes()

    response = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    payload = response.get_json()
    assert payload["message"] == "Invalid CSV file"
    assert "filename" not in payload
    assert payload["errors"] == ["Line 2: 'rating' must be between 0 and 10 (got '10.5')"]
    with test_client.application.app_context():
        user = UserRepository().get_by_email("owner@example.com")
        assert not (Path(user.temp_folder()) / "games.csv").exists()


def test_temp_file_upload_requires_a_file(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _signup(test_client)

    response = test_client.post("/dataset/file/upload", data={})

    assert response.status_code == 400
    assert response.get_json()["message"] == "No valid CSV file"


def test_temp_csv_file_can_be_uploaded_and_then_deleted(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _signup(test_client)
    content = CSV_EXAMPLE.read_bytes()

    upload = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "../../game data.csv")},
        content_type="multipart/form-data",
    )
    assert upload.status_code == 200
    filename = upload.get_json()["filename"]
    assert filename == "game_data.csv"

    with test_client.application.app_context():
        user = UserRepository().get_by_email("owner@example.com")
        temp_path = Path(user.temp_folder()) / filename
        assert temp_path.read_bytes() == content

    deleted = test_client.post("/dataset/file/delete", json={"file": filename})
    assert deleted.status_code == 200
    assert deleted.get_json()["message"] == "File deleted successfully"

    # The file is gone, so a second delete reports it as missing.
    missing = test_client.post("/dataset/file/delete", json={"file": filename})
    assert missing.status_code == 404
    assert missing.get_json()["error"] == "Error: File not found"


def test_temp_file_delete_rejects_paths(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _signup(test_client)

    response = test_client.post("/dataset/file/delete", json={"file": "../outside.csv"})

    assert response.status_code == 400
    assert response.get_json()["error"] == "Error: invalid filename"


def test_create_dataset_stores_and_associates_uploaded_csv(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    content = CSV_EXAMPLE.read_bytes()
    first_upload = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )
    assert first_upload.status_code == 200
    collision = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )
    assert collision.status_code == 200
    assert collision.get_json()["filename"] == "games_1.csv"
    deleted_collision = test_client.post("/dataset/file/delete", json={"file": "games_1.csv"})
    assert deleted_collision.status_code == 200

    uploaded = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 200
    filename = uploaded.get_json()["filename"]
    assert filename == "games_1.csv"
    zenodo_uploads = []
    monkeypatch.setattr(
        "app.features.zenodo.services.ZenodoService.create_new_deposition",
        lambda self, dataset: {"conceptrecid": "concept-1", "id": 41},
    )
    monkeypatch.setattr(
        "app.features.zenodo.services.ZenodoService.upload_hubfile",
        lambda self, dataset, deposition_id, hubfile, user=None: zenodo_uploads.append(
            (deposition_id, hubfile.name, user.id)
        ),
    )
    monkeypatch.setattr("app.features.zenodo.services.ZenodoService.publish_deposition", lambda self, id: {})
    monkeypatch.setattr(
        "app.features.zenodo.services.ZenodoService.get_doi",
        lambda self, id: "10.5281/zenodo.41",
    )

    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Video games dataset",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": filename,
        },
    )

    assert response.status_code == 200
    with test_client.application.app_context():
        dataset = DataSet.query.filter_by(user_id=owner_id).one()
        assert len(dataset.hubfiles) == 1
        hubfile = dataset.hubfiles[0]
        assert hubfile.name == "games_1.csv"
        assert hubfile.dataset_id == dataset.id
        assert hubfile.feature_model_id is None
        assert hubfile.size == len(content)
        assert hubfile.checksum == hashlib.md5(content).hexdigest()
        final_path = tmp_path / "uploads" / f"user_{owner_id}" / f"dataset_{dataset.id}" / filename
        assert final_path.read_bytes() == content
        assert dataset.files() == [hubfile]
        assert Path(HubfileService().get_path_by_hubfile(hubfile)) == final_path
        assert zenodo_uploads == [(41, "games_1.csv", owner_id)]
        assert dataset.ds_meta_data.dataset_doi == "10.5281/zenodo.41"
        user = UserRepository().get_by_email("owner@example.com")
        assert not Path(user.temp_folder()).exists()


def test_upload_publishes_to_fakenodo_and_links_to_its_record(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    monkeypatch.delenv("ZENODO_ACCESS_TOKEN", raising=False)
    owner_id = _signup(test_client)
    csv_contents = CSV_EXAMPLE.read_bytes()
    upload = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(csv_contents), CSV_EXAMPLE.name)},
        content_type="multipart/form-data",
    )
    assert upload.status_code == 200

    server = make_server("127.0.0.1", 0, test_client.application, threaded=True)
    server_thread = Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        origin = f"http://127.0.0.1:{server.server_port}"
        api_base = f"{origin}/fakenodo/api"
        monkeypatch.setenv("ZENODO_API_URL", f"{api_base}/")
        assert test_client.get("/zenodo/test").get_json() == {"success": True, "messages": []}
        assert requests.get(api_base, timeout=5).json() == []

        title = "Video games published to Fakenodo"
        response = test_client.post(
            "/dataset/upload",
            data={
                "title": title,
                "desc": "A CSV published through the Zenodo client",
                "publication_type": "none",
                "files-0": upload.get_json()["filename"],
            },
        )
        assert response.status_code == 200
        assert response.get_json() == {"message": "Everything works!"}

        with test_client.application.app_context():
            dataset = DataSet.query.filter_by(user_id=owner_id).one()
            deposition_id = dataset.ds_meta_data.deposition_id
            doi = dataset.ds_meta_data.dataset_doi

        deposition = requests.get(f"{api_base}/{deposition_id}", timeout=5)
        assert deposition.status_code == 200
        record = deposition.json()
        assert record["submitted"] is True
        assert record["metadata"]["title"] == title
        assert doi == record["doi"] == f"10.5072/fakenodo.{deposition_id}"
        (uploaded_file,) = record["files"]
        assert uploaded_file["filename"] == CSV_EXAMPLE.name
        assert uploaded_file["filesize"] == len(csv_contents)
        assert uploaded_file["checksum"] == hashlib.md5(csv_contents).hexdigest()

        page_path = f"/doi/{doi}/"
        page = requests.get(f"{origin}{page_path}", timeout=5)
        assert page.status_code == 200
        record_url = f"{api_base}/records/{deposition_id}"
        link = BeautifulSoup(page.text, "html.parser").find("a", href=record_url)
        assert link is not None
        assert link.get_text(strip=True) == record_url
        record_page = requests.get(link["href"], timeout=5)
        assert record_page.status_code == 200
        assert title in record_page.text
        assert doi in record_page.text

        monkeypatch.setenv("ZENODO_API_URL", "http://web:5000/fakenodo/api")
        proxied_page = test_client.get(page_path, base_url="http://localhost")
        assert proxied_page.status_code == 200
        public_url = f"http://localhost/fakenodo/api/records/{deposition_id}"
        assert BeautifulSoup(proxied_page.text, "html.parser").find("a", href=public_url) is not None
    finally:
        server.shutdown()
        server_thread.join()
        server.server_close()


def test_created_dataset_stores_and_shows_its_videogame_metrics(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    monkeypatch.setattr("app.features.zenodo.services.ZenodoService.create_new_deposition", lambda self, dataset: {})
    filename = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(CSV_EXAMPLE.read_bytes()), "games.csv")},
        content_type="multipart/form-data",
    ).get_json()["filename"]

    response = test_client.post(
        "/dataset/upload",
        data={"title": "Metrics", "desc": "Metrics dataset", "publication_type": "none", "files-0": filename},
    )
    assert response.status_code == 200

    # Values of docs/datasets/examples/valid-videogames.csv (checked by hand in test_csv_metrics.py).
    expected = {
        "number_of_games": 3,
        "number_of_developers": 3,
        "average_rating": 6.17,
        "average_price": 8.5,
        "min_price": 0.0,
        "max_price": 19.99,
        "number_of_free_games": 1,
        "first_release_date": "2020-01-01",
        "last_release_date": "2024-02-29",
        "genres_distribution": {"Puzzle": 1, "Racing": 1, "Sandbox": 1, "Simulation": 1},
        "platforms_distribution": {"PC": 2, "Android": 1, "PS5": 1, "iOS": 1},
        "number_of_online_multiplayer": 1,
        "number_of_local_multiplayer": 1,
        "number_of_competitive": 1,
        "number_of_crossplay": 1,
        "number_of_sagas": 1,
        "number_of_games_with_sequel": 0,
    }
    with test_client.application.app_context():
        dataset = DataSet.query.filter_by(user_id=owner_id).one()
        dataset_id = dataset.id
        file_id = dataset.hubfiles[0].id
        assert dataset.get_metrics() == expected

    assert test_client.get(f"/api/v1/datasets/{dataset_id}").get_json()["metrics"] == expected

    page = test_client.get(f"/dataset/unsynchronized/{dataset_id}/").get_data(as_text=True)
    assert "Video game metrics" in page
    assert "6.17" in page
    assert "from 0.00 to 19.99" in page
    assert "2020-01-01 to 2024-02-29" in page
    assert "PC (2)" in page

    assert "UVL models" not in page
    assert "games.csv" in page
    assert f"/file/download/{file_id}" in page
    assert "Syntax check" not in page


def test_dataset_page_omits_uvl_specific_file_actions(
    test_client,
    monkeypatch,
):
    user_id = _signup(test_client)

    with test_client.application.app_context():
        dataset = _make_dataset(
            user_id,
            title="Legacy dataset",
            doi="10.1234/legacy",
        )
        file_id = _attach_file(dataset).id

    monkeypatch.setattr(
        "app.features.dataset.routes.dataset_service.get_videogames",
        lambda dataset, query="", genre="", platform="": [],
    )
    response = test_client.get("/doi/10.1234/legacy/")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert f"/file/download/{file_id}" in page
    assert "Syntax check" not in page
    assert "Glencoe" not in page
    assert "DIMACS" not in page
    assert "SPLOT" not in page
    assert "/flamapy/check_uvl/" not in page
    assert "/flamapy/to_glencoe/" not in page
    assert "/flamapy/to_cnf/" not in page
    assert "/flamapy/to_splot/" not in page


def test_create_dataset_rejects_missing_csv(test_client):
    _signup(test_client)

    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Video games dataset",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
        },
    )

    assert response.status_code == 400
    assert "files" in response.get_json()["message"]


def test_create_dataset_rejects_a_tampered_file_path(test_client):
    owner_id = _signup(test_client)

    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Invalid path dataset",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": "../../outside.csv",
        },
    )

    assert response.status_code == 400
    with test_client.application.app_context():
        assert DataSet.query.filter_by(user_id=owner_id).count() == 0


def test_create_dataset_rejects_a_temp_csv_that_breaks_the_contract(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    with test_client.application.app_context():
        temp_folder = Path(UserRepository().get_by_email("owner@example.com").temp_folder())
    temp_folder.mkdir(parents=True, exist_ok=True)
    (temp_folder / "games.csv").write_bytes((CSV_EXAMPLE.parent / "invalid-crossplay.csv").read_bytes())

    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Invalid dataset",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": "games.csv",
        },
    )

    assert response.status_code == 400
    assert response.get_json() == {
        "message": "Invalid CSV file",
        "errors": ["games.csv: Line 2: 'crossplay' can only be 'true' when 'online_multiplayer' is 'true'"],
    }
    with test_client.application.app_context():
        assert DataSet.query.filter_by(user_id=owner_id).count() == 0
    assert not (tmp_path / "uploads" / f"user_{owner_id}").exists()


def test_create_dataset_rolls_back_when_final_storage_fails(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    filename = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(CSV_EXAMPLE.read_bytes()), "games.csv")},
        content_type="multipart/form-data",
    ).get_json()["filename"]

    def fail_replace(_source, _destination):
        raise OSError("disk unavailable")

    monkeypatch.setattr("app.features.dataset.services.os.replace", fail_replace)
    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Failed dataset",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": filename,
        },
    )

    assert response.status_code == 500
    assert response.get_json()["message"] == "Could not store dataset files"
    with test_client.application.app_context():
        assert DataSet.query.filter_by(user_id=owner_id).count() == 0
        user = UserRepository().get_by_email("owner@example.com")
        assert (Path(user.temp_folder()) / filename).exists()
        user_uploads = tmp_path / "uploads" / f"user_{owner_id}"
        assert not user_uploads.exists() or not list(user_uploads.iterdir())


def test_create_dataset_cleans_published_files_when_a_later_file_fails(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    content = CSV_EXAMPLE.read_bytes()
    filenames = []
    for name in ("games.csv", "sales.csv"):
        response = test_client.post(
            "/dataset/file/upload",
            data={"file": (io.BytesIO(content), name)},
            content_type="multipart/form-data",
        )
        assert response.status_code == 200
        filenames.append(response.get_json()["filename"])

    real_replace = os.replace
    replace_count = 0

    def fail_second_replace(source, destination):
        nonlocal replace_count
        replace_count += 1
        if replace_count == 2:
            raise OSError("second publish failed")
        return real_replace(source, destination)

    monkeypatch.setattr("app.features.dataset.services.os.replace", fail_second_replace)
    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Failed after one file",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": filenames[0],
            "files-1": filenames[1],
        },
    )

    assert response.status_code == 500
    with test_client.application.app_context():
        assert DataSet.query.filter_by(user_id=owner_id).count() == 0
        user = UserRepository().get_by_email("owner@example.com")
        assert all((Path(user.temp_folder()) / filename).exists() for filename in filenames)
        user_uploads = tmp_path / "uploads" / f"user_{owner_id}"
        assert not user_uploads.exists() or not list(user_uploads.iterdir())


def test_create_dataset_cleans_partially_written_staging_file(test_client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    content = CSV_EXAMPLE.read_bytes()
    upload = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )
    filename = upload.get_json()["filename"]

    def write_partial_then_fail(source, destination, length=16 * 1024):
        destination.write(source.read(8))
        raise OSError("partial staging write")

    monkeypatch.setattr("app.features.dataset.services.shutil.copyfileobj", write_partial_then_fail)
    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Failed partial staging",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": filename,
        },
    )

    assert response.status_code == 500
    with test_client.application.app_context():
        assert DataSet.query.filter_by(user_id=owner_id).count() == 0
        user = UserRepository().get_by_email("owner@example.com")
        assert (Path(user.temp_folder()) / filename).read_bytes() == content
        user_uploads = tmp_path / "uploads" / f"user_{owner_id}"
        assert not user_uploads.exists() or not list(user_uploads.iterdir())


def test_create_dataset_keeps_temp_file_when_database_commit_fails(test_client, monkeypatch, tmp_path):
    from sqlalchemy.orm.scoping import scoped_session

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    content = CSV_EXAMPLE.read_bytes()
    upload = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )
    filename = upload.get_json()["filename"]

    def fail_commit(_session):
        raise RuntimeError("database commit failed")

    monkeypatch.setattr(scoped_session, "commit", fail_commit)
    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Failed database commit",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": filename,
        },
    )

    assert response.status_code == 500
    with test_client.application.app_context():
        assert DataSet.query.filter_by(user_id=owner_id).count() == 0
        user = UserRepository().get_by_email("owner@example.com")
        assert (Path(user.temp_folder()) / filename).read_bytes() == content
        user_uploads = tmp_path / "uploads" / f"user_{owner_id}"
        assert not user_uploads.exists() or not list(user_uploads.iterdir())


def test_create_dataset_keeps_files_when_commit_succeeds_but_raises(test_client, monkeypatch, tmp_path):
    from sqlalchemy.orm.scoping import scoped_session

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKING_DIR", str(tmp_path))
    owner_id = _signup(test_client)
    content = CSV_EXAMPLE.read_bytes()
    upload = test_client.post(
        "/dataset/file/upload",
        data={"file": (io.BytesIO(content), "games.csv")},
        content_type="multipart/form-data",
    )
    filename = upload.get_json()["filename"]
    real_commit = scoped_session.commit
    failed_once = False

    def commit_then_raise(session):
        nonlocal failed_once
        real_commit(session)
        if not failed_once:
            failed_once = True
            raise RuntimeError("commit acknowledgement failed")

    monkeypatch.setattr(scoped_session, "commit", commit_then_raise)
    monkeypatch.setattr("app.features.zenodo.services.ZenodoService.create_new_deposition", lambda self, dataset: {})
    response = test_client.post(
        "/dataset/upload",
        data={
            "title": "Committed despite error",
            "desc": "Synthetic video games dataset",
            "publication_type": "none",
            "files-0": filename,
        },
    )

    assert response.status_code == 200
    with test_client.application.app_context():
        dataset = DataSet.query.filter_by(user_id=owner_id).one()
        hubfile = dataset.hubfiles[0]
        final_path = tmp_path / "uploads" / f"user_{owner_id}" / f"dataset_{dataset.id}" / filename
        assert hubfile.dataset_id == dataset.id
        assert final_path.read_bytes() == content
        user = UserRepository().get_by_email("owner@example.com")
        assert not Path(user.temp_folder()).exists()


def test_temp_file_delete_redirects_anonymous_visitors_to_login(test_client):
    response = test_client.post("/dataset/file/delete", json={"file": "games.csv"}, follow_redirects=False)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_api_lists_every_dataset_with_its_files(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        first = _make_dataset(user_id, title="First dataset", doi="10.1234/first")
        file_id = _attach_file(first, name="games.csv", size=2048).id
        _make_dataset(user_id, title="Second dataset")
    response = test_client.get("/api/v1/datasets/")
    payload = response.get_json()

    assert response.status_code == 200
    assert {item["name"] for item in payload["items"]} == {"First dataset", "Second dataset"}

    published = next(item for item in payload["items"] if item["name"] == "First dataset")
    assert published["doi"].endswith("/doi/10.1234/first")
    assert published["files"] == [{"file_id": file_id, "file_name": "games.csv", "size": "2.0 KB"}]
    assert "created" in published


def test_api_returns_a_single_dataset_or_404(test_client):
    user_id = _signup(test_client)
    with test_client.application.app_context():
        dataset_id = _make_dataset(user_id, title="Only dataset", doi="10.1234/only").id

    found = test_client.get(f"/api/v1/datasets/{dataset_id}")
    assert found.status_code == 200
    assert found.get_json()["dataset_id"] == dataset_id
    assert found.get_json()["name"] == "Only dataset"
    assert found.get_json()["files"] == []

    missing = test_client.get(f"/api/v1/datasets/{dataset_id + 999}")
    assert missing.status_code == 404
    assert missing.get_json()["message"] == "DataSet not found"
