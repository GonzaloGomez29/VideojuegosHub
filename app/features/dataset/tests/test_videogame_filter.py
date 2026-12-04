import pytest

from app.features.dataset.videogame_filter import filter_videogames


pytestmark = pytest.mark.unit

VIDEOGAMES = [
    {
        "title": "Orbit Garden",
        "genres": ["Simulation", "Sandbox"],
        "platforms": ["PC", "PS5"],
    },
    {
        "title": "Pixel Circuit",
        "genres": ["Racing"],
        "platforms": ["Android", "iOS"],
    },
    {
        "title": "Quiet Puzzle",
        "genres": ["Puzzle"],
        "platforms": ["PC"],
    },
]


def test_filter_without_criteria_returns_every_videogame():
    result = filter_videogames(VIDEOGAMES)

    assert result == VIDEOGAMES


def test_filter_searches_titles_without_distinguishing_case():
    result = filter_videogames(VIDEOGAMES, query="pIxEl")

    assert [game["title"] for game in result] == ["Pixel Circuit"]


def test_filter_selects_videogames_by_genre():
    result = filter_videogames(VIDEOGAMES, genre="Sandbox")

    assert [game["title"] for game in result] == ["Orbit Garden"]


def test_filter_selects_videogames_by_platform():
    result = filter_videogames(VIDEOGAMES, platform="PC")

    assert [game["title"] for game in result] == [
        "Orbit Garden",
        "Quiet Puzzle",
    ]


def test_filter_combines_query_genre_and_platform():
    result = filter_videogames(
        VIDEOGAMES,
        query="orbit",
        genre="Simulation",
        platform="PS5",
    )

    assert [game["title"] for game in result] == ["Orbit Garden"]


def test_filter_returns_an_empty_list_when_nothing_matches():
    result = filter_videogames(VIDEOGAMES, genre="Horror")

    assert result == []


def test_filter_normalizes_query_whitespace_and_case():
    result = filter_videogames(VIDEOGAMES, query="  ORBIT  ")

    assert result == [VIDEOGAMES[0]]
