# kinship-and-tamil-pack Specification

## Purpose

Defines the deterministic bounded multi-path kinship solver, seniority resolution rules, Tamil (`ta-IN`) bilingual expanded kinship pack (including 2-hop in-laws, 3-generation `Kollu` direct labels, and 4-hop parallel classificatory aunts/uncles) with neutral fallbacks, shared reverse synonym lexicon, and read-only Relationship Finder endpoints.

## Requirements

### Requirement: Bounded Canonical Multi-Path Traversal
The system SHALL compute simple relationship paths between an ego person and a target person using canonical `up`, `down`, `sibling`, and `spouse` hops within a hard limit of `8` hops, allowing up to `2` `spouse` hops strictly within `3` hops (`max_affinal_hops=2`, `max_two_affinal_hops=3`) while capping `4..8` hop paths at `1` `spouse` hop, returning up to `8` deterministically sorted paths while suppressing redundant detours including remarriage `spouse -> spouse` links.

#### Scenario: Collapse trivial sibling and parent-spouse detours
- **WHEN** the solver explores paths between siblings, through an existing couple's shared child, or via a `sibling -> up` step
- **THEN** it MUST use direct `sibling`, `up`, or `up -> spouse` hops rather than `up -> down`, `sibling -> up`, co-parent `up -> spouse`, or `spouse -> down` detours while preserving true step-parent (`up -> spouse`) and step-child (`spouse -> down`) paths

#### Scenario: Suppress co-spouse remarriage detours
- **WHEN** two spouses share a partner across remarriages or concurrent active unions
- **THEN** the solver MUST suppress `spouse -> spouse` detours between them

#### Scenario: Bound 2-affinal-hop traversal strictly to 3 hops
- **WHEN** two people are connected solely by a `3`-hop `spouse -> sibling -> spouse` path vs. a `4`-hop path containing `2` `spouse` hops
- **THEN** the solver MUST return the `3`-hop path in Tier 4 and MUST return an empty path list for the `4`-hop `2`-affinal-only connection

#### Scenario: Resolve married-in Periyamma, Chithi, and Anni without sibling-up detours
- **WHEN** a user queries paths from ego to father's brother's wife (*Periyamma* / *Chithi*) or brother's wife (*Anni*) in a family with siblings
- **THEN** the solver MUST return direct canonical paths without emitting redundant `Sibling's Father/Mother's ...` roundabout detours

#### Scenario: Handle disconnected or distant relatives
- **WHEN** two people have no connecting simple path within `8` hops (with `<= 2` affinal hops at `<= 3` hops and `<= 1` affinal hop at `4..8` hops)
- **THEN** the solver MUST return an empty path list without error

### Requirement: Deterministic Seniority Resolution
The system SHALL resolve sibling seniority via ordered `childIds` when `birthOrderKnown` is `true`, partial date comparison otherwise, and `"unknown"` when dateless, and SHALL resolve `parentVsTargetSeniority` on `4`-hop parallel aunt/uncle paths strictly from the cousin's vs. ego's parent's `birthDate`.

#### Scenario: Resolve seniority from birth order without birth dates
- **WHEN** two siblings share a parent union with `birthOrderKnown=true` and neither has a `birthDate`
- **THEN** earlier index in `childIds` MUST resolve as `elder` and later index as `younger`

#### Scenario: Fall back to unknown for dateless cross-union half-siblings
- **WHEN** two half-siblings belong to different parent unions and lack comparable `birthDate` years
- **THEN** seniority MUST resolve deterministically as `"unknown"` rather than guessing from UUIDs

#### Scenario: Resolve 4-hop parallel aunt/uncle seniority strictly from parent vs cousin birth dates
- **WHEN** ego queries a father's parallel male cousin (or mother's parallel female cousin) and either the parent or the cousin lacks a comparable `birthDate` even though grandparent sibling birth order is known
- **THEN** `parentVsTargetSeniority` MUST resolve as `"unknown"` and `ta-IN` MUST emit `Periyappa / Chithappa` (or `Periyamma / Chithi`) with `fallbackApplied=true`

### Requirement: Four-Tier Precedence and Multi-Path Deduplication
The system SHALL rank resolved paths by Tier 1 direct 1-hop links (`spouse`, `parent`, `child`, `sibling`), then Tier 2 shortest consanguineal paths (`affinalHopCount == 0`), then Tier 3 `1`-affinal paths (`affinalHopCount == 1`), then Tier 4 `2`-affinal paths (`affinalHopCount >= 2`, `hopCount <= 3`), breaking ties within identical `(tier, hopCount)` groups by canonical kinship hop shape (including `spouse -> sibling -> spouse`, `up -> up -> up`, `down -> down -> down`, `up -> up -> sibling -> down`, and `up -> sibling -> down -> down`) before lexicographical signature so both `solve_kinship_paths` and `solve_primary_paths_from_ego` maintain exact parity, and deduplicating identical rendered labels to the lowest hop count.

#### Scenario: Rank uncle-niece marriage paths consistently
- **WHEN** maternal uncle and elder sister's daughter are partners in an active union
- **THEN** the primary label MUST be the direct spouse label and secondary paths MUST include `"also Maama / மாமா (Mother's Brother)"`

#### Scenario: Prefer canonical Maama Magan over stepped half-sibling detour at tied 3 hops
- **WHEN** ego and a maternal cross-cousin (*Maama Magan*) are connected by both `up -> sibling -> down` (`Maama Magan / மாமா மகன்`) and a tied 3-hop `sibling -> down -> sibling` path through an uncle–niece remarriage
- **THEN** both `solve_kinship_paths(ego, target)[0]` and `solve_primary_paths_from_ego(graph, ego)[target]` MUST rank `Maama Magan / மாமா மகன்` primary with `fallbackApplied=false`, keeping the stepped half-sibling label as a secondary path

#### Scenario: Rank 1-affinal Tier 3 strictly ahead of 2-affinal Tier 4
- **WHEN** ego and target are connected by both a `5`-hop `1`-affinal path and a `3`-hop `2`-affinal path
- **THEN** both `solve_kinship_paths(ego, target)[0]` and `solve_primary_paths_from_ego(graph, ego)[target]` MUST rank the Tier 3 `1`-affinal path primary ahead of the Tier 4 `2`-affinal path

### Requirement: Bilingual ta-IN Kinship Pack and Fallbacks
The system SHALL support `en-generic` and `ta-IN` (`Romanized / தமிழ்` with English gloss) across the expanded Tamil lexicon (`Sagalai`/`Orappadi`, `Kollu`, and `4`-hop parallel aunts/uncles with reciprocal labels), preserving exact lineage chains in `englishGloss` and locking primary `ta-IN` labels.

#### Scenario: Toggle between English and bilingual Tamil labels
- **WHEN** a caller queries kinship with `pack=ta-IN` for father's elder brother vs. mother's brother
- **THEN** the response MUST return `Periyappa / பெரியப்பா` and `Maama / மாமா` with structured romanized, Tamil script, and English gloss fields

#### Scenario: Format symmetric Sagalai and Orappadi while guarding non-matches
- **WHEN** a male ego queries his wife's sister's husband or a female ego queries her husband's brother's wife
- **THEN** `ta-IN` MUST return symmetric `Sagalai / சகலை` and `Orappadi / ஓரப்படி` (`fallbackApplied=false`), whereas wife's brother's wife, husband's sister's husband, or unknown/non-binary/same-sex ego MUST return a descriptive English fallback (`fallbackApplied=true`)

#### Scenario: Format 3-generation Kollu direct labels and neutral fallbacks
- **WHEN** a caller queries a 3-hop `up -> up -> up` or `down -> down -> down` chain
- **THEN** binary-gender paths MUST render `Kollu Thatha / கொள்ளுத் தாத்தா`, `Kollu Paati / கொள்ளுப் பாட்டி`, `Kollu Peran / கொள்ளுப் பேரன்`, or `Kollu Pethi / கொள்ளுப் பேத்தி` (`en-generic`: `Great-Grandfather`, etc.) with exact lineage chain in `englishGloss`, and any `unknown`/`non_binary` hop MUST emit `Great-Grandparent` or `Great-Grandchild` with `fallbackApplied=true` and exact chain in `englishGloss`

#### Scenario: Format 4-hop parallel classificatory aunts/uncles and locked reverse labels
- **WHEN** a caller queries a parent's parallel cousin (`up -> up -> sibling -> down` with matching grandparent and grandparent-sibling genders) or its reverse (`up -> sibling -> down -> down` with matching parent and parent-sibling genders)
- **THEN** forward paths MUST render `Athai / அத்தை`, `Maama / மாமா`, `Periyappa`/`Chithappa`, or `Periyamma`/`Chithi` (friendly `en-generic` titles such as `Father's Cousin (Aunt)` and exact chain in `englishGloss`), reverse paths MUST render `Marumagan / மருமகன்` / `Marumagal / மருமகள்` from `Athai`/`Maama` and `Cousin's Son` / `Cousin's Daughter` fallback from `Periyappa`/`Chithappa`/`Periyamma`/`Chithi`, and parent's cross-cousins MUST fall through to descriptive OOV fallbacks

#### Scenario: Accept extended Sagalai, Orappadi, and Kollu aliases in reverse lexicon
- **WHEN** Stage 2 resolves `sagalai`, `sakalai`, `co-brother`, `orappadi`, `orakathi`, `orapadi`, `oragathi`, `co-sister`, `kollu thatha`, `kollu paati`, `kollu peran`, `kollu pethi`, `great grandfather`, or exact 3-gen possessive phrases
- **THEN** `lookup_relation_term` MUST return the corresponding canonical candidate patterns deterministically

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

### Requirement: Bare Chittapa Spellings, Informal Grandparents, and Tamil Ordinal Modifiers
`REVERSE_KINSHIP_LEXICON` SHALL include missing bare spellings `"chittapa"` and `"chithapa"`, informal English grandparent phrases (`"dad's mother"`, `"dad's father"`, `"mom's mother"`, `"mom's father"`), and Tamil/English ordinal modifiers (`periya`/`elder`, `nadu`/`middle`, `chinna`/`younger`, `kadaisi`/`youngest`) combined with aunts/uncles (`chittapa`, `chithi`, `periyappa`, `periyamma`) and direct siblings/children (`anna`, `akka`, `thambi`, `thangai`, `magan`, `magal`). Unstated-side aunt/uncle ordinal phrases SHALL retain both paternal and maternal candidates.

#### Scenario: Ordinal modifier preserves side ambiguity
- **WHEN** looking up `"nadu chittapa"` or `"kadaisi chithi"` with `side_hint="unknown"`
- **THEN** `lookup_relation_term()` returns both paternal and maternal candidates for deterministic disambiguation

### Requirement: Pattern-Key Registry and Linear Lexicon Pre-Scan
`tamil_pack.py` SHALL export `KINSHIP_PATTERN_BY_KEY`, `ALL_KINSHIP_PATTERN_KEYS`, linear `O(n)` `extract_tamil_ordinal_modifier()`, and linear `O(n)` token-indexed longest-phrase `prescan_kinship_terms()` (supporting `include_basic_direct: bool = True`).

#### Scenario: Pre-scan extracts longest matching phrases in linear time
- **WHEN** `prescan_kinship_terms()` scans a note containing `"nadu chittapa"` and `"mom's mother"`
- **THEN** it returns the matched surface phrases and candidate `patternKey`s without backtracking regexes
