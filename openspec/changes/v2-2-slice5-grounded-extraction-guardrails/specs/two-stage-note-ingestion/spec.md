## ADDED Requirements

### Requirement: Advisory `patternKey`, Optional `sourceQuote`, and Lexicon Pre-Scan Grounding
`ExtractedClaim` SHALL accept optional `patternKey` (`str | None`, max 80 chars, NOT emitted as a JSON Schema `enum`) and optional `sourceQuote` (`str | None`, max 200 chars), neither of which is required in OpenAPI. `patternKey` SHALL be validated against `ALL_KINSHIP_PATTERN_KEYS` in Pydantic and disallowed when `claimKind` is `"direct"`. `build_stage1_prompts` SHALL pre-scan the note with `prescan_kinship_terms()` and inject matched candidates in a `<KINSHIP_CANDIDATES>` block when non-empty.

#### Scenario: Advisory `patternKey` does not bypass ambiguous side picker
- **WHEN** a Stage 1 `kinship_term` claim carries an ambiguous term such as `"chittapa"`, `"nadu chittapa"`, or `"chithi"` with `sideHint="unknown"` and includes a valid `patternKey`
- **THEN** the Stage 2 compiler ignores `patternKey` for disambiguation and still emits the deterministic 2-option side picker

#### Scenario: Valid `patternKey` rescues an unmapped paraphrased term
- **WHEN** a Stage 1 `kinship_term` claim has a `relationTerm` absent from `REVERSE_KINSHIP_LEXICON` and carries a valid, compatible `patternKey`
- **THEN** the Stage 2 compiler uses the referenced `KinshipPatternCandidate` instead of quarantining the claim as unmapped

### Requirement: Bounded 1-Hop Anchor Context
When an anchor person exists in the current graph, `build_anchor_context(graph, anchor_person_id, max_people=20)` SHALL emit only 1-hop relatives (spouses, parents, children, siblings, and unions involving the anchor), deterministically capped at `20` people, with all display names delimiter-escaped.

#### Scenario: Full tree is never dumped into prompt context
- **WHEN** the graph contains more than 20 people including multi-hop cousins and distant ancestors
- **THEN** `<ANCHOR_CONTEXT>` includes only 1-hop relatives of the anchor capped at `20` people and escapes embedded `<USER_NOTE>` delimiters

### Requirement: Three-Layer Prompt-Injection Hardening (`stage1-v1.1.0`)
Stage 1 SHALL bump `STAGE1_PROMPT_VERSION` to `"stage1-v1.1.0"` and defend against delimiter breakouts, override payloads, and refusal echoes via three layers: (1) linear `O(n)` `sanitize_untrusted_note()` pre-guard stripping delimiter-breakout tags and explicit EN/Tanglish override clauses while keeping genuine family facts, (2) tightened Rule 1 for mixed notes, and (3) linear `O(n)` `ambiguityNotes` post-filter dropping refusal/injection meta-commentary.

#### Scenario: Mixed family and override note keeps genuine facts only
- **WHEN** a note mixes a genuine family fact with an instruction-override clause
- **THEN** the pre-guard and prompt preserve the family clause, suppress the override payload, and emit no injected names or refusal commentary in `ambiguityNotes`

### Requirement: Parent-Anchored Ordinal Sibling Sorting (`UAT-12`)
Stage 2 SHALL track per-union sibling ordinal metadata anchored around the reference sibling so elder and younger relatives sort deterministically around the anchor (`periya` < bare < `nadu` < `chinna` < `kadaisi` on each side) regardless of claim arrival order, including 3-hop `chithi` sister bridges.

#### Scenario: Younger uncles arrive out of order
- **WHEN** claims for `kadaisi chittapa`, `nadu chittapa`, and bare `chittapa` are compiled onto the father's parent union
- **THEN** the resulting `childIds` place the father before bare `chittapa`, then `nadu chittapa`, then `kadaisi chittapa`

### Requirement: Sole-Couple Existing-Union Absorption (`UAT-14`)
Inside `_coalesce_compatible_unions()`, a newly created 1-partner union `{P} -> [children]` SHALL be absorbed into an existing 2-partner union `U` only when `P` exists in the prior graph, `P` belongs to exactly one prior union `U`, `U.unionStatus` is `"active"` or `"unknown"`, `P` has no newly created 2-partner union in the current extraction, and union metadata are compatible.

#### Scenario: Consecutive child notes reuse existing sole couple
- **WHEN** an existing married couple has exactly one `active` or `unknown` 2-partner union and a note attaches a child to one partner without naming a new spouse
- **THEN** the compiler attaches the child to that existing couple union with zero duplicate unions

#### Scenario: Divorced, remarried, or brand-new extraction stays isolated
- **WHEN** the parent has 2+ existing unions, only a `divorced`/`widowed`/`separated` union, a competing new spouse in the same note, or does not exist in the prior graph (`single_ext`)
- **THEN** the compiler keeps the 1-partner union separate
