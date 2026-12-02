from pathlib import Path

import pytest

from app.features.dataset.csv_validator import (
    EXPECTED_HEADER,
    MAX_ERRORS,
    has_csv_extension,
    validate_csv_content,
    validate_csv_file,
)

pytestmark = pytest.mark.unit

EXAMPLES_DIR = Path(__file__).resolve().parents[4] / "docs" / "datasets" / "examples"
HEADER = ",".join(EXPECTED_HEADER)
VALID_ROW = "Orbit Garden,Example Studio,Simulation;Sandbox,19.99,2023-05-12,8.5,PC;PS5,,false,true,false,false,true"


def _row(**overrides):
    values = dict(zip(EXPECTED_HEADER, VALID_ROW.split(",")))
    values.update(overrides)
    return ",".join(values[column] for column in EXPECTED_HEADER)


def _csv(*rows, header=HEADER):
    return ("\n".join([header, *rows]) + "\n").encode("utf-8")


def test_valid_files_are_accepted():
    """The spec example plus every edge case the contract explicitly allows."""
    rows = [
        VALID_ROW,
        # Quoted title with comma and escaped quotes, several catalogue values, free game, rating 0, leap day.
        _row(title='"Orbit, ""The"" Sequel"', genres="Action;Adventure;RPG", price="0", rating="0",
             release_date="2024-02-29", platforms="PC;PS5;Xbox Series X/S"),
        # Upper bound rating with two decimals, optional values present.
        _row(title="Pixel Circuit", price="59.90", rating="10.00", saga="Pixel", has_sequel="true"),
        # Same title from a different developer is not a duplicate.
        _row(developer="Other Studio"),
        # Crossplay false without online multiplayer is allowed.
        _row(title="Quiet Puzzle", online_multiplayer="false", crossplay="false"),
        "",  # blank lines are ignored
    ]  # fmt: skip
    content = b"\xef\xbb\xbf" + _csv(*rows).replace(b"\n", b"\r\n")  # UTF-8 BOM + CRLF

    assert validate_csv_file(EXAMPLES_DIR / "valid-videogames.csv") == []
    assert validate_csv_content(content) == []


@pytest.mark.parametrize(
    "example, expected",
    [
        ("invalid-header.csv", "Line 1: missing column(s): rating"),
        ("invalid-required.csv", "Line 2: 'rating' is required"),
        ("invalid-rating.csv", "Line 2: 'rating' must be between 0 and 10 (got '10.5')"),
        ("invalid-date.csv", "Line 2: 'release_date' must be a valid date in YYYY-MM-DD format (got '12-05-2023')"),
        ("invalid-platform.csv", "Line 2: 'platforms' has an unknown value 'Computer'"),
        ("invalid-crossplay.csv", "Line 2: 'crossplay' can only be 'true' when 'online_multiplayer' is 'true'"),
        ("invalid-duplicate.csv",
         "Line 3: duplicated videogame 'Orbit Garden' by 'Example Studio' (first seen on line 2)"),
    ],
)  # fmt: skip
def test_specification_invalid_examples_are_rejected(example, expected):
    assert validate_csv_file(EXAMPLES_DIR / example) == [expected]


def test_every_record_rule_is_enforced_with_its_line_number():
    """One row per broken rule: each row must produce exactly its own error, on its own line."""
    number_error = "must be a non-negative number with up to two decimals using '.' as separator"
    cases = [
        ({"title": "   "}, "'title' is required"),
        ({"developer": ""}, "'developer' is required"),
        ({"genres": "action"}, "'genres' has an unknown value 'action'"),
        ({"genres": "Action;;RPG"}, "'genres' contains an empty element"),
        ({"platforms": "PC;PC"}, "'platforms' repeats the value 'PC'"),
        ({"price": "-1"}, f"'price' {number_error} (got '-1')"),
        ({"price": "19.999"}, f"'price' {number_error} (got '19.999')"),
        ({"price": "1e3"}, f"'price' {number_error} (got '1e3')"),
        ({"price": "١٩.٩٩"}, f"'price' {number_error} (got '١٩.٩٩')"),
        ({"rating": "８"}, f"'rating' {number_error} (got '８')"),
        ({"rating": "10.01"}, "'rating' must be between 0 and 10 (got '10.01')"),
        ({"release_date": "2023-02-29"}, "'release_date' must be a valid date in YYYY-MM-DD format (got '2023-02-29')"),
        # Python's date.fromisoformat accepts the compact form; the spec does not.
        ({"release_date": "20230512"}, "'release_date' must be a valid date in YYYY-MM-DD format (got '20230512')"),
        ({"competitive": "True"}, "'competitive' must be 'true' or 'false' (got 'True')"),
        ({"has_sequel": "unknown"}, "'has_sequel' must be 'true' or 'false' (got 'unknown')"),
        ({"saga": "N/A"}, "'saga' must be left empty when unknown (got 'N/A')"),
        ({"online_multiplayer": "", "crossplay": "false"}, "'online_multiplayer' is required"),
        ({"online_multiplayer": "false"}, "'crossplay' can only be 'true' when 'online_multiplayer' is 'true'"),
        ({"title": " orbit GARDEN ", "developer": "example STUDIO"},
         "duplicated videogame 'orbit GARDEN' by 'example STUDIO' (first seen on line 2)"),
    ]  # fmt: skip
    rows = [VALID_ROW]
    for index, (overrides, _) in enumerate(cases):
        rows.append(_row(**{"title": f"Game {index}", **overrides}))

    errors = validate_csv_content(_csv(*rows))

    assert errors == [f"Line {line}: {message}" for line, (_, message) in enumerate(cases, start=3)]


@pytest.mark.parametrize("column, value", [("price", "19.99"), ("rating", "8.5"), ("release_date", "2023-05-12")])
def test_trailing_newline_inside_a_quoted_value_is_rejected(column, value):
    errors = validate_csv_content(_csv(_row(**{column: f'"{value}\n"'})))

    assert len(errors) == 1
    assert errors[0].startswith(f"Line 3: '{column}' must be") and errors[0].endswith(f"(got '{value}\n')")


@pytest.mark.parametrize(
    "content, expected",
    [
        (b"", "The file is empty"),
        (_csv(VALID_ROW).replace(b"Orbit", "\xd3rbit".encode("latin-1")), "The file must be encoded in UTF-8"),
        (_csv(), "The file must contain at least one videogame"),
        (_csv(VALID_ROW + ",x", header=HEADER + ",metascore"), "Line 1: unknown column(s): 'metascore'"),
        (_csv(VALID_ROW, header=HEADER.replace("title,developer", "developer,title")),
         f"Line 1: columns must follow this order: {HEADER}"),
        (_csv(VALID_ROW.rsplit(",", 1)[0]), "Line 2: expected 13 fields but found 12"),
        (_csv(VALID_ROW + ",extra"), "Line 2: expected 13 fields but found 14"),
        (_csv(_row(title='"Orbit Garden')), "Line 2: malformed CSV (unexpected end of data)"),
        (_csv(VALID_ROW, _row(title='Orbit "The" Garden')),
         "Line 3: malformed CSV (unexpected quote in unquoted field)"),
        (_csv(VALID_ROW, _row(title=' "Orbit"')), "Line 3: malformed CSV (unexpected quote in unquoted field)"),
        (_csv(_row(title='"Orbit\nGarden"'), _row(title='Pixel"')),
         "Line 4: malformed CSV (unexpected quote in unquoted field)"),
    ],
    ids=["empty", "not-utf8", "no-records", "unknown-column", "header-order", "missing-field", "extra-field",
         "unclosed-quote", "stray-quote", "space-before-quote", "stray-quote-after-multiline-field"],
)  # fmt: skip
def test_file_structure_errors(content, expected):
    assert validate_csv_content(content) == [expected]


@pytest.mark.parametrize(
    "header, expected",
    [
        # Column names are case sensitive.
        (HEADER.replace("title", "Title"), ["Line 1: missing column(s): title", "Line 1: unknown column(s): 'Title'"]),
        (HEADER.replace("saga", "title"), ["Line 1: missing column(s): saga", "Line 1: duplicated column(s): title"]),
    ],
    ids=["wrong-case", "duplicated"],
)
def test_header_errors_report_every_problem(header, expected):
    assert validate_csv_content(_csv(VALID_ROW, header=header)) == expected


def test_only_csv_extension_is_accepted(tmp_path):
    assert has_csv_extension("games.csv") and has_csv_extension("GAMES.CSV")
    assert not any(has_csv_extension(name) for name in ("", None, "games.txt", "games.csv.txt", "csv"))

    txt_file = tmp_path / "games.txt"
    txt_file.write_bytes(_csv(VALID_ROW))
    assert validate_csv_file(txt_file) == ["The file must have a .csv extension"]


def test_unreadable_file_is_reported_instead_of_raising(tmp_path):
    assert validate_csv_file(tmp_path / "missing.csv") == ["The file could not be read"]
    (tmp_path / "folder.csv").mkdir()
    assert validate_csv_file(tmp_path / "folder.csv") == ["The file could not be read"]


def test_error_list_is_capped():
    rows = [_row(title=f"Game {i}", rating="99") for i in range(MAX_ERRORS + 5)]

    errors = validate_csv_content(_csv(*rows))

    assert len(errors) == MAX_ERRORS + 1
    assert errors[0] == "Line 2: 'rating' must be between 0 and 10 (got '99')"
    assert errors[-1] == f"Too many errors; only the first {MAX_ERRORS} are shown"
