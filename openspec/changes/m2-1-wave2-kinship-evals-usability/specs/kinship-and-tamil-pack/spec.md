# Spec Delta

## MODIFIED Requirements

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
