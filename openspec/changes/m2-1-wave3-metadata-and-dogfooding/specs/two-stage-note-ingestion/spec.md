## MODIFIED Requirements

### Requirement: Scoped Stage 1 Extraction Prompt and Flat Schema
Stage 1 extraction SHALL send only the pasted note (`1..8000` UTF-8 bytes in `<USER_NOTE>`), optional `anchorPersonId` summary, and 2–3 synthetic examples—never the full tree—constraining output to flat `Stage1Extraction` fields (`max 40` people, `max 60` claims, `max 20` notes), preserving verbatim Tamil cross-cousin terms, inferring term-implied `gender` (including deterministic single-gender inference for unambiguous gendered kinship terms whose lexicon candidates agree on one binary gender), separating residence (`notes`) from *ooru* (`nativePlace`), and avoiding unstated co-parent guesses.

#### Scenario: Infer deterministic gender for branch-ambiguous single-gender kinship terms
- **WHEN** a note links a person with `gender="unknown"` via a `kinship_term` claim whose full `REVERSE_KINSHIP_LEXICON` candidates all share a single binary gender (e.g., `maama`, `periyappa`, `chithappa`, `thatha`, `uncle`, `machan`, `brother-in-law`, `marumagan` → `"male"`; `chithi`, `periyamma`, `athai`, `maami`, `paati`, `aunt`, `sister-in-law`, `marumagal` → `"female"`)
- **THEN** `Stage1Extraction` MUST fill `gender` deterministically using non-mutating `model_copy(update=...)` even while Stage 2 branch ambiguity remains unresolved, while keeping neutral (`cousin`), unmapped (`sammandhi`), conflicting multi-claim, and unisex name-only (`Mani`, `Selvam`, `Priya`) entries `"unknown"` and preserving Stage 2 `PersonInlineOverride` precedence

### Requirement: Deterministic Stage 2 Term Lookup and Ambiguity Blocking
Stage 2 compilation SHALL resolve verbatim `relationTerm` claims (including regional Tanglish variants like `thai maama`, `maami`, `athaan`, `maapillai`) deterministically against the canonical kinship dictionary, emitting candidate branch choices for multi-branch terms and `WARN_UNMAPPED_KINSHIP_TERM` for unrecognized terms, and SHALL prune unlinked `isPlaceholderHint=true` nodes (and dependent non-kinship claims referencing them) when every `kinship_term` claim referencing the placeholder is explicitly skipped.

#### Scenario: Prune unlinked skipped-term placeholder nodes and their dependent links
- **WHEN** an unlinked `isPlaceholderHint=true` person (`tempId` not in `entityLinks`) has one or more `kinship_term` claims and the user selects `"Skip this claim"` for all of them
- **THEN** Stage 2 MUST omit that placeholder and any dependent direct claims referencing it from the materialized proposal while keeping the skipped ambiguity item visible (reversible) and preserving explicitly linked placeholders
