## MODIFIED Requirements

### Requirement: Scoped Stage 1 Extraction Prompt and Flat Schema
Stage 1 extraction SHALL send only the pasted note (`1..8000` UTF-8 bytes in `<USER_NOTE>`), optional `anchorPersonId` summary, and 2–3 synthetic examples—never the full tree—constraining output to flat `Stage1Extraction` fields (`max 40` people, `max 60` claims, `max 20` notes), preserving verbatim Tamil cross-cousin terms, inferring term-implied `gender` (including deterministic single-gender inference for unambiguous gendered kinship terms whose lexicon candidates agree on one binary gender), separating residence (`notes`) from *ooru* (`nativePlace`), capturing nicknames (`aliases`) and circa/death years, and avoiding unstated co-parent guesses.

#### Scenario: Infer deterministic gender for branch-ambiguous single-gender kinship terms
- **WHEN** a note links a person with `gender="unknown"` via a `kinship_term` claim whose full `REVERSE_KINSHIP_LEXICON` candidates all share a single binary gender (e.g., `maama`, `periyappa`, `chithappa`, `thatha`, `uncle`, `machan`, `brother-in-law`, `marumagan` → `"male"`; `chithi`, `periyamma`, `athai`, `maami`, `paati`, `aunt`, `sister-in-law`, `marumagal` → `"female"`)
- **THEN** `Stage1Extraction` MUST fill `gender` deterministically using non-mutating `model_copy(update=...)` even while Stage 2 branch ambiguity remains unresolved, while keeping neutral (`cousin`), unmapped (`sammandhi`), conflicting multi-claim, and unisex name-only (`Mani`, `Selvam`, `Priya`) entries `"unknown"` and preserving Stage 2 `PersonInlineOverride` precedence

#### Scenario: Extract aliases, deceased status, residence vs. ooru, and circa dates in Tanglish notes
- **WHEN** a note includes Tanglish cues such as `"veetla Revu nu koopduvanga"`, `"Saudi la work panrar"` with `"ooru Erode"`, `"thavari poittanga"`, or `"around 1955"`
- **THEN** Stage 1 prompts SHALL guide extraction of `aliases[]`, `isLiving=true` with current residence in `notes` (not `nativePlace`), `isLiving=false` / `deathYear`, and `birthCirca=true` without regressing claim F1 or hallucination ceilings
