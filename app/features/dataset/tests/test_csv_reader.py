from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.features.dataset.csv_reader import read_videogames
from app.features.dataset.csv_validator import CSVValidationError

pytestmark = pytest.mark.unit

EXAMPLES_DIR = Path(__file__).resolve().parents[4] / "docs" / "datasets" / "examples"


def test_read_videogames_converts_csv_rows_to_domain_values():
    games = read_videogames([EXAMPLES_DIR / "valid-videogames.csv"])

    assert len(games) == 3
    assert games[0] == {
        "title": "Orbit Garden",
        "developer": "Example Studio",
        "genres": ["Simulation", "Sandbox"],
        "price": Decimal("19.99"),
        "release_date": date(2023, 5, 12),
        "rating": Decimal("8.5"),
        "platforms": ["PC", "PS5"],
        "saga": None,
        "has_sequel": False,
        "online_multiplayer": True,
        "local_multiplayer": False,
        "competitive": False,
        "crossplay": True,
    }


def test_read_videogames_converts_optional_values():
    games = read_videogames([EXAMPLES_DIR / "valid-videogames.csv"])

    pixel_circuit = games[1]

    assert pixel_circuit["saga"] == "Pixel Circuit"
    assert pixel_circuit["has_sequel"] is None
    assert pixel_circuit["price"] == Decimal("0")
    assert pixel_circuit["release_date"] == date(2024, 2, 29)
    assert pixel_circuit["platforms"] == ["Android", "iOS"]


def test_read_videogames_combines_multiple_csv_files():
    path = EXAMPLES_DIR / "valid-videogames.csv"

    games = read_videogames([path, path])

    assert len(games) == 6
    assert [game["title"] for game in games] == [
        "Orbit Garden",
        "Pixel Circuit",
        "Quiet Puzzle",
        "Orbit Garden",
        "Pixel Circuit",
        "Quiet Puzzle",
    ]


def test_read_videogames_rejects_an_invalid_csv():
    with pytest.raises(CSVValidationError) as error:
        read_videogames([EXAMPLES_DIR / "invalid-rating.csv"])

    assert error.value.errors == [
        "Line 2: 'rating' must be between 0 and 10 (got '10.5')"
    ]


def test_read_videogames_reports_an_unreadable_file(tmp_path):
    missing_file = tmp_path / "missing.csv"

    with pytest.raises(CSVValidationError) as error:
        read_videogames([missing_file])

    assert error.value.errors == ["The file could not be read"]
