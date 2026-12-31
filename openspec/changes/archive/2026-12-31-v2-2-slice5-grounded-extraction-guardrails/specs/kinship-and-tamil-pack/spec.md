## ADDED Requirements

### Requirement: Bare Chittapa Spellings, Informal Grandparents, and Tamil Ordinal Modifiers
`REVERSE_KINSHIP_LEXICON` SHALL include missing bare spellings `"chittapa"` and `"chithapa"`, informal English grandparent phrases (`"dad's mother"`, `"dad's father"`, `"mom's mother"`, `"mom's father"`), and Tamil/English ordinal modifiers (`periya`/`elder`, `nadu`/`middle`, `chinna`/`younger`, `kadaisi`/`youngest`) combined with aunts/uncles (`chittapa`, `chithi`, `periyappa`, `periyamma`) and direct siblings/children (`anna`, `akka`, `thambi`, `thangai`, `magan`, `magal`). Unstated-side aunt/uncle ordinal phrases SHALL retain both paternal and maternal candidates.

#### Scenario: Ordinal modifier preserves side ambiguity
- **WHEN** looking up `"nadu chittapa"` or `"kadaisi chithi"` with `side_hint="unknown"`
- **THEN** `lookup_relation_term()` returns both paternal and maternal candidates for deterministic disambiguation

### Requirement: Pattern-Key Registry and Linear Lexicon Pre-Scan
`tamil_pack.py` SHALL export `KINSHIP_PATTERN_BY_KEY`, `ALL_KINSHIP_PATTERN_KEYS`, linear `O(n)` `extract_tamil_ordinal_modifier()`, and linear `O(n)` token-indexed longest-phrase `prescan_kinship_terms()`.

#### Scenario: Pre-scan extracts longest matching phrases in linear time
- **WHEN** `prescan_kinship_terms()` scans a note containing `"nadu chittapa"` and `"mom's mother"`
- **THEN** it returns the matched surface phrases and candidate `patternKey`s without backtracking regexes
