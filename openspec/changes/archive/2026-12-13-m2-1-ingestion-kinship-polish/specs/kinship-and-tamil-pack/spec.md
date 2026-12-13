# Spec Delta

## MODIFIED Requirements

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
