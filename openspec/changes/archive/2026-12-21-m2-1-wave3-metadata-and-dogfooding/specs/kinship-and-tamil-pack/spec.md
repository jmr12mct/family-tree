## MODIFIED Requirements

### Requirement: Three-Tier Precedence and Multi-Path Deduplication
The system SHALL rank resolved paths by Tier 1 direct 1-hop links (`spouse`, `parent`, `child`, `sibling`), then Tier 2 shortest consanguineal paths (`affinalHopCount == 0`), then Tier 3 affinal paths (`affinalHopCount == 1`), breaking ties within identical `(tier, hopCount)` groups by canonical kinship hop shape before lexicographical signature so both `solve_kinship_paths` and `solve_primary_paths_from_ego` maintain exact parity, and deduplicating identical rendered labels to the lowest hop count.

#### Scenario: Prefer canonical Maama Magan over stepped half-sibling detour at tied 3 hops
- **WHEN** ego and a maternal cross-cousin (*Maama Magan*) are connected by both `up -> sibling -> down` (`Maama Magan / மாமா மகன்`) and a tied 3-hop `sibling -> down -> sibling` path through an uncle–niece remarriage
- **THEN** both `solve_kinship_paths(ego, target)[0]` and `solve_primary_paths_from_ego(graph, ego)[target]` MUST rank `Maama Magan / மாமா மகன்` primary with `fallbackApplied=false`, keeping the stepped half-sibling label as a secondary path
