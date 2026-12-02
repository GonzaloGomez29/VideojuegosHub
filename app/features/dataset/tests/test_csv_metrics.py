"""Unit tests for the videogame metrics computed from CSV files."""

from datetime import date
from pathlib import Path

import pytest

from app.features.dataset.csv_metrics import compute_metrics

pytestmark = pytest.mark.unit

EXAMPLES_DIR = Path(__file__).resolve().parents[4] / "docs" / "datasets" / "examples"
HEADER = (
    "title,developer,genres,price,release_date,rating,platforms,saga,has_sequel,"
    "online_multiplayer,local_multiplayer,competitive,crossplay"
)


def _write(tmp_path, name, *rows):
    path = tmp_path / name
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    return path


def test_metrics_of_the_specification_example():
    """Every metric checked by hand against docs/datasets/examples/valid-videogames.csv."""
    assert compute_metrics([EXAMPLES_DIR / "valid-videogames.csv"]) == {
        "number_of_games": 3,
        "number_of_developers": 3,
        "average_rating": 6.17,  # (8.5 + 10 + 0) / 3
        "average_price": 8.5,  # (19.99 + 0 + 5.50) / 3 = 8.4966...
        "min_price": 0.0,
        "max_price": 19.99,
        "number_of_free_games": 1,
        "first_release_date": date(2020, 1, 1),
        "last_release_date": date(2024, 2, 29),
        "genres_distribution": {"Puzzle": 1, "Racing": 1, "Sandbox": 1, "Simulation": 1},
        "platforms_distribution": {"PC": 2, "Android": 1, "PS5": 1, "iOS": 1},
        "number_of_online_multiplayer": 1,
        "number_of_local_multiplayer": 1,
        "number_of_competitive": 1,
        "number_of_crossplay": 1,
        "number_of_sagas": 1,
        "number_of_games_with_sequel": 0,
    }


def test_metrics_aggregate_several_files_and_apply_the_counting_rules(tmp_path):
    first = _write(
        tmp_path,
        "first.csv",
        "Alpha,Studio A,Action;RPG,10,2010-06-01,7,PC;PS4,Saga One,true,true,true,true,true",
        "Beta,  studio a ,Action,0,2015-01-01,9,PC,saga one,,false,false,false,false",
        "",  # blank line: not a game
    )
    second = _write(
        tmp_path,
        "second.csv",
        "Gamma,Studio B,RPG;Action,30,2001-12-31,4.5,Nintendo Switch;PC,Other Saga,false,true,false,true,false",
    )

    metrics = compute_metrics([first, second])

    assert metrics["number_of_games"] == 3  # rows from both files, blank line ignored
    assert metrics["number_of_developers"] == 2  # "Studio A" == "  studio a " (spec rule 6.4)
    assert metrics["number_of_sagas"] == 2  # "Saga One" == "saga one"; empty saga not counted
    assert metrics["number_of_games_with_sequel"] == 1  # empty has_sequel is "unknown", not counted
    assert metrics["average_rating"] == 6.83  # (7 + 9 + 4.5) / 3
    assert (metrics["min_price"], metrics["max_price"], metrics["average_price"]) == (0.0, 30.0, 13.33)
    assert metrics["number_of_free_games"] == 1
    assert (metrics["first_release_date"], metrics["last_release_date"]) == (date(2001, 12, 31), date(2015, 1, 1))
    # A game counts once per genre/platform; most frequent first, ties alphabetically.
    assert list(metrics["genres_distribution"].items()) == [("Action", 3), ("RPG", 2)]
    assert list(metrics["platforms_distribution"].items()) == [("PC", 3), ("Nintendo Switch", 1), ("PS4", 1)]
    assert (
        metrics["number_of_online_multiplayer"],
        metrics["number_of_local_multiplayer"],
        metrics["number_of_competitive"],
        metrics["number_of_crossplay"],
    ) == (2, 1, 2, 1)


def test_unparseable_values_are_skipped_instead_of_failing(tmp_path):
    path = _write(
        tmp_path,
        "messy.csv",
        "Alpha,Studio,Action,abc,not-a-date,NaN,PC,,,true,false,false,false",
        "Beta,Studio,Action,5,2020-01-01,8,PC,,,false,false,false,false",
    )

    metrics = compute_metrics([path])

    assert metrics["number_of_games"] == 2
    assert (metrics["average_price"], metrics["average_rating"]) == (5.0, 8.0)
    assert metrics["first_release_date"] == metrics["last_release_date"] == date(2020, 1, 1)


def test_file_without_games_gives_empty_metrics(tmp_path):
    metrics = compute_metrics([_write(tmp_path, "empty.csv")])

    assert metrics["number_of_games"] == 0
    assert metrics["average_rating"] is None
    assert metrics["min_price"] is None
    assert metrics["first_release_date"] is None
    assert metrics["genres_distribution"] == {}
