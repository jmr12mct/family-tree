from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from familytree.errors import AppError
from familytree.graph_engine import compare_partial_dates, update_person
from familytree.models import (
    FamilyGraph,
    PartialDate,
    Person,
    PersonCreate,
    PersonUpdate,
    Union,
)


def test_partial_date_valid_and_normalization() -> None:
    d1 = PartialDate(year=1985, month=7, day=4, circa=True, dateNote="  temple record  ")
    assert d1.dateNote == "temple record"

    # Year-less leap day must be allowed
    leap = PartialDate(year=None, month=2, day=29, circa=False)
    assert leap.month == 2 and leap.day == 29

    # Empty PartialDate with circa=False normalizes to None on Person/Union
    p = PersonCreate(displayName="Anand", birthDate=PartialDate(dateNote="   "))
    assert p.birthDate is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"day": 15},  # day without month
        {"year": 2023, "month": 2, "day": 29},  # non-leap year Feb 29
        {"year": 2024, "month": 4, "day": 31},  # April 31
        {"year": 0},
        {"year": 10000},
        {"month": 13},
        {"day": 32},
        {"circa": True},  # meaningless circa with no fields or dateNote
        {"dateNote": "x" * 201},
    ],
)
def test_partial_date_invalid_cases(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PartialDate(**kwargs)  # type: ignore[arg-type]


def test_compare_partial_dates() -> None:
    d1980 = PartialDate(year=1980)
    d1980_05 = PartialDate(year=1980, month=5)
    d1980_05_10 = PartialDate(year=1980, month=5, day=10)
    d1980_05_20 = PartialDate(year=1980, month=5, day=20)
    d1981 = PartialDate(year=1981)
    yearless = PartialDate(month=5, day=10)

    assert compare_partial_dates(None, d1980) is None
    assert compare_partial_dates(yearless, d1980) is None
    assert compare_partial_dates(d1980, d1981) == -1
    assert compare_partial_dates(d1981, d1980) == 1
    assert compare_partial_dates(d1980, PartialDate(year=1980)) == 0
    assert compare_partial_dates(d1980, d1980_05) is None
    assert compare_partial_dates(d1980_05, d1980_05_10) is None
    assert compare_partial_dates(d1980_05_10, d1980_05_20) == -1
    assert compare_partial_dates(d1980_05_20, d1980_05_10) == 1
    assert compare_partial_dates(d1980_05_10, PartialDate(year=1980, month=5, day=10)) == 0


def test_placeholder_defaults_and_non_placeholder_name_requirement() -> None:
    father = PersonCreate(isPlaceholder=True, gender="male")
    mother = PersonCreate(isPlaceholder=True, gender="female", displayName="   ")
    nb = PersonCreate(isPlaceholder=True, gender="non_binary")
    unk = PersonCreate(isPlaceholder=True, gender="unknown")
    custom = PersonCreate(isPlaceholder=True, gender="male", displayName="Unknown Father of Ravi")

    assert father.displayName == "Unknown Father"
    assert mother.displayName == "Unknown Mother"
    assert nb.displayName == "Unknown Parent"
    assert unk.displayName == "Unknown Parent"
    assert custom.displayName == "Unknown Father of Ravi"

    with pytest.raises(ValidationError):
        PersonCreate(isPlaceholder=False, displayName="   ")


def test_aliases_dedup_and_bounds() -> None:
    p = PersonCreate(
        displayName="  Senthil  ",
        aliases=["Kutty", "kutty", " R. Senthil ", "senthil", "R. Senthil"],
    )
    assert p.displayName == "Senthil"
    assert p.aliases == ["Kutty", "R. Senthil"]

    with pytest.raises(ValidationError):
        PersonCreate(displayName="Senthil", aliases=["   "])

    with pytest.raises(ValidationError):
        PersonCreate(displayName="Senthil", aliases=[f"Alias {i}" for i in range(21)])


def test_isliving_death_date_reconciliation() -> None:
    # Coerce omitted isLiving -> False when deathDate provided
    deceased = PersonCreate(displayName="Meena", deathDate=PartialDate(year=2010))
    assert deceased.isLiving is False

    # Reject explicit isLiving=True with deathDate
    with pytest.raises(ValidationError) as exc_info:
        PersonCreate(
            displayName="Meena",
            isLiving=True,
            deathDate=PartialDate(year=2010),
        )
    assert any(err["type"] == "ERR_LIVING_WITH_DEATH_DATE" for err in exc_info.value.errors())

    # PATCH reconciliation using model_fields_set
    pid = uuid4()
    graph = FamilyGraph(
        schemaVersion=1,
        people=[
            Person(
                id=pid,
                displayName="Meena",
                deathDate=PartialDate(year=2010),
                isLiving=False,
            )
        ],
        unions=[],
    )

    # Setting isLiving=True without clearing deathDate fails
    with pytest.raises(AppError) as app_exc:
        update_person(graph, pid, PersonUpdate(isLiving=True))
    assert app_exc.value.code == "ERR_LIVING_WITH_DEATH_DATE"

    # Setting isLiving=True AND deathDate=None clears deathDate cleanly
    res = update_person(graph, pid, PersonUpdate(isLiving=True, deathDate=None))
    updated = res.graph.people[0]
    assert updated.isLiving is True
    assert updated.deathDate is None

    # Setting deathDate on a living person while omitting isLiving coerces isLiving=False
    res2 = update_person(res.graph, pid, PersonUpdate(deathDate=PartialDate(year=2020)))
    assert res2.graph.people[0].isLiving is False


def test_schema_version_rejection_and_canonical_sort() -> None:
    for bad_ver in (0, 2, True, "1"):
        with pytest.raises(ValidationError) as exc_info:
            FamilyGraph(schemaVersion=bad_ver)  # type: ignore[arg-type]
        assert any(
            err["type"] == "ERR_UNSUPPORTED_SCHEMA_VERSION"
            for err in exc_info.value.errors()
        )

    u1 = Union(id=uuid4(), partnerIds=[uuid4()], childIds=[uuid4()])
    assert u1.birthOrderKnown is False
