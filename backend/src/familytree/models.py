from __future__ import annotations

import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from familytree.errors import WarningCode

Gender = Literal["male", "female", "non_binary", "unknown"]
UnionType = Literal["marriage", "partnership", "unknown"]
UnionStatus = Literal["active", "divorced", "widowed", "unknown"]
LanguagePack = Literal["en-generic", "ta-IN"]
EdgeType = Literal["up", "down", "sibling", "spouse"]
Seniority = Literal["elder", "younger", "unknown"]
SiblingKind = Literal["full", "half"]
ActionType = Literal[
    "init",
    "person_create",
    "person_update",
    "person_delete",
    "union_create",
    "union_update",
    "union_delete",
    "person_merge",
    "graph_import",
    "ingestion_apply",
]

MAX_GRAPH_PEOPLE: int = 10_000
MAX_GRAPH_UNIONS: int = 10_000
MAX_ALIASES: int = 20
MAX_NAME_LEN: int = 120
MAX_DATE_NOTE_LEN: int = 200
MAX_NOTES_LEN: int = 4000


def default_placeholder_name(gender: Gender) -> str:
    if gender == "male":
        return "Unknown Father"
    if gender == "female":
        return "Unknown Mother"
    return "Unknown Parent"


def _trim_optional_str(value: str | None, max_len: int, field_label: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} must be at most {max_len} characters.")
    return cleaned


def normalize_aliases(raw_aliases: list[str], display_name: str) -> list[str]:
    seen: set[str] = set()
    display_key = display_name.strip().casefold()
    result: list[str] = []
    for entry in raw_aliases:
        cleaned = entry.strip()
        if not cleaned:
            raise ValueError("Alias entries must be non-empty after trimming.")
        if len(cleaned) > MAX_NAME_LEN:
            raise ValueError(f"Alias entries must be at most {MAX_NAME_LEN} characters.")
        key = cleaned.casefold()
        if key == display_key or key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
    if len(result) > MAX_ALIASES:
        raise ValueError(f"Person cannot have more than {MAX_ALIASES} aliases.")
    return result


class PartialDate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year: int | None = Field(default=None, ge=1, le=9999)
    month: int | None = Field(default=None, ge=1, le=12)
    day: int | None = Field(default=None, ge=1, le=31)
    circa: bool = False
    dateNote: str | None = Field(default=None, max_length=MAX_DATE_NOTE_LEN)

    @field_validator("dateNote", mode="before")
    @classmethod
    def _normalize_date_note(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_DATE_NOTE_LEN, "dateNote")
        return value

    @model_validator(mode="after")
    def _validate_calendar_and_circa(self) -> PartialDate:
        if self.day is not None and self.month is None:
            raise ValueError("day cannot be provided without month.")
        if self.month is not None and self.day is not None:
            check_year = self.year if self.year is not None else 2000
            try:
                datetime.date(check_year, self.month, self.day)
            except ValueError as exc:
                raise ValueError("Invalid Gregorian calendar date.") from exc
        if self.is_empty() and self.circa:
            raise ValueError("circa=true requires at least one date component or dateNote.")
        return self

    def is_empty(self) -> bool:
        return (
            self.year is None
            and self.month is None
            and self.day is None
            and self.dateNote is None
        )


def normalize_partial_date(value: PartialDate | None) -> PartialDate | None:
    if value is None:
        return None
    if value.is_empty():
        return None
    return value


class Person(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    displayName: str = Field(min_length=1, max_length=MAX_NAME_LEN)
    aliases: list[str] = Field(default_factory=list)
    isPlaceholder: bool = False
    gender: Gender = "unknown"
    birthDate: PartialDate | None = None
    deathDate: PartialDate | None = None
    isLiving: bool | None = None
    nativePlace: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("displayName", mode="before")
    @classmethod
    def _trim_display_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("nativePlace", mode="before")
    @classmethod
    def _trim_native_place(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NAME_LEN, "nativePlace")
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("birthDate", "deathDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)

    @model_validator(mode="after")
    def _normalize_person(self) -> Person:
        self.aliases = normalize_aliases(self.aliases, self.displayName)
        if self.deathDate is not None:
            if self.isLiving is True:
                raise PydanticCustomError(
                    "ERR_LIVING_WITH_DEATH_DATE",
                    "Person cannot have isLiving=true with a non-null deathDate.",
                )
            self.isLiving = False
        return self


class PersonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    displayName: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    aliases: list[str] = Field(default_factory=list)
    isPlaceholder: bool = False
    gender: Gender = "unknown"
    birthDate: PartialDate | None = None
    deathDate: PartialDate | None = None
    isLiving: bool | None = None
    nativePlace: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("displayName", mode="before")
    @classmethod
    def _trim_display_name(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if len(cleaned) > MAX_NAME_LEN:
                raise ValueError(f"displayName must be at most {MAX_NAME_LEN} characters.")
            return cleaned
        return value

    @field_validator("nativePlace", mode="before")
    @classmethod
    def _trim_native_place(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NAME_LEN, "nativePlace")
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("birthDate", "deathDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)

    @model_validator(mode="after")
    def _validate_and_normalize(self) -> PersonCreate:
        if self.displayName is None or not self.displayName:
            if self.isPlaceholder:
                self.displayName = default_placeholder_name(self.gender)
            else:
                raise ValueError("displayName is required for non-placeholder people.")
        self.aliases = normalize_aliases(self.aliases, self.displayName)
        if self.deathDate is not None:
            if self.isLiving is True:
                raise PydanticCustomError(
                    "ERR_LIVING_WITH_DEATH_DATE",
                    "Person cannot have isLiving=true with a non-null deathDate.",
                )
            self.isLiving = False
        return self


class PersonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    displayName: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    aliases: list[str] | None = None
    isPlaceholder: bool | None = None
    gender: Gender | None = None
    birthDate: PartialDate | None = None
    deathDate: PartialDate | None = None
    isLiving: bool | None = None
    nativePlace: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("displayName", mode="before")
    @classmethod
    def _trim_display_name(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if len(cleaned) > MAX_NAME_LEN:
                raise ValueError(f"displayName must be at most {MAX_NAME_LEN} characters.")
            return cleaned
        return value

    @field_validator("nativePlace", mode="before")
    @classmethod
    def _trim_native_place(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NAME_LEN, "nativePlace")
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("birthDate", "deathDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)


class Union(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    partnerIds: Annotated[list[UUID], Field(json_schema_extra={"minItems": 1, "maxItems": 2})]
    childIds: list[UUID] = Field(default_factory=list)
    birthOrderKnown: bool = False
    unionType: UnionType = "unknown"
    unionStatus: UnionStatus = "unknown"
    startDate: PartialDate | None = None
    endDate: PartialDate | None = None
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("startDate", "endDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)


class UnionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    partnerIds: Annotated[list[UUID], Field(json_schema_extra={"minItems": 1, "maxItems": 2})]
    childIds: list[UUID] = Field(default_factory=list)
    birthOrderKnown: bool = False
    unionType: UnionType = "unknown"
    unionStatus: UnionStatus = "unknown"
    startDate: PartialDate | None = None
    endDate: PartialDate | None = None
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("startDate", "endDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)


class UnionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    partnerIds: list[UUID] | None = None
    childIds: list[UUID] | None = None
    moveExistingChildren: bool | None = None
    birthOrderKnown: bool | None = None
    unionType: UnionType | None = None
    unionStatus: UnionStatus | None = None
    startDate: PartialDate | None = None
    endDate: PartialDate | None = None
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("startDate", "endDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)


class FamilyGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schemaVersion: Literal[1] = 1
    people: list[Person] = Field(default_factory=list)
    unions: list[Union] = Field(default_factory=list)

    @field_validator("schemaVersion", mode="before")
    @classmethod
    def _check_schema_version(cls, value: Any) -> Any:
        if isinstance(value, bool) or value != 1:
            raise PydanticCustomError(
                "ERR_UNSUPPORTED_SCHEMA_VERSION",
                "Unsupported schemaVersion; expected 1.",
            )
        return value


class MergeFieldOverrides(BaseModel):
    model_config = ConfigDict(extra="forbid")

    displayName: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    gender: Gender | None = None
    birthDate: PartialDate | None = None
    deathDate: PartialDate | None = None
    isLiving: bool | None = None
    nativePlace: str | None = Field(default=None, max_length=MAX_NAME_LEN)
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LEN)

    @field_validator("displayName", mode="before")
    @classmethod
    def _trim_display_name(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if len(cleaned) > MAX_NAME_LEN:
                raise ValueError(f"displayName must be at most {MAX_NAME_LEN} characters.")
            return cleaned
        return value

    @field_validator("nativePlace", mode="before")
    @classmethod
    def _trim_native_place(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NAME_LEN, "nativePlace")
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _trim_notes(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return _trim_optional_str(value, MAX_NOTES_LEN, "notes")
        return value

    @field_validator("birthDate", "deathDate", mode="after")
    @classmethod
    def _normalize_dates(cls, value: PartialDate | None) -> PartialDate | None:
        return normalize_partial_date(value)


class MergePeopleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sourceId: UUID
    targetId: UUID
    fieldOverrides: MergeFieldOverrides | None = None


class UndoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WarningItem(BaseModel):
    code: WarningCode
    message: str
    entityIds: list[UUID] = Field(default_factory=list)
    fields: list[str] | None = None


class AffectedEntities(BaseModel):
    createdPersonId: UUID | None = None
    createdUnionId: UUID | None = None
    updatedPersonIds: list[UUID] = Field(default_factory=list)
    updatedUnionIds: list[UUID] = Field(default_factory=list)
    deletedPersonIds: list[UUID] = Field(default_factory=list)
    deletedUnionIds: list[UUID] = Field(default_factory=list)
    prunedUnionIds: list[UUID] = Field(default_factory=list)


class GraphStateResponse(BaseModel):
    snapshotId: int
    canUndo: bool
    graph: FamilyGraph
    warnings: list[WarningItem] = Field(default_factory=list)


class GraphMutationResponse(BaseModel):
    snapshotId: int
    canUndo: bool
    graph: FamilyGraph
    warnings: list[WarningItem] = Field(default_factory=list)
    affected: AffectedEntities


class PersonDeleteImpactResponse(BaseModel):
    personId: UUID
    partnerUnionCount: int
    childUnionCount: int
    wouldPruneUnionIds: list[UUID] = Field(default_factory=list)


class UnionDeleteImpactResponse(BaseModel):
    unionId: UUID
    partnerCount: int
    childCount: int


class HealthResponse(BaseModel):
    status: Literal["ok"]
    dbReachable: bool
    schemaVersion: Literal[1]


class KinshipHop(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edgeType: EdgeType
    targetGender: Gender
    seniority: Seniority = "unknown"
    siblingKind: SiblingKind | None = None
    unionStatus: UnionStatus | None = None
    nodeId: UUID


class KinshipPath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    egoId: UUID
    targetId: UUID
    egoGender: Gender
    targetGender: Gender
    egoVsTargetSeniority: Seniority
    parentVsTargetSeniority: Seniority = "unknown"
    hops: list[KinshipHop]
    hopCount: int
    affinalHopCount: int
    isConsanguineal: bool


class ResolvedKinshipLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primaryLabel: str
    romanized: str | None = None
    tamilScript: str | None = None
    englishGloss: str
    hopCount: int
    isConsanguineal: bool
    fallbackApplied: bool


class KinshipPathSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primaryLabel: str
    romanized: str | None = None
    tamilScript: str | None = None
    englishGloss: str
    hopCount: int
    affinalHopCount: int
    isConsanguineal: bool
    fallbackApplied: bool
    hops: list[KinshipHop]


class KinshipBetweenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    egoId: UUID
    targetId: UUID
    pack: LanguagePack
    primary: KinshipPathSummary | None = None
    secondary: list[KinshipPathSummary] = Field(default_factory=list)
    message: str | None = None


class KinshipAnchorLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primaryLabel: str
    romanized: str | None = None
    tamilScript: str | None = None
    englishGloss: str
    hopCount: int
    isConsanguineal: bool
    fallbackApplied: bool


class KinshipFromResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    egoId: UUID
    pack: LanguagePack
    labels: dict[str, KinshipAnchorLabel] = Field(default_factory=dict)
