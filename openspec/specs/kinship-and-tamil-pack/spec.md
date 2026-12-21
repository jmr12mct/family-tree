# kinship-and-tamil-pack Specification

## Purpose

Defines the deterministic bounded multi-path kinship solver, seniority resolution rules, Tamil (`ta-IN`) bilingual ~30-term kinship pack with neutral fallbacks, and read-only Relationship Finder endpoints.

## Requirements

### Requirement: Bounded Canonical Multi-Path Traversal
The system SHALL compute simple relationship paths between an ego person and a target person using canonical `up`, `down`, `sibling`, and `spouse` hops within a hard limit of `8` hops and at most `1` `spouse` hop, returning up to `8` deterministically sorted paths while suppressing redundant detours.

#### Scenario: Collapse trivial sibling and parent-spouse detours
- **WHEN** the solver explores paths between siblings, through an existing couple's shared child, or via a `sibling -> up` step
- **THEN** it MUST use direct `sibling`, `up`, or `up -> spouse` hops rather than `up -> down`, `sibling -> up`, co-parent `up -> spouse`, or `spouse -> down` detours while preserving true step-parent (`up -> spouse`) and step-child (`spouse -> down`) paths

#### Scenario: Resolve married-in Periyamma, Chithi, and Anni without sibling-up detours
- **WHEN** a user queries paths from ego to father's brother's wife (*Periyamma* / *Chithi*) or brother's wife (*Anni*) in a family with siblings
- **THEN** the solver MUST return direct canonical paths without emitting redundant `Sibling's Father/Mother's ...` roundabout detours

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
The system SHALL rank resolved paths by Tier 1 direct 1-hop links (`spouse`, `parent`, `child`, `sibling`), then Tier 2 shortest consanguineal paths (`affinalHopCount == 0`), then Tier 3 affinal paths (`affinalHopCount == 1`), breaking ties within identical `(tier, hopCount)` groups by canonical kinship hop shape before lexicographical signature so both `solve_kinship_paths` and `solve_primary_paths_from_ego` maintain exact parity, and deduplicating identical rendered labels to the lowest hop count.

#### Scenario: Rank uncle-niece marriage paths consistently
- **WHEN** maternal uncle and elder sister's daughter are partners in an active union
- **THEN** the primary label MUST be the direct spouse label and secondary paths MUST include `"also Maama / மாமா (Mother's Brother)"`

#### Scenario: Prefer canonical Maama Magan over stepped half-sibling detour at tied 3 hops
- **WHEN** ego and a maternal cross-cousin (*Maama Magan*) are connected by both `up -> sibling -> down` (`Maama Magan / மாமா மகன்`) and a tied 3-hop `sibling -> down -> sibling` path through an uncle–niece remarriage
- **THEN** both `solve_kinship_paths(ego, target)[0]` and `solve_primary_paths_from_ego(graph, ego)[target]` MUST rank `Maama Magan / மாமா மகன்` primary with `fallbackApplied=false`, keeping the stepped half-sibling label as a secondary path

### Requirement: Bilingual ta-IN Kinship Pack and Fallbacks
The system SHALL support `en-generic` and `ta-IN` (`Romanized / தமிழ்` with English gloss) across the ~30-term Tamil core lexicon, locking primary `ta-IN` labels to `Maama / மாமா`, `Athai / அத்தை`, `Machan / மச்சான்`, and descriptive cross-cousins (`Maama Magan`, `Athai Magal`), resolving explicit English grandparent terms deterministically, and preserving parent seniority in dateless parallel-cousin glosses.

#### Scenario: Toggle between English and bilingual Tamil labels
- **WHEN** a caller queries kinship with `pack=ta-IN` for father's elder brother vs. mother's brother
- **THEN** the response MUST return `Periyappa / பெரியப்பா` and `Maama / மாமா` with structured romanized, Tamil script, and English gloss fields

#### Scenario: Apply deterministic fallbacks for unknown gender, seniority, or distant chains
- **WHEN** a path traverses a person with `gender="unknown"`, `gender="non_binary"`, `seniority="unknown"`, or `3..8` out-of-vocabulary hops
- **THEN** the system MUST emit a gender-neutral or descriptive fallback with `fallbackApplied=true` without guessing elder/younger or male/female

#### Scenario: Preserve parent seniority in dateless parallel-cousin fallback labels
- **WHEN** ego and a parallel cousin lack comparable `birthDate`s (`egoVsTargetSeniority="unknown"`) while the parent's sibling hop has `elder` or `younger` seniority
- **THEN** `englishGloss` MUST preserve the parent's seniority (e.g., `Father's Elder Brother's Son`) and `ta-IN` `primaryLabel` MUST render a short fallback (`Anna / Thambi` or `Akka / Thangai`) with `fallbackApplied=true`

#### Scenario: Resolve explicit paternal and maternal grandparent terms without ambiguity
- **WHEN** Stage 2 looks up `"paternal grandfather"`, `"maternal grandfather"`, `"paternal grandmother"`, or `"maternal grandmother"`
- **THEN** `lookup_relation_term` MUST return the single matching canonical grandparent candidate deterministically with zero ambiguity prompts

### Requirement: Read-Only Kinship Query Endpoints
The system SHALL expose read-only `GET /api/kinship/between` (requiring `egoId` and `targetId`, plus optional `pack`) and `GET /api/kinship/from/{egoId}` (optional `pack`) endpoints returning HTTP `404 ERR_NOT_FOUND` for unknown UUIDs.

#### Scenario: Query two-person paths and batch anchor labels
- **WHEN** a caller invokes `GET /api/kinship/between?egoId=...&targetId=...&pack=ta-IN` or `GET /api/kinship/from/{egoId}?pack=ta-IN` for valid people
- **THEN** the API MUST return HTTP `200` with deterministic primary and secondary labels without mutating stored snapshots
