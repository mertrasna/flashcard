"""Turn an uploaded CSV file into cards (admin bulk import).

Format (first line is the header; column order doesn't matter):

    german,english,gender,plural,praeteritum,partizip2,example
    Haus,house,das,Häuser,,,Das Haus ist groß.
    laufen,to run,,,lief,ist gelaufen,Ich laufe jeden Tag.

Only german and english are required. Unknown columns are an error (so a typo
in the header doesn't silently drop data). Either every row imports, or none
does: any bad row rejects the whole file with a list of what to fix.
"""
import csv
import io

from pydantic import ValidationError

from .schemas import CardIn

MAX_ROWS = 2000

# Header name (as typed in the file, lower-cased) -> CardIn field.
# A few spellings are accepted so files from Excel/Numbers just work.
COLUMNS = {
    "german": "front", "deutsch": "front",
    "english": "back", "englisch": "back",
    "gender": "gender", "artikel": "gender", "article": "gender",
    "plural": "plural",
    "praeteritum": "praeteritum", "präteritum": "praeteritum", "prateritum": "praeteritum",
    "partizip2": "partizip2", "partizip ii": "partizip2", "partizip 2": "partizip2",
    "example": "example", "beispiel": "example",
}
FIELD_LABELS = {"front": "german", "back": "english"}


class CsvError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def parse_cards(text: str) -> list[CardIn]:
    text = text.lstrip("﻿")  # Excel adds an invisible "BOM" at the start
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel  # plain commas
    reader = csv.reader(io.StringIO(text), dialect)

    header = next(reader, None)
    if not header:
        raise CsvError(["The file is empty."])
    fields, unknown = [], []
    for name in header:
        key = name.strip().lower()
        if key not in COLUMNS:
            unknown.append(name.strip())
        fields.append(COLUMNS.get(key))
    errors = []
    if unknown:
        errors.append(f"Unknown column(s): {', '.join(unknown)}. Allowed: "
                      "german, english, gender, plural, praeteritum, partizip2, example.")
    missing = [label for f, label in FIELD_LABELS.items() if f not in fields]
    if missing:
        errors.append(f"Missing required column(s): {', '.join(missing)}.")
    if errors:
        raise CsvError(errors)

    cards = []
    for row in reader:
        line = reader.line_num
        if not any(cell.strip() for cell in row):
            continue  # skip blank lines
        if len(cards) >= MAX_ROWS:
            raise CsvError([f"Too many rows: at most {MAX_ROWS} per import."])
        if len(row) > len(fields):
            errors.append(f"Line {line}: has {len(row)} values but the header has {len(fields)} columns. "
                          "Put quotes around text that contains a comma.")
            continue
        data = {f: cell for f, cell in zip(fields, row)}
        try:
            cards.append(CardIn(**data))
        except ValidationError as e:
            problems = []
            for err in e.errors():
                field = err["loc"][0] if err["loc"] else ""
                label = FIELD_LABELS.get(field, field)
                if field == "gender":
                    problems.append("gender must be der, die, das or empty")
                elif err["type"] in ("string_too_short", "missing"):
                    problems.append(f"{label} is empty")
                else:
                    problems.append(f"{label}: {err['msg']}")
            errors.append(f"Line {line}: {', '.join(problems)}.")
        if len(errors) >= 20:
            errors.append("Stopped after 20 errors.")
            break

    if errors:
        raise CsvError(errors)
    if not cards:
        raise CsvError(["The file has a header but no words."])
    return cards
