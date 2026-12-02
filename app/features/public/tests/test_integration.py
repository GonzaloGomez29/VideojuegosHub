"""HTTP integration tests for public via the Flask test client."""

import pytest

from app import db
from app.features.auth.models import User
from app.features.dataset.models import (
    DataSet,
    DSDownloadRecord,
    DSMetaData,
    DSMetrics,
    DSViewRecord,
    PublicationType,
)
from app.features.featuremodel.models import FeatureModel
from app.features.hubfile.models import Hubfile, HubfileDownloadRecord, HubfileViewRecord

pytestmark = pytest.mark.integration


def _seed_landing_page_data():
    """Populate the DB with deliberately distinct counts per statistic.

    2 synchronized datasets, 1 draft, 3 files (1 UVL + 2 CSV), 4 dataset views,
    5 file views, 6 dataset downloads, 7 file downloads,
    and 8 + 9 = 17 video games in the synchronized datasets (the draft's 100 are not counted).
    """
    user = User(email="owner@example.com", password="ownerpass")
    db.session.add(user)
    db.session.commit()

    datasets = []
    for title, doi, games in [
        ("Alpha models", "10.1234/alpha", 8),
        ("Beta models", "10.1234/beta", 9),
        ("Draft models", None, 100),
    ]:
        meta = DSMetaData(
            title=title,
            description=f"Description of {title}",
            publication_type=PublicationType.JOURNAL_ARTICLE,
            dataset_doi=doi,
            tags="uvl,test",
            ds_metrics=DSMetrics(number_of_games=games),
        )
        db.session.add(meta)
        db.session.commit()
        dataset = DataSet(user_id=user.id, ds_meta_data_id=meta.id)
        db.session.add(dataset)
        db.session.commit()
        datasets.append(dataset)

    alpha = datasets[0]
    for _ in range(3):
        db.session.add(FeatureModel(data_set_id=alpha.id))
    db.session.commit()

    hubfile = Hubfile(
        name="model.uvl",
        checksum="abc123",
        size=1024,
        feature_model_id=FeatureModel.query.first().id,
    )
    db.session.add(hubfile)
    db.session.add_all(
        [Hubfile(name=f"games{i}.csv", checksum="def456", size=512, dataset_id=datasets[1].id) for i in range(2)]
    )
    db.session.commit()

    db.session.add_all([DSViewRecord(dataset_id=alpha.id, view_cookie=f"dsv-{i}") for i in range(4)])
    db.session.add_all([HubfileViewRecord(file_id=hubfile.id, view_cookie=f"fmv-{i}") for i in range(5)])
    db.session.add_all([DSDownloadRecord(dataset_id=alpha.id, download_cookie=f"dsd-{i}") for i in range(6)])
    db.session.add_all([HubfileDownloadRecord(file_id=hubfile.id, download_cookie=f"fmd-{i}") for i in range(7)])
    db.session.commit()


def test_index_renders_on_an_empty_database(test_app, test_client):
    """A fresh install must not blow up on the landing page."""
    response = test_client.get("/")
    assert response.status_code == 200

    html = response.get_data(as_text=True)
    assert "Hub statistics" in html
    assert "0 datasets" in html
    assert "0 video games" in html
    assert "0 files" in html
    assert "0 datasets viewed" in html
    assert "0 files viewed" in html
    assert "0 datasets downloaded" in html
    assert "0 files downloaded" in html


def test_index_shows_the_hub_statistics(test_app, test_client):
    with test_app.app_context():
        _seed_landing_page_data()

    html = test_client.get("/").get_data(as_text=True)

    assert "2 datasets" in html
    assert "17 video games" in html
    assert "3 files" in html
    assert "4 datasets viewed" in html
    assert "5 files viewed" in html
    assert "6 datasets downloaded" in html
    assert "7 files downloaded" in html


def test_index_lists_only_synchronized_datasets(test_app, test_client):
    with test_app.app_context():
        _seed_landing_page_data()

    html = test_client.get("/").get_data(as_text=True)

    assert "Alpha models" in html
    assert "Beta models" in html
    # A dataset without a DOI is not published to the landing page.
    assert "Draft models" not in html
    # Newest synchronized dataset first.
    assert html.index("Beta models") < html.index("Alpha models")


def test_index_renders_a_synchronized_dataset_without_tags(test_app, test_client):
    """A synchronized dataset whose metadata has NULL tags must not break the landing page."""
    with test_app.app_context():
        user = User(email="tagless@example.com", password="ownerpass")
        db.session.add(user)
        db.session.commit()

        meta = DSMetaData(
            title="Tagless models",
            description="A synchronized dataset without tags",
            publication_type=PublicationType.NONE,
            dataset_doi="10.1234/tagless",
            tags=None,
        )
        db.session.add(meta)
        db.session.commit()

        db.session.add(DataSet(user_id=user.id, ds_meta_data_id=meta.id))
        db.session.commit()

    response = test_client.get("/")
    assert response.status_code == 200
    assert "Tagless models" in response.get_data(as_text=True)


def test_index_is_available_to_anonymous_visitors(test_client):
    response = test_client.get("/", follow_redirects=False)
    assert response.status_code == 200
    assert "Sign up" in response.get_data(as_text=True)
