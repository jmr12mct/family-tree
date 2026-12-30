# pedigree-layout-engine Delta Specification

## ADDED Requirements

### Requirement: Same-Row Couple-Unit Grouping and Deterministic Partner Order
Across every layout layer (`0..layers.length - 1`), the layout engine SHALL group spouses into atomic horizontal couple units only when both partners are real person nodes on that exact layer, ordering 1-to-1 opposite-gender couples strictly male-left / female-right (stable ID tie-break otherwise) and centering multi-spouse clusters on the shared partner (`Spouse 1 — Shared — Spouse 2`, ordered by earliest `startDate`, `union.id`, then spouse `id`).

#### Scenario: Keep Gen-3 opposite-gender couple order stable across graph mutations
- **WHEN** a 3-generation tree contains a Gen-3 opposite-gender couple whose male partner ID is lexicographically greater than the female partner ID, and new relatives are subsequently added in Gen 2, Gen 3, or Gen 4
- **THEN** the male partner MUST remain strictly left of and horizontally adjacent to the female partner after every mutation step

#### Scenario: Enforce male-left / female-right on Layer 0 and cross-cousin diamonds
- **WHEN** layout runs on top-generation couples (`layer 0`), same-row cross-cousin diamonds (`T6`), or single/consecutive uncle-niece unions (`T7a`/`T7b`)
- **THEN** every 1-to-1 same-row opposite-gender couple MUST place the male card left of the female card without violating `y_parent < y_child`, `birthOrderKnown`, or zero-overlap invariants

#### Scenario: Center shared partner in multi-spouse same-row clusters
- **WHEN** one person shares the same layout row with two partners (remarriage or concurrent unions)
- **THEN** the shared partner MUST sit between the two spouses ordered by earliest union `startDate` then `union.id` then spouse `id`

#### Scenario: Skip cross-row unions and split double-crossed sibling-exchange cycles
- **WHEN** reciprocal inter-generational unions (`T7c`) place partners on different rows OR two `birthOrderKnown` unions form a unit-level ordering cycle
- **THEN** cross-row unions MUST remain untouched vertically (preserving `y_parent < y_child`), and only cycle-participating couple units MUST split so `birthOrderKnown` left-to-right ordering remains strictly satisfied

#### Scenario: Compute couple-unit barycenter from parented members first
- **WHEN** a same-row couple unit contains one parented partner and one unparented married-in spouse
- **THEN** the unit's horizontal barycenter MUST use the parented member's previous-layer index first, falling back to normalized next-layer positions only when no member has parents on the previous layer
