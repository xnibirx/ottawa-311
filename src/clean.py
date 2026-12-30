"""Turns one row of the city's file into clean values. No database code, so it can be tested alone."""
from dataclasses import astuple, dataclass
from datetime import date

COLUMNS = 11
UNKNOWN_SERVICE = ("Not specified", "Non précisé")


class BadRow(ValueError):
    """The row can't be used. The message says why."""


@dataclass
class Request:
    id: int
    department: str | None
    service_en: str
    service_fr: str
    channel: str
    ward_id: int | None
    status: str
    opened_on: date
    closed_on: date | None
    latitude: float | None
    longitude: float | None

    def values(self) -> tuple:
        return astuple(self)


def blank(value: str) -> str | None:
    r"""The city writes \N for "nothing here"."""
    value = value.strip()
    return None if value in ("", r"\N") else value


def split_languages(text: str | None) -> tuple[str, str]:
    """'Pothole | Nid-de-poule' -> ('Pothole', 'Nid-de-poule')"""
    if text is None:
        return UNKNOWN_SERVICE
    english, bar, french = text.partition("|")
    return english.strip(), french.strip() if bar else english.strip()


def location(lat: str | None, lon: str | None) -> tuple[float | None, float | None]:
    """Rounded to about 100 m. A point outside Ottawa is a mistake, so it is dropped."""
    if lat is None or lon is None:
        return None, None
    lat, lon = round(float(lat), 3), round(float(lon), 3)
    if 44.9 <= lat <= 45.6 and -76.4 <= lon <= -75.2:
        return lat, lon
    return None, None


def clean(row: list[str]) -> Request:
    # An address with a comma and no quotes splits into extra columns. Join it back.
    if len(row) > COLUMNS:
        extra = len(row) - COLUMNS
        row = row[:6] + [",".join(row[6:7 + extra])] + row[7 + extra:]
    if len(row) != COLUMNS:
        raise BadRow(f"expected {COLUMNS} columns, found {len(row)}")

    id_, status, department, service, opened, closed, _address, lat, lon, ward, channel = map(blank, row)
    if not (id_ and status and opened and channel):
        raise BadRow("number, status, opened date or channel is missing")
    try:
        opened_on = date.fromisoformat(opened)
        closed_on = date.fromisoformat(closed) if closed else None
        request = Request(int(id_), department, *split_languages(service), channel,
                          int(ward) if ward else None, status, opened_on, closed_on, *location(lat, lon))
    except ValueError as error:
        raise BadRow(str(error)) from error
    if closed_on and closed_on < opened_on:
        raise BadRow("closed before it was opened")
    if (status == "Active") != (closed_on is None):
        raise BadRow("status and closed date disagree")
    return request
