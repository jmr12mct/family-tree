# ADR-002: Deterministic Layout Engine Selection

| Field | Value |
|---|---|
| **Status** | Accepted |
| **Date** | 2026-12-07 |
| **Milestone** | Milestone 1 (v1 / Lean Core Tree MVP — `US-103`) |
| **Related Docs** | [`AGENTS.md`](../../AGENTS.md) · [`docs/PRD.md`](../PRD.md) · [`ADR-001`](ADR-001-domain-invariants-storage-and-api.md) · [`docs/adr/README.md`](README.md) |

---

## 1. Context & Requirements (`US-103`)

The frontend (`React` + `Vite` + TypeScript) requires a **pure, deterministic layout engine** strictly decoupled from UI rendering (`Domain Schema` → `Graph & Invariant Engine` → `Pure Layout Engine` → `UI Renderer`) that:

1. **Enforces hard geometric & genealogical invariants:**
   - Zero bounding-box overlaps across all person cards, placeholder cards, and union hubs (`minGutter > 0 px`).
   - Strict vertical parent-before-child monotonicity (`y_parent + height_parent < y_child`, mediated cleanly through each union hub).
   - Strict left-to-right sibling birth-order preservation (`x(child[i]) < x(child[j])` for `i < j`) whenever `Union.birthOrderKnown === true`.
   - Bit-identical deterministic output regardless of input array ordering (`people[]` / `unions[]` order).
2. **Handles all 8 canonical topologies (`docs/PRD.md` `US-103`):** empty/single node, minimal couple/trio, 3-generation tree, large sibling group (`>= 6` siblings), remarriages & concurrent active unions, same-generation cross-cousin diamonds, single/consecutive/reciprocal inter-generational collateral unions (uncle–niece diamonds), and disconnected forests with `isPlaceholder=true` parents.
3. **Meets performance budget:** `< 250 ms` warm p95 on `150–200` people without requiring Web Workers in M1.

---

## 2. Benchmark Spike Methodology

A throwaway Node.js ESM benchmark spike (run outside the repository in scratch on **Node `v24.19.0`**, Windows x64) evaluated three candidate DAG layout libraries installed at exact versions:
- **`elkjs@0.12.2`** (`elkjs/lib/elk.bundled.js`) — tested in three configurations:
  1. `elk_default_order` (`NODES_AND_EDGES` model order)
  2. `elk_force_model_order` (`crossingMinimization.forceNodeModelOrder: true`)
  3. `elk_topo_ordered` (topological DFS node/edge order preserving `birthOrderKnown` + `crossingCounterNodeInfluence: 0.5`)
- **`@dagrejs/dagre@3.1.4`** — `network-simplex` ranker (`TB`, `nodesep: 32`, `ranksep: 56`)
- **`d3-dag@2.0.0`** — tested in two configurations:
  1. `d3_dag_sugiyama` (stock `layeringSimplex` + `decrossTwoLayer(twolayerAgg)` + `coordSimplex`)
  2. `d3_dag_pedigree` (`d3-dag` Sugiyama with a custom pedigree-aware layering alignment pass and constrained two-layer decrossing operator)

### 2.1 Bipartite Graph Model & Fixed Dimensions
Every candidate consumed the identical `ADR-001` `FamilyGraph` transformed into a bipartite DAG (`partner → unionHub → child`):
- **Standard `Person` card:** `180 × 76 px`
- **Placeholder `Person` card (`isPlaceholder: true`):** `150 × 52 px`
- **Union Hub node:** `16 × 16 px`
- **Minimum spacing:** `32 px` horizontal gutter (`48 px` between disconnected components), `56 px` vertical layer gap.

### 2.2 Test Topologies (`13` Fixtures Covering All `8` Canonical Cases + Scale)
- `T1_empty` (0 people), `T1_single` (1 person)
- `T2_couple` (2 partners, 0 children), `T2_trio` (2 partners, 1 child)
- `T3_three_gen` (3 generations with deliberate non-alphabetical `childIds` to catch accidental ID sorting)
- `T4_large_siblings` (8 ordered siblings, 3 married with children)
- `T5_remarriage_concurrent` (concurrent active unions + divorced→remarried same couple + half-siblings)
- `T6_cross_cousin_diamond` (same-generation cross-cousin marriage)
- `T7a_uncle_niece` (single maternal uncle–niece marriage)
- `T7b_consecutive_collateral` (2 consecutive generations of uncle–niece marriages)
- `T7c_reciprocal_collateral` (true reciprocal inter-generational diamond where exact same-row spouse alignment for both unions is mathematically impossible)
- `T8_forest_placeholders` (3 disconnected components: placeholder father, single-parent union, detached individual)
- `B180_scale` (deterministic 180-person multi-generation Tamil-topology tree combining remarriages, concurrent unions, ordered sibling groups, placeholders, cross-cousin & uncle–niece diamonds, and 2 disconnected branches)

---

## 3. Empirical Benchmark Results

All measurements below are verbatim outputs from the spike runner (each fixture verified for determinism across repeated runs and reversed `people[]`/`unions[]` array inputs; latency measured on `B180_scale` with 1 cold run, 5 warmups, and 30 timed runs):

| Candidate | Overlaps | `y` Violations | Edge Violations | Birth-Order Violations | Shuffled-Input Deterministic | Total Crossings (All 13) | `B180` Crossings | `T7a`/`T7b` Same-Row Spouse % | `B180` Same-Row Spouse % (Avg Gap) | `B180` Cold / Warm p50 / Warm p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `elk_default_order` | 0 | 0 | 0 | **18** *(FAIL)* | Yes | 20 | 17 | 66.7% / 60% | 90.6% (411.3 px) | 122.09 / 113.80 / 134.95 ms |
| `elk_force_model_order` | 0 | 0 | 0 | **6** *(FAIL)* | Yes | 1,400 | 1,389 | 66.7% / 60% | 90.6% (4,532.7 px) | 182.15 / 182.40 / 226.68 ms |
| `elk_topo_ordered` | 0 | 0 | 0 | **2** *(FAIL)* | Yes | 580 | 572 | 66.7% / 60% | 90.6% (8,563.9 px) | 3,942.70 / 3,754.53 / **4,253.87 ms** *(FAIL)* |
| `dagre` | 0 | 0 | 0 | **14** *(FAIL)* | Yes | 75 | 71 | 100% / 100% | 100% (440.5 px) | 36.18 / 34.49 / 39.68 ms |
| `d3_dag_sugiyama` *(stock)* | 0 | 0 | 0 | **44** *(FAIL)* | Yes | 8 | 7 | 66.7% / 60% | 98.1% (143.0 px) | 44.75 / 38.30 / 49.07 ms |
| **`d3_dag_pedigree`** *(winner)* | **0** | **0** | **0** | **0** *(PASS)* | **Yes** | **13** | **10** | **100% / 100%** | **100% (188.9 px)** | **39.39 / 41.75 / 69.85 ms** *(PASS)* |

### Key Empirical Findings
1. **Why stock graph libraries fail `US-103` out of the box:** General-purpose DAG engines (`elkjs`, `dagre`, stock `d3-dag`) freely permute siblings during crossing minimization (`14`–`44` birth-order violations). Forcing ELK model order (`forceNodeModelOrder`) still failed on cross-layer uncle–niece topologies (`T7a`/`T7b`) while exploding `B180` crossings to `1,389` and stretching canvas width to `25,910 px`; ELK with topological model ordering blew `B180` warm p95 to `4,253.87 ms` (`17×` over budget).
2. **Why `d3_dag_pedigree` won decisively:**
   - **Only candidate with `0` violations across every hard invariant**, including `0` birth-order violations on `T3` (non-alphabetical IDs), `T4` (8 siblings), `T5`, `T7a`, `T7b`, `T7c`, `T8`, and `B180_scale`.
   - **Superior Dravidian / Tamil alignment:** Pulling un-anchored/older-branch partners bottom-up toward their partner union hub achieves **100% same-row spouse alignment** on `T7a` (uncle–niece), `T7b` (consecutive uncle–niece), `T8` (placeholder spouses centered vertically), and `B180_scale` (avg partner gap `188.9 px` vs. `440.5 px` in `dagre`), while gracefully settling at `75%` on mathematically impossible reciprocal diamonds (`T7c`) without breaking `y_parent < y_child`.
   - **Ultra-low crossings & fast synchronous execution:** `10` total crossings on the 180-person tree (vs. `71` in `dagre`, `572`–`1,389` in model-ordered `elkjs`) at **`69.85 ms` warm p95** (`3.5×` under the `250 ms` PRD budget) with a **synchronous, pure TypeScript API** and no bundle bloat from Java/GWT-transpiled ELK.

---

## 4. Decision — Adopt `d3-dag` (`v2.0.0`) with Pedigree Layering & Constrained Decrossing

Adopt **`d3-dag` (`^2.0.0`)** configured with our custom pedigree-aware Sugiyama pipeline (`d3_dag_pedigree`) inside `frontend/src/layout/`:

### 4.1 Algorithm Specification (`frontend/src/layout/`)
1. **Canonical Normalization & Component Splitting:**
   - Sort `people` and `unions` deterministically by `id` before graph construction (guaranteeing input-array-order independence).
   - Build bipartite nodes (`person` / `placeholder` / `union` hub) and directed edges (`partner → union`, `union → child`, emitting `childIds` in exact array order when `birthOrderKnown === true` and `id`-sorted order otherwise).
   - Partition into connected components deterministically (`splitComponents`), packing components left-to-right with `48 px` gutter. Single-node components lay out directly without invoking simplex.
2. **Pedigree Layering (`pedigreeLayering`):**
   - Run `layeringSimplex()` to assign initial compact integer layers minimizing total edge span.
   - Perform one bottom-up topological pass over `person` nodes with outgoing partner edges: pull `node.y` down to `min(child.y - sep(node, child))` when strictly greater than `node.y` (aligning uncle–niece and cross-generation spouses onto the partner's row whenever acyclic ancestry permits, while never violating `y_parent < y_child`).
3. **Birth-Order-Preserving Decrossing (`pedigreeDecross`):**
   - Initialize layer ordering with `decrossTwoLayer().order(twolayerAgg())`.
   - Run 2 deterministic top-down constrained barycenter sweeps:
     - Re-enforce `birthOrderKnown === true` relative slot order per parent union across **both** real person nodes (`role === "node"`) and long-edge dummy nodes (`role === "link"`), so cross-generation siblings (e.g., `sis` and `uncle` in `T7a`) keep their left-to-right birth order intact.
     - Nudge unparented single-union spouses immediately adjacent to their co-partner when sharing a layer, followed by immediate birth-order slot re-enforcement.
   - Run a final birth-order slot-order pass across all layers before `coordSimplex()`.
4. **Coordinate Assignment & Output Contract:**
   - Run `coordSimplex()` with `nodeSize((n) => [n.data.width + 32, n.data.height + 56])`.
   - Normalize all output coordinates to top-left `(x, y)` with `24 px` canvas padding, rounded deterministically to `0.01 px`.

### 4.2 Fixed Bounding Boxes & Cross-Row Spouse Rendering
- **Fixed Dimensions (matching rendered React card DOM with CSS `text-overflow: ellipsis`):**
  - Standard `Person` card: `180 × 76 px`
  - `isPlaceholder=true` node: `150 × 52 px` (compact placeholder styling per `US-104`)
  - `Union` hub: `16 × 16 px`
- **Cross-Row Spouse Edges (`T7c` Reciprocal Diamonds):** The UI renderer draws smooth orthogonal/bezier edges connecting each partner's edge anchor to their `Union` hub regardless of whether partners share the exact same `y` coordinate—never assuming `p1.y === p2.y`.

### 4.3 Mandatory `vitest` CI Invariant Gate
The frontend test suite (`frontend/src/layout/__tests__/`) must assert on every commit across all 8 canonical topologies + reversed-input determinism checks:
- `overlaps === 0` (`minGutter >= 32 px` on multi-node layouts)
- `y_parent + height_parent < y_child` for all parent–child pairs (and hub monotonic between partners and children)
- `x_center(child[i]) < x_center(child[j])` for all `i < j` when `birthOrderKnown === true`
- `100%` bit-identical JSON across repeated calls and shuffled input array order
- *(No CI wall-clock timing assertion, per `docs/PRD.md` `US-103`.)*

---

## 5. Consequences & Trade-Offs

- **Positive:**
  - Pure, synchronous TypeScript module with zero Web Worker overhead and zero GWT/Java-transpiled bundle weight (`elkjs`).
  - Only layout strategy empirically verified at `0` overlaps, `0` `y`-violations, `0` birth-order violations, and `< 70 ms` p95 on `180` nodes.
  - Cleanly isolates `d3-dag` behind `computeFamilyLayout(graph): LayoutResult` so UI components never import `d3-dag` directly.
- **Accepted Trade-Offs:**
  - `d3-dag@2.0.0` targets Node `>= 22.12` / modern ESM browsers (`Vite` + `vitest`), matching our Node 24 toolchain (`ADR-001` §6.2).
  - Adding custom `pedigreeLayering` (~25 lines) and `pedigreeDecross` (~90 lines) adds modest, well-isolated complexity inside `frontend/src/layout/`—justified because every off-the-shelf library failed `birthOrderKnown` in testing.
- **Status & Next Gate:** `ADR-002` was accepted by the owner on `2026-12-07`. Both M1 ADRs (`ADR-001` and `ADR-002`) are now Accepted; next step is initializing **OpenSpec (`openspec/`)** proposals for Milestone 1 (`US-101`–`US-106`).
