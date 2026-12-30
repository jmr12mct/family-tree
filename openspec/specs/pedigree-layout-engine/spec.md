# pedigree-layout-engine Specification

## Purpose

Defines the pure deterministic bipartite pedigree layout engine (`US-103`, `ADR-002`) guaranteeing zero overlaps, vertical parent-before-child monotonicity, sibling birth-order preservation, and 8-topology automated verification.

## Requirements

### Requirement: Pure Deterministic Layout Contract
The layout engine SHALL synchronously map any valid `FamilyGraph` to deterministic top-left coordinates rounded to `0.01 px` with `24 px` canvas padding, producing bit-identical output across repeated calls and arbitrarily reordered input arrays.

#### Scenario: Guarantee input-order independence
- **WHEN** `computeFamilyLayout` is invoked on the same graph with reversed or shuffled `people[]` and `unions[]` arrays
- **THEN** the returned nodes, edges, and bounds MUST be bit-identical

#### Scenario: Handle empty and single-person graphs cleanly
- **WHEN** `computeFamilyLayout` is invoked on an empty graph (`0` people) or a single-person graph (`1` person)
- **THEN** it MUST return empty layout geometry for `0` people and a single centered card with `24 px` padding for `1` person

### Requirement: Fixed Bounding Boxes and Zero-Overlap Invariant
The layout engine SHALL assign fixed bounding boxes (`180x76 px` for standard `Person`, `150x52 px` for `isPlaceholder=true`, `16x16 px` for `Union` hubs) and guarantee zero bounding-box overlaps with horizontal gutters of at least `32 px` inside components and `48 px` between disconnected components.

#### Scenario: Enforce zero overlaps across dense and disconnected trees
- **WHEN** layout runs on a large sibling group (`>= 6` siblings), a 180-person multi-generation graph, or a disconnected forest with placeholders
- **THEN** no two card or union hub bounding boxes MUST overlap and minimum horizontal separation MUST be preserved

### Requirement: Parent-Before-Child Monotonicity and Connected Edges
Every union hub SHALL be positioned strictly below all of its partner cards and strictly above all of its child cards (`y_parent + height_parent < y_child`), with valid connected `partner-to-union` and `union-to-child` edge geometry for every link.

#### Scenario: Maintain monotonic vertical flow across multi-generation diamonds
- **WHEN** layout runs on 3-generation trees, cross-cousin diamonds, or consecutive uncle-niece diamonds
- **THEN** every parent card MUST sit strictly above its union hub and every child card MUST sit strictly below that union hub, with every edge anchored to its source and target nodes

### Requirement: Sibling Birth-Order Preservation
Whenever `Union.birthOrderKnown` is `true`, the layout engine SHALL position that union's children strictly left-to-right (`x_center(child[i]) < x_center(child[j])` for `i < j`); when `false`, it SHALL use deterministic ID-sorted tie-breaking.

#### Scenario: Preserve birth order across non-alphabetical IDs and collateral unions
- **WHEN** a union has `birthOrderKnown=true` with non-alphabetical `childIds` or when an uncle sibling is pulled into a lower generation row
- **THEN** the left-to-right horizontal order of all children MUST strictly match `Union.childIds`

### Requirement: Best-Effort Spouse Alignment and Cross-Row Spouse Edges
The layout engine SHALL align spouses onto the same horizontal row whenever acyclic ancestry permits and emit valid cross-row spouse edges without breaking vertical monotonicity when reciprocal inter-generational collateral unions prevent exact row equality.

#### Scenario: Align single uncle-niece spouses and handle reciprocal diamonds gracefully
- **WHEN** layout runs on a single or consecutive uncle-niece union (`T7a`/`T7b`) versus a reciprocal collateral diamond (`T7c`)
- **THEN** partners MUST share the same row in `T7a`/`T7b`, and `T7c` MUST emit valid cross-row partner edges with zero `y_parent < y_child` violations

### Requirement: Canonical 8-Topology Automated Verification
The frontend test suite SHALL automatically verify zero overlaps, strict `y_parent < y_child` monotonicity, connected edges, birth-order preservation, and shuffled-input determinism across all 8 canonical topologies (`T1`–`T8` + 180-person scale fixture) without CI wall-clock timing gates.

#### Scenario: Run layout invariant suite in CI
- **WHEN** the frontend test suite executes on any commit
- **THEN** all 13 canonical topology and scale fixtures MUST pass every hard layout invariant deterministically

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
