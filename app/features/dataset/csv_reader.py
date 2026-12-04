import csv
from datetime import date
from decimal import Decimal

from app.features.dataset.csv_validator import CSVValidationError, validate_csv_file


def _list_value(value):
    return [item.strip() for item in value.split(";")]


def _optional_text(value):
    value = value.strip()
    return value or None


def _boolean_value(value):
    value = value.strip()
    if not value:
        return None
    return value == "true"


def _convert_record(record):
    return {
        "title": record["title"].strip(),
        "developer": record["developer"].strip(),
        "genres": _list_value(record["genres"]),
        "price": Decimal(record["price"]),
        "release_date": date.fromisoformat(record["release_date"]),
        "rating": Decimal(record["rating"]),
        "platforms": _list_value(record["platforms"]),
        "saga": _optional_text(record["saga"]),
        "has_sequel": _boolean_value(record["has_sequel"]),
        "online_multiplayer": _boolean_value(record["online_multiplayer"]),
        "local_multiplayer": _boolean_value(record["local_multiplayer"]),
        "competitive": _boolean_value(record["competitive"]),
        "crossplay": _boolean_value(record["crossplay"]),
    }


def read_videogames(paths):
    games = []

    for path in paths:
        errors = validate_csv_file(path)
        if errors:
            raise CSVValidationError(errors)

        with open(path, encoding="utf-8-sig", newline="") as file:
            for record in csv.DictReader(file):
                if any((value or "").strip() for value in record.values()):
                    games.append(_convert_record(record))

    return games
