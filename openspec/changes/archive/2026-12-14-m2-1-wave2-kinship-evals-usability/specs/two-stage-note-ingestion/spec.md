# Spec Delta

## MODIFIED Requirements

### Requirement: Scoped Stage 1 Extraction Prompt and Flat Schema
Stage 1 extraction SHALL send only the pasted note (`1..8000` UTF-8 bytes in `<USER_NOTE>`), optional `anchorPersonId` summary, and 2–3 synthetic examples—never the full tree—constraining output to flat `Stage1Extraction` fields (`max 40` people, `max 60` claims, `max 20` notes), preserving verbatim Tamil cross-cousin terms, inferring term-implied `gender`, separating residence (`notes`) from *ooru* (`nativePlace`), and avoiding unstated co-parent guesses.

#### Scenario: Default gender to unknown unless stated or term-implied
- **WHEN** a note introduces `"Mani"` or `"Selvam"` without pronouns or gendered kinship terms, OR introduces `"My appa Sundar and my amma Revathi"`
- **THEN** `"Mani"` and `"Selvam"` MUST bind `gender` strictly to `"unknown"`, while `"Sundar"` (`appa`) and `"Revathi"` (`amma`) MUST resolve `gender` to `"male"` and `"female"` respectively

#### Scenario: Separate current residence from ancestral ooru and detect living status
- **WHEN** a note states `"My appa Sundar and my amma Revathi live in Kallakurichi. We are from Madurai."`
- **THEN** Stage 1 MUST set `isLiving=true` and current residence (`"Lives in Kallakurichi"`) in `notes` while reserving `nativePlace="Madurai"` strictly for explicit ancestral/birthplace cues

#### Scenario: Conservative unionType extraction without guessing status on unstated parent couples
- **WHEN** a note states `"Karthik and his wife Meena"` versus `"My appa Sundar and my amma Revathi"`
- **THEN** `"wife"` MUST yield `unionType="marriage"` with `unionStatus="unknown"` unless status is stated, while unstated parent couples MUST NOT invent `unionStatus="active"`

#### Scenario: Preserve verbatim Tamil cross-cousin terms without translation
- **WHEN** a note states `"En anna Vignesh avaroda athai magal Swathi ah marriage pannar"` or uses `maama magan`, `maama magal`, `athai magan`, or `athai magal`
- **THEN** Stage 1 MUST emit `claimKind="kinship_term"` with the verbatim Tamil cross-cousin `relationTerm` rather than inventing an intermediate placeholder or translating into English

#### Scenario: Avoid guessing unstated co-parent edges in multi-spouse narratives
- **WHEN** a note names a grandfather with two wives (`Parvathi` and `Valliammai`) and states only `"En appa Murugan Parvathi oda son. En chithappa Ganesh Valliammai oda son."` without explicitly stating the grandfather as co-parent
- **THEN** Stage 1 expectations and extraction MUST record only the stated `parent_of` edges rather than guessing unstated co-parent edges

#### Scenario: Preserve chained relationship phrases via intermediate placeholders
- **WHEN** a note states `"my chithi's husband Ramesh"` relative to an anchor person
- **THEN** Stage 1 MUST emit an intermediate `isPlaceholderHint=true` person linked via verbatim `relationTerm="chithi"` and a direct `spouse_of` claim (`unionType="marriage"`) to `Ramesh`
