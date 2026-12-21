---
name: tamil-genealogy-review
description: Review Tamil/Dravidian kinship logic, ta-IN terms, Tanglish note ingestion, pedigree topologies, and family-historian UX. Use when changing or reviewing kinship code, the Tamil pack, extraction prompts or compiler rules, layout topology tests, or UI copy.
---

# Tamil / Dravidian Genealogy & UX Review

## 1. Domain & Topology Checklist
Verify changes handle these established FamilyTree scenarios without regressing existing contracts:
- [ ] **Cross vs. parallel relatives:** Do not flatten paternal/maternal or same-gender vs. cross-gender sibling lines.
- [ ] **Pre-execution relationship matrix & reciprocity:** Verify roles, gender mappings, cross vs. parallel lines, seniority, and reciprocal pairs (e.g., *Maama* ↔ *Marumagan*/*Marumagal*, *Athai* ↔ *Marumagan*/*Marumagal*, *Periyappa*/*Chithappa* vs. *Maama*, *Anni* vs. *Naathanaar*) against `openspec/specs/kinship-and-tamil-pack/spec.md` and `backend/src/familytree/kinship/tamil_pack.py` before implementing or running tests/benchmarks.
- [ ] **Birth-order seniority without birth dates:** Support relative seniority (`birthOrderIndex`) when exact dates are unknown.
- [ ] **Unknown parents:** Represent missing parent links uniformly with `isPlaceholder=true` (single parent-union invariant in v1).
- [ ] **Naming conventions:** Preserve patronymic initials and pet-name aliases during extraction, fuzzy matching, and display.
- [ ] **Complex unions:** Handle remarriages, concurrent unions, cross-cousin diamonds, and single/consecutive/reciprocal uncle–niece inter-generational collateral unions.
- [ ] **Tanglish phrasing:** Check that extraction prompts and compiler rules tolerate Romanized Tanglish notes without letting the LLM resolve ambiguous kinship rules.
- [ ] **Synthetic data only:** Use clearly fictional names in tests, fixtures, and examples (Western names like Alice, Bob, Carol, or clearly fictional synthetic Tamil names like `R. Karthik` matching `frontend/src/demo/fixtures.ts` when testing Tamil initials, pet names, or Tanglish); never use real family PII.

## 2. Regional Variation Rule
- Kinship terms and marriage customs vary across Tamil regions and families.
- **Never guess** an ambiguous or family-specific term/custom — pause and ask the owner to confirm before changing rules or terminology.

## 3. Product & Family-Historian UX Lens
- Keep flows simple with minimal clicks for everyday family historians.
- Ensure every AI-proposed graph change has a clear, reversible preview/confirmation step with 1-click Undo.
- Write error, warning, and conflict copy in plain everyday language (no raw stack traces or schema jargon).

## 4. Layout Topology Assertions
- When testing or reviewing pedigree topologies (including cross-cousin and collateral diamonds), verify deterministic assertions for:
  - **Zero node overlaps**
  - **Generation monotonicity (`y_parent < y_child`)**

## 5. Authoritative Sources (Do Not Duplicate Terms Here)
- Kinship rules & `ta-IN` pack: `openspec/specs/kinship-and-tamil-pack/spec.md` and `backend/src/familytree/kinship/tamil_pack.py`
- Graph invariants & data model: `openspec/specs/family-graph-domain/spec.md`
- Pedigree layout contract: `openspec/specs/pedigree-layout-engine/spec.md`
- Ingestion & ADR decisions: `docs/adr/ADR-003-kinship-ollama-ingestion-and-evals.md`
