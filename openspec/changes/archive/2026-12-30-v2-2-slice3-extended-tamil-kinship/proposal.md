# Proposal: v2.2.0 Slice 3 — Extended Tamil Kinship (`#65`, `UAT-08`, `UAT-09`, `UAT-10`)

## Why
FamilyTree's current kinship solver caps affinal traversal at 1 spouse hop (`max_affinal_hops=1`), displays raw stepped chains for 3-generation direct ancestors/descendants (`"Father's Father's Father"`), and lacks 4-hop parent's parallel-cousin classificatory rules. Real Tamil family dogfooding surfaced three concrete gaps:
- **`UAT-08`:** Missing symmetric 2-hop in-law terms **`Sagalai / சகலை`** (wife's sister's husband) and **`Orappadi / ஓரப்படி`** (husband's brother's wife, alias *Orakathi*).
- **`UAT-09`:** Missing 4-hop parent's parallel-cousin classificatory aunts/uncles (e.g., paternal grandfather's younger brother's daughter → **`Athai / அத்தை`**, paternal grandfather's brother's son → **`Periyappa` / `Chithappa`**), with deterministic seniority and reciprocal labels.
- **`UAT-10`:** Raw `"Father's Father's Father"` chains instead of friendly **`Great-Grandfather` / `Kollu Thatha / கொள்ளுத் தாத்தா`** (and corresponding grandmother/grandson/granddaughter terms).

## What Changes
1. **Bounded 2-affinal traversal (`<= 3` hops) & remarriage suppression (`UAT-08`):**
   - Allow `affinalHopCount == 2` strictly within `<= 3` hops (`max_affinal_hops=2`, `max_two_affinal_hops=3`), keeping 4–8 hop paths capped at `<= 1` spouse hop.
   - Add detour Rule 7 suppressing `spouse -> spouse` remarriage/co-spouse paths.
   - Expand precedence from 3 tiers to 4 tiers: Tier 1 (1-hop) > Tier 2 (consanguineal) > Tier 3 (1 affinal) > Tier 4 (2 affinal, `<= 3` hops), preserving 100% parity between `solve_kinship_paths[0]` and `solve_primary_paths_from_ego`.
   - Strictly enforce binary ego gender symmetry for `Sagalai / சகலை` (`ego=male`, `Wife -> Sister -> Husband`) and `Orappadi / ஓரப்படி` (`ego=female`, `Husband -> Brother -> Wife`); emit honest descriptive fallbacks for wife's brother's wife, husband's sister's husband, or unknown/non-binary/same-sex ego.
2. **3-generation direct `Kollu` labels (`UAT-10`):**
   - Format `up -> up -> up` and `down -> down -> down` as `Kollu Thatha / கொள்ளுத் தாத்தா`, `Kollu Paati / கொள்ளுப் பாட்டி`, `Kollu Peran / கொள்ளுப் பேரன்`, `Kollu Pethi / கொள்ளுப் பேத்தி` (`en-generic`: `Great-Grandfather`, `Great-Grandmother`, `Great-Grandson`, `Great-Granddaughter`), preserving exact lineage chain in `englishGloss`.
   - Emit neutral `Great-Grandparent` / `Great-Grandchild` fallbacks when any hop has `unknown`/`non_binary` gender.
3. **4-hop parallel classificatory aunts/uncles & reverse labels (`UAT-09`):**
   - Support parent's parallel cousins (`up -> up -> sibling -> down` strictly when grandparent and grandparent's sibling share gender): `Athai / அத்தை`, `Maama / மாமா`, `Periyappa / பெரியப்பா`, `Chithappa / சித்தப்பா`, `Periyamma / பெரியம்மா`, `Chithi / சித்தி`, with friendly `en-generic` labels (e.g., `Father's Cousin (Aunt)`) and exact lineage chain in `englishGloss`.
   - Add internal `KinshipPath.parentVsTargetSeniority` (no OpenAPI change) comparing **only** the cousin's `birthDate` to ego's parent's `birthDate`. Never guess seniority from grandparent sibling order; emit `Periyappa / Chithappa` or `Periyamma / Chithi` fallback when either date is missing/tied.
   - Support locked reverse labels on `up -> sibling -> down -> down` (strictly when parent and parent's sibling share gender): `Marumagan / மருமகன்` / `Marumagal / மருமகள்` from `Athai`/`Maama`; descriptive `Cousin's Son` / `Cousin's Daughter` from `Periyappa`/`Chithappa`/`Periyamma`/`Chithi`.
4. **Reverse lexicon & demo parity:**
   - Extend `REVERSE_KINSHIP_LEXICON` with `Sagalai`/`Orappadi` variants + `co-brother`/`co-sister` + possessive chains, plus `Kollu` / `Great-Grandparent` variants and 16 exact 3-gen possessive chains.
   - Regenerate `frontend/src/demo/kinship.json` (must remain `< 500 KB`) and verify 100% Canvas-vs-Finder parity.

## PRD Amendment Gate
- Amend `US-201` in `docs/PRD.md` to record bounded 2-affinal traversal (`<= 3` hops, Rule 7, Tier 4), expanded lexicon beyond ~30 terms, `Kollu` 3-gen labels, 4-hop parallel classificatory rules, and the locked `UAT-08` architecture split (`tamil_pack.py` deterministic rules + Slice 5 grounding + `v3.0.0` Stage A cards; remaining terms such as *Sammandhi* tracked in `#80`).

## Non-Goals
- No 5-hop spouses of 4-hop parallel aunts/uncles.
- No classificatory labels for parent's *cross*-cousins (grandparent and grandparent's sibling of opposite gender remain descriptive fallbacks).
- No general 2-affinal traversal beyond 3 hops (`4..8` hops stay `<= 1` spouse hop).
- No OpenAPI / REST response schema breaking changes (`KinshipPath` is internal).
- No broader Tamil audit (*Sammandhi*, optional regional *maami* extensions — tracked in `#80`).
