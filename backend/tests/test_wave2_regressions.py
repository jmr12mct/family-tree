from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

import httpx

from familytree.config import Settings
from familytree.ingestion import (
    ExtractedClaim,
    ExtractedPerson,
    Stage1Extraction,
    UserResolutions,
    compile_ingestion_proposal,
)
from familytree.llm import OllamaAdapter
from familytree.models import FamilyGraph, PartialDate, Person, Union


def test_existing_isolated_anchor_attaching_parent_does_not_delete_anchor_or_crash() -> None:
    unknown_father_id = uuid4()
    child_id = uuid4()
    sundar_id = uuid4()

    graph = FamilyGraph(
        schemaVersion=1,
        people=[
            Person(
                id=unknown_father_id,
                displayName="Unknown Parent",
                isPlaceholder=True,
                gender="unknown",
            ),
            Person(id=child_id, displayName="Child", gender="female"),
            Person(id=sundar_id, displayName="Sundar", gender="male"),
        ],
        unions=[Union(id=uuid4(), partnerIds=[unknown_father_id], childIds=[child_id])],
    )
    extraction = Stage1Extraction(
        people=[
            ExtractedPerson(tempId="p_child", displayName="Child", gender="female"),
            ExtractedPerson(tempId="p_wife", displayName="Lakshmi", gender="female"),
            ExtractedPerson(tempId="p_uncle", displayName="Raja", gender="male"),
        ],
        claims=[
            ExtractedClaim(
                claimId="c1",
                subjectRef="ANCHOR",
                objectRef="p_child",
                claimKind="direct",
                directRelation="parent_of",
            ),
            ExtractedClaim(
                claimId="c2",
                subjectRef="p_wife",
                objectRef="ANCHOR",
                claimKind="direct",
                directRelation="spouse_of",
            ),
            ExtractedClaim(
                claimId="c3",
                subjectRef="p_uncle",
                objectRef="ANCHOR",
                claimKind="kinship_term",
                relationTerm="maama",
            ),
        ],
    )
    resolutions = UserResolutions(anchorPersonId=sundar_id, entityLinks={"p_child": child_id})
    proposal = compile_ingestion_proposal(graph, extraction, resolutions)

    people_by_id = {person.id: person for person in proposal.proposedGraph.people}
    assert proposal.anchorPersonId == sundar_id
    assert sundar_id in people_by_id
    assert proposal.quarantinedClaims == []
    assert any(person.displayName == "Lakshmi" for person in proposal.proposedGraph.people)
    assert [amb.claimId for amb in proposal.ambiguities] == ["c3"]


def test_rejected_death_before_birth_does_not_emit_phantom_isliving_overwrite() -> None:
    existing_id = uuid4()
    graph = FamilyGraph(
        schemaVersion=1,
        people=[
            Person(
                id=existing_id,
                displayName="Karthik",
                gender="male",
                birthDate=PartialDate(year=2000),
                isLiving=True,
            )
        ],
    )
    extraction = Stage1Extraction(
        people=[
            ExtractedPerson(
                tempId="p1",
                displayName="Karthik",
                gender="male",
                deathYear=1990,
                isLiving=None,
            )
        ],
        claims=[],
    )

    proposal = compile_ingestion_proposal(
        graph,
        extraction,
        UserResolutions(entityLinks={"p1": existing_id}),
    )
    linked = next(person for person in proposal.proposedGraph.people if person.id == existing_id)
    assert linked.isLiving is True
    assert linked.deathDate is None
    assert not any(overwrite.field == "isLiving" for overwrite in proposal.fieldOverwrites)
    assert not any(
        warn.code == "WARN_FIELD_OVERWRITE" and warn.fields == ["isLiving"]
        for warn in proposal.warnings
    )


def test_ollama_adapter_strips_nested_and_uppercase_think_blocks(tmp_path: Path) -> None:
    async def _run() -> None:
        settings = Settings(db_path=tmp_path / "nested_think.db")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "prompt_eval_count": True,
                    "eval_count": False,
                    "message": {
                        "role": "assistant",
                        "content": (
                            "<THINK>outer <think>inner</think> trailing thoughts</THINK>\n"
                            '{"people":[],"claims":[],"ambiguityNotes":[]}'
                        ),
                    },
                },
            )

        adapter = OllamaAdapter(settings, transport=httpx.MockTransport(handler))
        result = await adapter.extract_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_model=Stage1Extraction,
        )
        assert result.parsed == Stage1Extraction(people=[], claims=[], ambiguityNotes=[])
        assert result.metrics.retryTriggered is False
        assert result.metrics.promptTokens is None
        assert result.metrics.completionTokens is None

    asyncio.run(_run())
