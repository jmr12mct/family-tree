# kinship-and-tamil-pack Specification

## Purpose

Defines the deterministic bounded multi-path kinship solver, seniority resolution rules, Tamil (`ta-IN`) bilingual ~30-term kinship pack with neutral fallbacks, and read-only Relationship Finder endpoints.

## Requirements

### Requirement: Bounded Canonical Multi-Path Traversal
The system SHALL compute simple relationship paths between an ego person and a target person using canonical `up`, `down`, `sibling`, and `spouse` hops within a hard limit of `8` hops and at most `1` `spouse` hop, returning up to `8` deterministically sorted paths.

#### Scenario: Collapse trivial sibling and parent-spouse detours
- **WHEN** the solver explores paths between siblings or through an existing couple's shared child
- **THEN** it MUST use a direct `sibling` hop rather than `up -> down` between siblings and MUST suppress co-parent `up -> spouse` and spouse-backtrack `spouse -> down` detours while preserving true step-parent and step-child paths

#### Scenario: Handle disconnected or distant relatives
- **WHEN** two people have no connecting simple path within `8` hops and `1` affinal hop
- **THEN** the solver MUST return an empty path list without error

### Requirement: Deterministic Seniority Resolution
The system SHALL resolve per-hop sibling seniority and `egoVsTargetSeniority` deterministically by using ordered union `childIds` when `birthOrderKnown` is `true`, partial date comparison otherwise, and `"unknown"` when cross-union half-siblings or cousins lack comparable dates.

#### Scenario: Resolve seniority from birth order without birth dates
- **WHEN** two siblings share a parent union with `birthOrderKnown=true` and neither has a `birthDate`
- **THEN** earlier index in `childIds` MUST resolve as `elder` and later index as `younger`

#### Scenario: Fall back to unknown for dateless cross-union half-siblings
- **WHEN** two half-siblings belong to different parent unions and lack comparable `birthDate` years
- **THEN** seniority MUST resolve deterministically as `"unknown"` rather than guessing from UUIDs

### Requirement: Three-Tier Precedence and Multi-Path Deduplication
The system SHALL rank resolved paths by Tier 1 direct 1-hop links (`spouse`, `parent`, `child`, `sibling`), then Tier 2 shortest consanguineal paths (`affinalHopCount == 0`), then Tier 3 affinal paths (`affinalHopCount == 1`), deduplicating identical rendered labels to the lowest hop count.

#### Scenario: Rank uncle-niece marriage paths consistently
- **WHEN** maternal uncle and elder sister's daughter are partners in an active union
- **THEN** the primary label MUST be the direct spouse label and secondary paths MUST include `"also Maama / மாமா (Mother's Brother)"`

### Requirement: Bilingual ta-IN Kinship Pack and Fallbacks
The system SHALL support `en-generic` and `ta-IN` (`Romanized / தமிழ்` with English gloss) across the ~30-term Tamil core lexicon, locking primary `ta-IN` labels to `Maama / மாமா`, `Athai / அத்தை`, `Machan / மச்சான்`, and descriptive cross-cousins (`Maama Magan`, `Athai Magal`), and resolving explicit English ancestor terms including `"paternal grandfather"`, `"maternal grandfather"`, `"paternal grandmother"`, and `"maternal grandmother"` deterministically in its reverse lookup lexicon.

#### Scenario: Toggle between English and bilingual Tamil labels
- **WHEN** a caller queries kinship with `pack=ta-IN` for father's elder brother vs. mother's brother
- **THEN** the response MUST return `Periyappa / பெரியப்பா` and `Maama / மாமா` with structured romanized, Tamil script, and English gloss fields

#### Scenario: Apply deterministic fallbacks for unknown gender, seniority, or distant chains
- **WHEN** a path traverses a person with `gender="unknown"`, `gender="non_binary"`, `seniority="unknown"`, or `3..8` out-of-vocabulary hops
- **THEN** the system MUST emit a gender-neutral or descriptive fallback with `fallbackApplied=true` without guessing elder/younger or male/female

#### Scenario: Resolve explicit paternal and maternal grandparent terms without ambiguity
- **WHEN** Stage 2 looks up `"paternal grandfather"`, `"maternal grandfather"`, `"paternal grandmother"`, or `"maternal grandmother"`
- **THEN** `lookup_relation_term` MUST return the single matching canonical grandparent candidate deterministically with zero ambiguity prompts

### Requirement: Read-Only Kinship Query Endpoints
The system SHALL expose read-only `GET /api/kinship/between` (requiring `egoId` and `targetId`, plus optional `pack`) and `GET /api/kinship/from/{egoId}` (optional `pack`) endpoints returning HTTP `404 ERR_NOT_FOUND` for unknown UUIDs.

#### Scenario: Query two-person paths and batch anchor labels
- **WHEN** a caller invokes `GET /api/kinship/between?egoId=...&targetId=...&pack=ta-IN` or `GET /api/kinship/from/{egoId}?pack=ta-IN` for valid people
- **THEN** the API MUST return HTTP `200` with deterministic primary and secondary labels without mutating stored snapshots
