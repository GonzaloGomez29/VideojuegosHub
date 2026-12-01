import csv
import io
import os
import re
from collections import Counter
from datetime import date

GENRES = {
    "Action",
    "Adventure",
    "RPG",
    "Shooter",
    "Strategy",
    "Simulation",
    "Sports",
    "Racing",
    "Platformer",
    "Puzzle",
    "Horror",
    "Survival",
    "Sandbox",
    "Fighting",
    "Stealth",
    "Rhythm",
    "Battle Royale",
    "MMO",
    "Roguelike",
    "Other",
}
PLATFORMS = {
    "PC",
    "PS3",
    "PS4",
    "PS5",
    "Xbox 360",
    "Xbox One",
    "Xbox Series X/S",
    "Nintendo Switch",
    "Nintendo Switch 2",
    "Nintendo 3DS",
    "Wii",
    "Wii U",
    "Android",
    "iOS",
    "Other",
}

NUMBER_PATTERN = re.compile(r"^\d+(\.\d{1,2})?$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NULL_PLACEHOLDERS = {"null", "none", "n/a", "na", "nan", "-"}
MAX_ERRORS = 20


class CSVValidationError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def has_csv_extension(filename) -> bool:
    return bool(filename) and os.path.splitext(filename)[1].lower() == ".csv"


def any_(value):
    return None


def number(value):
    if not NUMBER_PATTERN.match(value):
        return f"must be a non-negative number with up to two decimals using '.' as separator (got '{value}')"


def rating(value):
    error = number(value)
    if not error and float(value) > 10:
        error = f"must be between 0 and 10 (got '{value}')"
    return error


def date_(value):
    try:
        if DATE_PATTERN.match(value):
            date.fromisoformat(value)
            return None
    except ValueError:
        pass
    return f"must be a valid date in YYYY-MM-DD format (got '{value}')"


def boolean_(value):
    if value not in ("true", "false"):
        return f"must be 'true' or 'false' (got '{value}')"


def saga(value):
    if value.strip().lower() in NULL_PLACEHOLDERS:
        return f"must be left empty when unknown (got '{value}')"


def list_of(catalog):
    def check(value):
        items = value.split(";")
        for index, item in enumerate(items):
            if item == "":
                return "contains an empty element"
            if item not in catalog:
                return f"has an unknown value '{item}'"
            if item in items[:index]:
                return f"repeats the value '{item}'"

    return check


COLUMNS = {
    "title": (True, any_),
    "developer": (True, any_),
    "genres": (True, list_of(GENRES)),
    "price": (True, number),
    "release_date": (True, date_),
    "rating": (True, rating),
    "platforms": (True, list_of(PLATFORMS)),
    "saga": (False, saga),
    "has_sequel": (False, boolean_),
    "online_multiplayer": (True, boolean_),
    "local_multiplayer": (True, boolean_),
    "competitive": (True, boolean_),
    "crossplay": (True, boolean_),
}
EXPECTED_HEADER = tuple(COLUMNS)


def header_errors(header):
    if tuple(header) == EXPECTED_HEADER:
        return []
    missing = [c for c in EXPECTED_HEADER if c not in header]
    unknown = [repr(c) for c in header if c not in COLUMNS]
    duplicated = [c for c, count in Counter(header).items() if count > 1]
    errors = [
        f"Line 1: {label} column(s): {', '.join(columns)}"
        for label, columns in (("missing", missing), ("unknown", unknown), ("duplicated", duplicated))
        if columns
    ]
    return errors or [f"Line 1: columns must follow this order: {','.join(EXPECTED_HEADER)}"]


def record_errors(record, line, seen):
    errors = []
    for column, (required, check) in COLUMNS.items():
        value = record[column]
        if not value.strip():
            error = "is required" if required else None
        else:
            error = check(value)
        if error:
            errors.append(f"Line {line}: '{column}' {error}")

    if record["crossplay"] == "true" and record["online_multiplayer"] == "false":
        errors.append(f"Line {line}: 'crossplay' can only be 'true' when 'online_multiplayer' is 'true'")

    title, developer = record["title"].strip(), record["developer"].strip()
    key = (title.casefold(), developer.casefold())
    if title and developer and key in seen:
        errors.append(f"Line {line}: duplicated videogame '{title}' by '{developer}' (first seen on line {seen[key]})")
    seen.setdefault(key, line)
    return errors


def validate_csv_content(content: bytes) -> list:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ["The file must be encoded in UTF-8"]
    if not text.strip():
        return ["The file is empty"]

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    errors, seen, records = [], {}, 0
    try:
        errors = header_errors(next(reader))
        if errors:
            return errors
        for row in reader:
            if not row:
                continue
            records += 1
            if len(row) != len(COLUMNS):
                errors.append(f"Line {reader.line_num}: expected {len(COLUMNS)} fields but found {len(row)}")
            else:
                errors += record_errors(dict(zip(COLUMNS, row)), reader.line_num, seen)
    except csv.Error as exc:
        errors.append(f"Line {reader.line_num}: malformed CSV ({exc})")

    if records == 0 and not errors:
        return ["The file must contain at least one videogame"]
    if len(errors) > MAX_ERRORS:
        return errors[:MAX_ERRORS] + [f"Too many errors; only the first {MAX_ERRORS} are shown"]
    return errors


def validate_csv_file(path) -> list:
    if not has_csv_extension(os.fspath(path)):
        return ["The file must have a .csv extension"]
    with open(path, "rb") as file:
        return validate_csv_content(file.read())
