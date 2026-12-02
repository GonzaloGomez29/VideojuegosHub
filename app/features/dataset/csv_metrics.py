import csv
from collections import Counter
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")


def _decimal(value):
    try:
        number = Decimal(value.strip())
    except (InvalidOperation, AttributeError):
        return None
    return number if number.is_finite() else None


def _date(value):
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        return None


def _items(value):
    return [item.strip() for item in (value or "").split(";") if item.strip()]


def _key(value):
    """Normalise free text the same way the duplicate rule of the spec does."""
    return (value or "").strip().casefold()


def _rounded(value):
    return float(value.quantize(CENT, rounding=ROUND_HALF_UP)) if value is not None else None


def _average(values):
    return _rounded(sum(values) / len(values)) if values else None


def _distribution(counter):
    """Most frequent first; ties in alphabetical order so the result is deterministic."""
    return dict(sorted(counter.items(), key=lambda item: (-item[1], item[0])))


def _read_records(paths):
    for path in paths:
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as file:
            for record in csv.DictReader(file):
                if any((value or "").strip() for value in record.values()):
                    yield record


def compute_metrics(paths) -> dict:
    games = 0
    developers, sagas = set(), set()
    ratings, prices, release_dates = [], [], []
    genres, platforms = Counter(), Counter()
    flags = Counter()

    for record in _read_records(paths):
        games += 1
        if _key(record.get("developer")):
            developers.add(_key(record.get("developer")))
        if _key(record.get("saga")):
            sagas.add(_key(record.get("saga")))

        rating = _decimal(record.get("rating"))
        if rating is not None:
            ratings.append(rating)
        price = _decimal(record.get("price"))
        if price is not None:
            prices.append(price)
        release_date = _date(record.get("release_date"))
        if release_date is not None:
            release_dates.append(release_date)

        genres.update(set(_items(record.get("genres"))))
        platforms.update(set(_items(record.get("platforms"))))

        for column in ("online_multiplayer", "local_multiplayer", "competitive", "crossplay", "has_sequel"):
            if (record.get(column) or "").strip() == "true":
                flags[column] += 1

    return {
        "number_of_games": games,
        "number_of_developers": len(developers),
        "average_rating": _average(ratings),
        "average_price": _average(prices),
        "min_price": _rounded(min(prices)) if prices else None,
        "max_price": _rounded(max(prices)) if prices else None,
        "number_of_free_games": sum(1 for price in prices if price == 0),
        "first_release_date": min(release_dates) if release_dates else None,
        "last_release_date": max(release_dates) if release_dates else None,
        "genres_distribution": _distribution(genres),
        "platforms_distribution": _distribution(platforms),
        "number_of_online_multiplayer": flags["online_multiplayer"],
        "number_of_local_multiplayer": flags["local_multiplayer"],
        "number_of_competitive": flags["competitive"],
        "number_of_crossplay": flags["crossplay"],
        "number_of_sagas": len(sagas),
        "number_of_games_with_sequel": flags["has_sequel"],
    }
