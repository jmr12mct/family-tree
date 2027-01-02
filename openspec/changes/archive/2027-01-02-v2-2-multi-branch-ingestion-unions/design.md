# Design: Multi-Branch Union Coalescing, `stage1-v1.2.0`, and Single-Parent Link UX

## 1. Conflicting `birthOrderIndex` Guard in `_attach_parent`
When the LLM flips `parent_of(child, parent)` on `"elder daughter C1 and younger son C2"`, both claims share the same `objectRef` (`parent`) with different `birthOrderIndex` values (`1` vs. `2`). Checking `child_order_hints.get(child_id)` at entry to `_attach_parent` rejects the second conflicting claim with `ERR_VALIDATION_FAILED` before `_attach_parent` can pair the two children as co-parents. Valid co-parent claims for the same child carry either identical `birthOrderIndex` values or `None`.

## 2. Three-Pass `_coalesce_compatible_unions`
Running in deterministic order prevents accidental remarriage mixing while closing the new-couple solo gap:
1. **Pass 1 — Same-couple 2-partner coalescing:** Merge duplicate 2-partner unions for the same `{A, B}` couple first so we know accurately whether a newly created 2-partner union is still childless before Pass 2.
2. **Pass 2 — Solo absorption (only when `absorb_solo_into_existing=True`):**
   - Snapshot `new_childless_couple_ids`: newly created 2-partner unions with `len(childIds) == 0`.
   - **Branch A (existing sole couple, unchanged UAT-14 rule):** `parent_id` exists in prior graph, has exactly 1 prior union, and has no new 2-partner union in this extraction.
   - **Branch B (new sole childless couple):** `parent_id` has 0 prior unions, has exactly 1 total 2-partner union in `working_unions`, and that union is in `new_childless_couple_ids`.
   - Require `unionStatus in ("active", "unknown")`, compatible status/type, and `all(cid not in target.partnerIds for cid in solo.childIds)`. Merge `childIds`, `sibling_ordinal_hints`, and union metadata, re-sort children, and drop the solo union.
   - Preserves `single_ext` (`{Aravind, Bhavani} -> [Malar]` is NOT childless, so `{Aravind} -> [HalfChild]` stays separate) and remarriages (`len(all_two_partner_unions_for_partner[p]) >= 2`).
3. **Pass 3 — Same-parent solo coalescing (only when `absorb_solo_into_existing=True`):**
   - Group remaining newly created 1-partner child unions by `partnerIds[0]` in creation order and merge compatible status/type groups into the earliest kept solo union, preserving child birth order.

## 3. Stage 1 Prompt (`stage1-v1.2.0`)
- Keep `_STAGE1_SYSTEM_PROMPT` concise with two surgical rule clarifications (coreference back-references in Rule 4; explicit `parent_of(PARENT, CHILD)` for `"X is married to Y and has/they have children..."` in Rule 5) plus one synthetic Example 5 using names disjoint from `dev-27`, `test.json`, and `security.json`.
- Update `STAGE1_PROMPT_VERSION = "stage1-v1.2.0"` and register its exact SHA-256 in `evals/tests/test_eval_pipeline.py`.

## 4. Diff Preview Single-Parent Link Clarity
In `DiffPreviewPanel.tsx`, detect `isSingleParent = u.partnerIds.length === 1`:
- Render badge `"Single-parent link"` (or `"Update parent link"`).
- Format label as `<Parent> (parent) → <Children>`.
- Hide `Type`, `Status`, and `Set Married · Active` inline controls because single-partner parent links have no spouse relationship to mark as married.
