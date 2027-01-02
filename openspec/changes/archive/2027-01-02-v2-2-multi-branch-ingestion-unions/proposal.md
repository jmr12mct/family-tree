# Proposal: Multi-Branch Note Ingestion Union Coalescing & Coreference Hardening (`#105`)

## Why
During `v2.2.0` UAT (Anchor = mother, parents already in DB), pasting a multi-branch sibling note containing two siblings, their spouses, and two ordered children each reproduced three compounding issues:
1. **Stage 2 extra solo unions:** `_coalesce_compatible_unions()` only absorbed 1-partner child unions into *existing* sole couples, leaving newly created childless couples (`abc + xyz`, `cba + lmn`) childless and emitting 4 extra solo unions (`abc → 123`, `xyz → 345`, `cba → 890`, `lmn → 456`) while splitting siblings and losing birth order.
2. **Stage 1 multi-branch errors (`gemma4:e4b` under `stage1-v1.1.0`):** Back-references (`"My brother"` / `"My sister"`) mis-attached spouses/children to `ANCHOR`, and `"has 2 children: elder daughter 123 and younger son is 345"` flipped `parent_of` backwards, causing `_attach_parent` to auto-pair `123 + 345 → xyz`.
3. **Misleading Diff Preview label:** 1-partner unions rendered as `"New union"` with marriage/status controls (`Type`, `Status`, `Set Married · Active`), making single-parent links look like parent-child marriages.

## What Changes
- **Stage 2 compiler (`backend/src/familytree/ingestion/compiler.py`):**
  - Quarantine conflicting `birthOrderIndex` values for the same `child_id` inside `_attach_parent` (`ERR_VALIDATION_FAILED`) before co-parent pairing.
  - Coalesce compatible 2-partner unions first, then absorb newly created 1-partner child unions into either an existing sole active/unknown couple (existing UAT-14 rule) or a newly created sole childless active/unknown couple, then coalesce remaining compatible same-parent solo unions.
- **Stage 1 prompt (`backend/src/familytree/ingestion/schemas.py` → `stage1-v1.2.0`):**
  - Add coreference back-reference guidance in Rule 4, explicit `parent_of(PARENT, CHILD)` multi-child guidance in Rule 5, and synthetic Example 5 covering siblings + spouse + ordered children.
  - Add synthetic multi-branch Tanglish case `dev-27` to `evals/datasets/dev.json` (leaving frozen `test.json` and `security.json` untouched) and register `stage1-v1.2.0` in `evals/tests/test_eval_pipeline.py`.
- **Diff Preview UI (`frontend/src/components/ingestion/DiffPreviewPanel.tsx`):**
  - Render 1-partner unions as `"Single-parent link"` / `"Update parent link"` (`<Parent> (parent) → <Children>`) and hide marriage/status controls (`Type`, `Status`, `Set Married · Active`) when `partnerIds.length === 1`.
- **Docs:** Document the Windows RTX 5050 Vulkan Ollama fallback (`OLLAMA_VULKAN=1`, `OLLAMA_LLM_LIBRARY=vulkan`) in `README.md` and `.agents/skills/verify-and-prove/SKILL.md`.

## Non-Goals
- No schema/API/OpenAPI contract changes (`ERR_VALIDATION_FAILED` is reused).
- No changes to frozen `evals/datasets/test.json` or `evals/datasets/security.json`.
- Thorough multi-prompt UAT stress matrix is tracked separately in Future Backlog `#106`.
