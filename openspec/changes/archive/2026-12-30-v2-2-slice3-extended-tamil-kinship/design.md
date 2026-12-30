# Design: v2.2.0 Slice 3 — Extended Tamil Kinship

## 1. Zero OpenAPI Breaking Change
`KinshipPath` (`backend/src/familytree/models.py`) is internal to the kinship engine and is never serialized directly in `KinshipBetweenResponse` or `KinshipFromResponse`. Adding:
```python
parentVsTargetSeniority: Seniority = "unknown"
```
with default `"unknown"` keeps all existing API schemas (`backend/openapi.json`, `frontend/src/api/schema.d.ts`) and existing unit test helpers backward-compatible while carrying exact parent-vs-cousin seniority into `format_kinship_path`.

## 2. Solver Architecture (`backend/src/familytree/kinship/path_solver.py`)

### 2.1 Detour Rule 7 (Co-Spouse / Remarriage Suppression)
In `_is_suppressed_detour`:
```python
# 7. No Remarriage / Co-Spouse spouse -> spouse Detour
if prev_hop.edgeType == "spouse" and edge.edgeType == "spouse":
    return True
```
Prevents traversing `Spouse1 -> SharedPartner -> Spouse2` in remarriages or concurrent active unions.

### 2.2 Canonical Multi-Hop Shapes & Four-Tier Precedence
Add 5 canonical shapes to `_CANONICAL_MULTI_HOP_SHAPES`:
- `("up", "up", "up")`
- `("down", "down", "down")`
- `("spouse", "sibling", "spouse")`
- `("up", "up", "sibling", "down")`
- `("up", "sibling", "down", "down")`

Update `_path_sort_key` to 4 tiers:
1. Tier 1: `hopCount == 1`
2. Tier 2: `affinalHopCount == 0`
3. Tier 3: `affinalHopCount == 1`
4. Tier 4: `affinalHopCount >= 2`

Tie-breaking within `(tier, hopCount)` remains `(_hop_shape_rank(hops), canonical_hop_signature(path))`.

### 2.3 Bounded 2-Affinal Traversal (`max_affinal_hops=2`, `max_two_affinal_hops=3`)
- **`solve_kinship_paths`:**
  - Enforces `new_affinal <= max_affinal_hops` and `if new_affinal >= 2 and depth + 1 > max_two_affinal_hops: continue`.
  - Sound remaining-distance pruning using `tier4_cap = min(max_hops, max_two_affinal_hops)`:
    - `new_affinal >= 2`: require `depth + 1 + min_consang_dist_to_target[next_id] <= tier4_cap`.
    - `new_affinal == max_affinal_hops` or (`new_affinal == 1` and `depth + 1 >= max_two_affinal_hops`): require `depth + 1 + min_consang_dist_to_target[next_id] <= max_hops`.
    - Else: require `depth + 1 + min_dist_to_target[next_id] <= max_hops`.
- **`solve_primary_paths_from_ego`:**
  - Tier 1: 1-hop direct links.
  - Phase 1 (Tier 2): consanguineal (`affinal == 0`), depths `1..max_hops`.
  - Phase 2 (Tier 3): strictly `new_affinal <= 1`, depths `1..max_hops`; commits best Tier 3 paths into `results` before Phase 3 begins.
  - Phase 3 (Tier 4): runs when `max_affinal_hops >= 2` and `tier4_cap >= 2`. Explores `new_affinal <= 2` up to `tier4_cap`. Keys Pareto dominance on `(next_id, new_affinal, tuple(h.edgeType for h in new_hops))` so `_hop_shape_rank` parity is mathematically lossless, and commits best `new_affinal == 2` paths only for targets not yet in `results`.

### 2.4 Parent-vs-Cousin Seniority (`_build_kinship_path`)
Accepts `people_by_id: dict[UUID, Person]`. When `len(hops) == 4` and `tuple(h.edgeType for h in hops) == ("up", "up", "sibling", "down")`, computes:
```python
parent_vs_target = resolve_ego_vs_target_seniority(people_by_id[hops[0].nodeId], target)
```
Strictly compares `target.birthDate` against `parent.birthDate` (`compare_partial_dates`). Otherwise `"unknown"`. Never consults grandparent sibling order.

## 3. Tamil Formatting & Fallbacks (`backend/src/familytree/kinship/tamil_pack.py`)

### 3.1 Neutral Gender Fallbacks
When any hop target has `unknown` or `non_binary` gender:
- `("up", "up", "up")` → `primaryLabel="Great-Grandparent"`, `englishGloss=chain`, `fallbackApplied=True`.
- `("down", "down", "down")` → `primaryLabel="Great-Grandchild"`, `englishGloss=chain`, `fallbackApplied=True`.

### 3.2 3-Hop Rules (`n == 3`)
- `("up", "up", "up")`:
  - male: `Kollu Thatha / கொள்ளுத் தாத்தா` (`en-generic`: `Great-Grandfather`), `englishGloss=chain`.
  - female: `Kollu Paati / கொள்ளுப் பாட்டி` (`en-generic`: `Great-Grandmother`), `englishGloss=chain`.
- `("down", "down", "down")`:
  - male: `Kollu Peran / கொள்ளுப் பேரன்` (`en-generic`: `Great-Grandson`), `englishGloss=chain`.
  - female: `Kollu Pethi / கொள்ளுப் பேத்தி` (`en-generic`: `Great-Granddaughter`), `englishGloss=chain`.
- `("spouse", "sibling", "spouse")`:
  - `ego=male`, `h0=female`, `h1=female`, `h2=male` → `Sagalai / சகலை` (`en-generic`: `Wife's Sister's Husband`).
  - `ego=female`, `h0=male`, `h1=male`, `h2=female` → `Orappadi / ஓரப்படி` (`en-generic`: `Husband's Brother's Wife`).
  - Any other gender combination falls through to stepped OOV fallback (`fallbackApplied=True`).

### 3.3 4-Hop Parallel Classificatory Rules (`n == 4`)
- Forward `("up", "up", "sibling", "down")` strictly when `h1.targetGender == h2.targetGender` (else OOV):
  - `h0=male, h3=female` → `Athai / அத்தை` (`Father's Cousin (Aunt)`), `englishGloss=chain`, `fallbackApplied=False`.
  - `h0=female, h3=male` → `Maama / மாமா` (`Mother's Cousin (Uncle)`), `englishGloss=chain`, `fallbackApplied=False`.
  - `h0=male, h3=male`:
    - `parentVsTargetSeniority == "elder"` → `Periyappa / பெரியப்பா` (`Father's Elder Cousin (Uncle)`).
    - `parentVsTargetSeniority == "younger"` → `Chithappa / சித்தப்பா` (`Father's Younger Cousin (Uncle)`).
    - `parentVsTargetSeniority == "unknown"` → fallback `Periyappa / Chithappa` (`en-generic`: `Father's Cousin (Uncle)`).
  - `h0=female, h3=female`:
    - `parentVsTargetSeniority == "elder"` → `Periyamma / பெரியம்மா` (`Mother's Elder Cousin (Aunt)`).
    - `parentVsTargetSeniority == "younger"` → `Chithi / சித்தி` (`Mother's Younger Cousin (Aunt)`).
    - `parentVsTargetSeniority == "unknown"` → fallback `Periyamma / Chithi` (`en-generic`: `Mother's Cousin (Aunt)`).
- Reverse `("up", "sibling", "down", "down")` strictly when `h0.targetGender == h1.targetGender` (else OOV):
  - Non-binary/unknown `egoGender` → fallback `Cousin's Child`.
  - `egoGender != h2.targetGender` (reverse of `Athai`/`Maama`): `Marumagan / மருமகன்` / `Marumagal / மருமகள்` (`en-generic`: `Cousin's Son` / `Cousin's Daughter`), `englishGloss=chain`, `fallbackApplied=False`.
  - `egoGender == h2.targetGender` (reverse of `Periyappa`/`Chithappa`/`Periyamma`/`Chithi`): fallback `Cousin's Son` / `Cousin's Daughter`, `englishGloss=chain`, `fallbackApplied=True`.

## 4. Reverse Lexicon Additions (`REVERSE_KINSHIP_LEXICON`)
- `_C_WIFES_SISTERS_HUSBAND` (`wifes_sisters_husband`, `Sagalai / சகலை`, `side="affinal"`, `targetGender="male"`): `"sagalai"`, `"sakalai"`, `"co brother"`, `"wife's sister's husband"`.
- `_C_HUSBANDS_BROTHERS_WIFE` (`husbands_brothers_wife`, `Orappadi / ஓரப்படி`, `side="affinal"`, `targetGender="female"`): `"orappadi"`, `"orakathi"`, `"orapadi"`, `"oragathi"`, `"co sister"`, `"husband's brother's wife"`.
- 16 3-gen `Kollu` candidates (`fathers_fathers_father`..`mothers_mothers_mother`, `sons_sons_son`..`daughters_daughters_daughter`) mapped from `kollu thatha`/`thaatha`, `great grandfather` (+ paternal/maternal), `kollu paati`/`paatti`, `great grandmother` (+ paternal/maternal), `kollu peran`, `great grandson`, `kollu pethi`/`peththi`, `great granddaughter`, and all 16 exact 3-gen possessive phrases.
- Stage 2 `compiler.py` already supports `spouse -> sibling -> spouse` and `up -> up -> up` / `down -> down -> down` bridge chains without modification.

## 5. Verification Strategy
- Exhaustive solver unit tests, Tamil pack formatting/alias tests, API tests, Stage 2 compiler tests, demo fixture tests (`kinship.json < 500 KB`), and frontend offline demo tests.
- Full `evals/` replay gate `--fail-on-gates`.
- Independent Phase 3 gates: `spec-verifier`, `prover` (live temp DB + headless Chrome CDP screenshots + Demo Mode 0 `/api/` calls), and `tamil-reviewer`.
