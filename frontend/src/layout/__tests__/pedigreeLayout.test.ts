import { describe, expect, it } from "vitest";
import { computeFamilyLayout } from "../pedigreeLayout";
import {
  LAYOUT_CONSTANTS,
  type FamilyGraph,
  type LayoutNode,
  type LayoutResult,
} from "../types";
import {
  ALL_CANONICAL_FIXTURES,
  B180_scale,
  T1_empty,
  T1_single,
  T2_couple,
  T3_three_gen,
  T4_large_siblings,
  T5_remarriage_concurrent,
  T6_cross_cousin_diamond,
  T7a_uncle_niece,
  T7b_consecutive_collateral,
  T7c_reciprocal_collateral,
  T8_forest_placeholders,
} from "./fixtures";

function isRoundedTo001(value: number): boolean {
  return Math.abs(Math.round(value * 100) / 100 - value) < 1e-9;
}

function deterministicShuffle<T>(items: readonly T[], seed: number): T[] {
  const copy = [...items];
  let state = seed >>> 0;
  for (let i = copy.length - 1; i > 0; i--) {
    state = (state * 1664525 + 1013904223) >>> 0;
    const j = state % (i + 1);
    const tmp = copy[i];
    copy[i] = copy[j];
    copy[j] = tmp;
  }
  return copy;
}

function assertLayoutInvariants(graph: FamilyGraph, result: LayoutResult): void {
  const nodeById = new Map<string, LayoutNode>();
  const personNodeById = new Map<string, LayoutNode>();
  const unionNodeById = new Map<string, LayoutNode>();

  for (const node of result.nodes) {
    expect(isRoundedTo001(node.x)).toBe(true);
    expect(isRoundedTo001(node.y)).toBe(true);
    expect(isRoundedTo001(node.centerX)).toBe(true);
    expect(isRoundedTo001(node.centerY)).toBe(true);
    expect(node.x).toBeGreaterThanOrEqual(LAYOUT_CONSTANTS.canvasPadding - 0.01);
    expect(node.y).toBeGreaterThanOrEqual(LAYOUT_CONSTANTS.canvasPadding - 0.01);
    expect(node.x + node.width).toBeLessThanOrEqual(
      result.bounds.width - LAYOUT_CONSTANTS.canvasPadding + 0.02,
    );
    expect(node.y + node.height).toBeLessThanOrEqual(
      result.bounds.height - LAYOUT_CONSTANTS.canvasPadding + 0.02,
    );

    if (node.kind === "person") {
      expect(node.width).toBe(LAYOUT_CONSTANTS.personWidth);
      expect(node.height).toBe(LAYOUT_CONSTANTS.personHeight);
      personNodeById.set(node.entityId, node);
    } else if (node.kind === "placeholder") {
      expect(node.width).toBe(LAYOUT_CONSTANTS.placeholderWidth);
      expect(node.height).toBe(LAYOUT_CONSTANTS.placeholderHeight);
      personNodeById.set(node.entityId, node);
    } else {
      expect(node.width).toBe(LAYOUT_CONSTANTS.unionHubSize);
      expect(node.height).toBe(LAYOUT_CONSTANTS.unionHubSize);
      unionNodeById.set(node.entityId, node);
    }
    nodeById.set(node.id, node);
  }

  expect(personNodeById.size).toBe(graph.people.length);
  expect(unionNodeById.size).toBe(graph.unions.length);

  // 1. Zero overlaps & >= 32 px horizontal gutter on same row / vertically overlapping nodes
  for (let i = 0; i < result.nodes.length; i++) {
    const a = result.nodes[i];
    for (let j = i + 1; j < result.nodes.length; j++) {
      const b = result.nodes[j];
      const yOverlap =
        a.y < b.y + b.height - 0.01 && b.y < a.y + a.height - 0.01;
      const xOverlap =
        a.x < b.x + b.width - 0.01 && b.x < a.x + a.width - 0.01;

      expect(xOverlap && yOverlap).toBe(false);

      if (yOverlap) {
        const hGap = Math.max(b.x - (a.x + a.width), a.x - (b.x + b.width));
        expect(hGap).toBeGreaterThanOrEqual(
          LAYOUT_CONSTANTS.horizontalGutter - 0.02,
        );
      }
    }
  }

  // 2. Component packing gutter >= 48 px
  const compBounds = new Map<number, { minX: number; maxX: number }>();
  for (const node of result.nodes) {
    const existing = compBounds.get(node.componentIndex);
    if (!existing) {
      compBounds.set(node.componentIndex, {
        minX: node.x,
        maxX: node.x + node.width,
      });
    } else {
      existing.minX = Math.min(existing.minX, node.x);
      existing.maxX = Math.max(existing.maxX, node.x + node.width);
    }
  }
  const sortedComps = Array.from(compBounds.entries()).sort(
    ([a], [b]) => a - b,
  );
  for (let i = 0; i < sortedComps.length - 1; i++) {
    const curr = sortedComps[i][1];
    const next = sortedComps[i + 1][1];
    expect(next.minX - curr.maxX).toBeGreaterThanOrEqual(
      LAYOUT_CONSTANTS.componentGutter - 0.02,
    );
  }

  // 3. Parent-before-child vertical monotonicity (partner -> union -> child)
  // and birthOrderKnown left-to-right sibling order
  for (const union of graph.unions) {
    const uNode = unionNodeById.get(union.id);
    expect(uNode).toBeDefined();
    if (!uNode) continue;

    for (const pid of union.partnerIds) {
      const pNode = personNodeById.get(pid);
      expect(pNode).toBeDefined();
      if (!pNode) continue;
      expect(pNode.y + pNode.height).toBeLessThan(uNode.y);
    }

    const childIds = union.childIds ?? [];
    for (const cid of childIds) {
      const cNode = personNodeById.get(cid);
      expect(cNode).toBeDefined();
      if (!cNode) continue;
      expect(uNode.y + uNode.height).toBeLessThan(cNode.y);

      for (const pid of union.partnerIds) {
        const pNode = personNodeById.get(pid);
        if (pNode) {
          expect(pNode.y + pNode.height).toBeLessThan(cNode.y);
        }
      }
    }

    if (union.birthOrderKnown && childIds.length > 1) {
      for (let i = 0; i < childIds.length - 1; i++) {
        const left = personNodeById.get(childIds[i]);
        const right = personNodeById.get(childIds[i + 1]);
        expect(left).toBeDefined();
        expect(right).toBeDefined();
        if (left && right) {
          expect(left.centerX).toBeLessThan(right.centerX);
        }
      }
    }
  }

  // 4. Connected edges for every partner-to-union and union-to-child link
  const expectedEdgeCount = graph.unions.reduce(
    (acc, u) =>
      acc +
      new Set(u.partnerIds).size +
      new Set(u.childIds ?? []).size,
    0,
  );
  expect(result.edges).toHaveLength(expectedEdgeCount);

  for (const edge of result.edges) {
    const src = nodeById.get(edge.sourceId);
    const tgt = nodeById.get(edge.targetId);
    expect(src).toBeDefined();
    expect(tgt).toBeDefined();
    if (!src || !tgt) continue;

    expect(edge.source.x).toBeGreaterThanOrEqual(src.x - 0.01);
    expect(edge.source.x).toBeLessThanOrEqual(src.x + src.width + 0.01);
    expect(edge.source.y).toBeGreaterThanOrEqual(src.y - 0.01);
    expect(edge.source.y).toBeLessThanOrEqual(src.y + src.height + 0.01);

    expect(edge.target.x).toBeGreaterThanOrEqual(tgt.x - 0.01);
    expect(edge.target.x).toBeLessThanOrEqual(tgt.x + tgt.width + 0.01);
    expect(edge.target.y).toBeGreaterThanOrEqual(tgt.y - 0.01);
    expect(edge.target.y).toBeLessThanOrEqual(tgt.y + tgt.height + 0.01);

    expect(edge.points.length).toBeGreaterThanOrEqual(2);
    expect(edge.points[0]).toEqual(edge.source);
    expect(edge.points[edge.points.length - 1]).toEqual(edge.target);
    expect(edge.path.startsWith("M ")).toBe(true);
    expect(edge.path.includes(" C ")).toBe(true);
  }
}

describe("computeFamilyLayout (ADR-002)", () => {
  it("handles empty graph (T1_empty) cleanly", () => {
    const result = computeFamilyLayout(T1_empty);
    expect(result).toEqual({
      nodes: [],
      edges: [],
      bounds: {
        width: 0,
        height: 0,
        padding: LAYOUT_CONSTANTS.canvasPadding,
      },
    });
  });

  it("handles single-person graph (T1_single) with 24 px padding", () => {
    const result = computeFamilyLayout(T1_single);
    expect(result.nodes).toHaveLength(1);
    expect(result.edges).toHaveLength(0);
    expect(result.nodes[0]).toMatchObject({
      id: "p1",
      entityId: "p1",
      kind: "person",
      x: 24,
      y: 24,
      width: 180,
      height: 76,
    });
    expect(result.bounds).toEqual({
      width: 228,
      height: 124,
      padding: 24,
    });
  });

  it("has 180 people in B180_scale fixture", () => {
    expect(B180_scale.people).toHaveLength(180);
  });

  it.each(ALL_CANONICAL_FIXTURES)(
    "satisfies all hard layout invariants on $name",
    ({ graph }) => {
      const result = computeFamilyLayout(graph);
      assertLayoutInvariants(graph, result);
    },
  );

  it.each(ALL_CANONICAL_FIXTURES)(
    "produces bit-identical output on repeated and shuffled input arrays ($name)",
    ({ graph }) => {
      const baseline = computeFamilyLayout(graph);
      const repeated = computeFamilyLayout(graph);
      expect(JSON.stringify(repeated)).toBe(JSON.stringify(baseline));

      const reversedGraph: FamilyGraph = {
        schemaVersion: graph.schemaVersion,
        people: [...graph.people].reverse(),
        unions: [...graph.unions].reverse().map((u) => ({
          ...u,
          partnerIds: [...u.partnerIds].reverse(),
          childIds: u.birthOrderKnown
            ? u.childIds
            : [...(u.childIds ?? [])].reverse(),
        })),
      };
      const fromReversed = computeFamilyLayout(reversedGraph);
      expect(JSON.stringify(fromReversed)).toBe(JSON.stringify(baseline));

      const shuffledGraph: FamilyGraph = {
        schemaVersion: graph.schemaVersion,
        people: deterministicShuffle(graph.people, 42),
        unions: deterministicShuffle(graph.unions, 99).map((u, idx) => ({
          ...u,
          partnerIds: deterministicShuffle(u.partnerIds, idx + 7),
          childIds: u.birthOrderKnown
            ? u.childIds
            : deterministicShuffle(u.childIds ?? [], idx + 17),
        })),
      };
      const fromShuffled = computeFamilyLayout(shuffledGraph);
      expect(JSON.stringify(fromShuffled)).toBe(JSON.stringify(baseline));
    },
  );

  it("preserves non-alphabetical birthOrderKnown order on T3_three_gen and T4_large_siblings", () => {
    for (const fixture of [T3_three_gen, T4_large_siblings]) {
      const result = computeFamilyLayout(fixture);
      const byId = new Map(result.nodes.map((n) => [n.entityId, n]));
      for (const union of fixture.unions) {
        if (!union.birthOrderKnown || !union.childIds) continue;
        for (let i = 0; i < union.childIds.length - 1; i++) {
          const left = byId.get(union.childIds[i]);
          const right = byId.get(union.childIds[i + 1]);
          expect(left).toBeDefined();
          expect(right).toBeDefined();
          if (left && right) {
            expect(left.centerX).toBeLessThan(right.centerX);
          }
        }
      }
    }
  });

  it("achieves 100% same-row spouse alignment on T2_couple, T7a_uncle_niece, and T7b_consecutive_collateral", () => {
    for (const fixture of [
      T2_couple,
      T7a_uncle_niece,
      T7b_consecutive_collateral,
    ]) {
      const result = computeFamilyLayout(fixture);
      const personById = new Map(
        result.nodes
          .filter((n) => n.kind !== "union")
          .map((n) => [n.entityId, n]),
      );

      for (const union of fixture.unions) {
        if (union.partnerIds.length !== 2) continue;
        const p1 = personById.get(union.partnerIds[0]);
        const p2 = personById.get(union.partnerIds[1]);
        expect(p1).toBeDefined();
        expect(p2).toBeDefined();
        if (p1 && p2) {
          expect(Math.abs(p1.centerY - p2.centerY)).toBeLessThan(0.01);
        }
      }
    }
  });

  it("emits valid cross-row partner edges on T7c_reciprocal_collateral without y violations", () => {
    const result = computeFamilyLayout(T7c_reciprocal_collateral);
    assertLayoutInvariants(T7c_reciprocal_collateral, result);
    const crossRowPartnerEdges = result.edges.filter(
      (e) => e.kind === "partner-to-union" && e.isCrossRow,
    );
    expect(crossRowPartnerEdges.length).toBeGreaterThan(0);
  });

  it("renders placeholders at 150x52 and separates 3 forest components in T8_forest_placeholders", () => {
    const result = computeFamilyLayout(T8_forest_placeholders);
    const ph = result.nodes.find((n) => n.entityId === "ph_father");
    expect(ph).toBeDefined();
    expect(ph?.kind).toBe("placeholder");
    expect(ph?.width).toBe(150);
    expect(ph?.height).toBe(52);

    const componentIndices = new Set(result.nodes.map((n) => n.componentIndex));
    expect(componentIndices.size).toBe(3);
  });

  it("handles deterministic ID-sorted tie-breaking when birthOrderKnown is false", () => {
    const graph: FamilyGraph = {
      schemaVersion: 1,
      people: [
        { id: "p_m", displayName: "Mother", gender: "female" },
        { id: "p_f", displayName: "Father", gender: "male" },
        { id: "c_b", displayName: "Child B" },
        { id: "c_a", displayName: "Child A" },
      ],
      unions: [
        {
          id: "u1",
          partnerIds: ["p_f", "p_m"],
          childIds: ["c_b", "c_a"],
          birthOrderKnown: false,
        },
      ],
    };
    const r1 = computeFamilyLayout(graph);
    const r2 = computeFamilyLayout({
      ...graph,
      unions: [
        {
          ...graph.unions[0],
          childIds: ["c_a", "c_b"],
        },
      ],
    });
    expect(JSON.stringify(r1)).toBe(JSON.stringify(r2));
  });

  it("preserves birthOrderKnown left-to-right x ordering when a sibling is pulled to a lower layer by an inter-generational union", () => {
    const graph: FamilyGraph = {
      schemaVersion: 1,
      people: [
        { id: "p0", displayName: "Parent 0", isPlaceholder: false, gender: "male" },
        { id: "p1", displayName: "Parent 1", isPlaceholder: false, gender: "male" },
        { id: "p2", displayName: "Shared Partner", isPlaceholder: false, gender: "female" },
        { id: "p3", displayName: "Unknown Parent", isPlaceholder: true, gender: "male" },
        { id: "p4", displayName: "Child 1 (Older)", isPlaceholder: false, gender: "male" },
        { id: "p5", displayName: "Child 2 (Aunt)", isPlaceholder: false, gender: "female" },
        { id: "p6", displayName: "Child 3", isPlaceholder: false, gender: "male" },
        { id: "p7", displayName: "Child 4", isPlaceholder: false, gender: "female" },
        { id: "p8", displayName: "Grandchild A", isPlaceholder: false, gender: "female" },
        { id: "p9", displayName: "Grandchild B", isPlaceholder: false, gender: "male" },
        { id: "p10", displayName: "Niece", isPlaceholder: false, gender: "female" },
        { id: "p11", displayName: "Grandchild C", isPlaceholder: false, gender: "female" },
        { id: "p12", displayName: "Grandchild D", isPlaceholder: false, gender: "male" },
      ],
      unions: [
        {
          id: "u0",
          partnerIds: ["p0", "p1"],
          childIds: ["p4", "p5", "p6", "p7"],
          birthOrderKnown: true,
        },
        {
          id: "u3",
          partnerIds: ["p6"],
          childIds: ["p8", "p9"],
          birthOrderKnown: true,
        },
        {
          id: "u4",
          partnerIds: ["p6", "p3"],
          childIds: [],
          birthOrderKnown: false,
        },
        {
          id: "u5",
          partnerIds: ["p4", "p2"],
          childIds: ["p10"],
          birthOrderKnown: false,
        },
        {
          id: "u6",
          partnerIds: ["p6", "p2"],
          childIds: ["p11", "p12"],
          birthOrderKnown: true,
        },
        {
          id: "u7",
          partnerIds: ["p10", "p5"],
          childIds: [],
          birthOrderKnown: true,
        },
      ],
    };

    const result = computeFamilyLayout(graph);
    assertLayoutInvariants(graph, result);
  });

  it("keeps Gen-3 male strictly left of and adjacent to female across multi-step graph mutations (UAT-05)", () => {
    const maleId = "z_gen3_husband";
    const femaleId = "a_gen3_wife";
    expect(maleId > femaleId).toBe(true);

    const assertAdjacentMaleLeft = (graph: FamilyGraph) => {
      const result = computeFamilyLayout(graph);
      assertLayoutInvariants(graph, result);
      const maleNode = result.nodes.find((n) => n.entityId === maleId);
      const femaleNode = result.nodes.find((n) => n.entityId === femaleId);
      expect(maleNode).toBeDefined();
      expect(femaleNode).toBeDefined();
      if (!maleNode || !femaleNode) return;

      // Same row
      expect(Math.abs(maleNode.centerY - femaleNode.centerY)).toBeLessThan(0.01);
      // Strictly male left of female
      expect(maleNode.centerX).toBeLessThan(femaleNode.centerX);
      // Adjacent (no other person card horizontally between them on the same row)
      const sameRowPeople = result.nodes
        .filter(
          (n) =>
            n.kind !== "union" &&
            Math.abs(n.centerY - maleNode.centerY) < 0.01,
        )
        .sort((a, b) => a.centerX - b.centerX);
      const mIdx = sameRowPeople.findIndex((n) => n.entityId === maleId);
      const fIdx = sameRowPeople.findIndex((n) => n.entityId === femaleId);
      expect(fIdx - mIdx).toBe(1);
    };

    // Base 3-gen tree: Gen 1 -> Gen 2 -> Gen 3 wife, married-in Gen 3 husband (male ID > female ID)
    const basePeople = [
      { id: "g1_m", displayName: "G1 Father", gender: "male" as const },
      { id: "g1_f", displayName: "G1 Mother", gender: "female" as const },
      { id: "g2_a", displayName: "G2 Parent", gender: "male" as const },
      { id: "g2_a_sp", displayName: "G2 Spouse", gender: "female" as const },
      { id: femaleId, displayName: "Gen3 Wife", gender: "female" as const },
      { id: maleId, displayName: "Gen3 Husband", gender: "male" as const },
    ];
    const baseUnions = [
      { id: "u_g1", partnerIds: ["g1_m", "g1_f"], childIds: ["g2_a"], birthOrderKnown: true },
      { id: "u_g2a", partnerIds: ["g2_a", "g2_a_sp"], childIds: [femaleId], birthOrderKnown: true },
      { id: "u_g3", partnerIds: [femaleId, maleId], childIds: [] as string[], birthOrderKnown: true },
    ];
    assertAdjacentMaleLeft({ schemaVersion: 1, people: basePeople, unions: baseUnions });

    // Step 1: Add Gen-2 sibling + spouse + children
    const step1People = [
      ...basePeople,
      { id: "g2_b", displayName: "G2 Sibling", gender: "female" as const },
      { id: "g2_b_sp", displayName: "G2 Sibling Spouse", gender: "male" as const },
      { id: "g3_c1", displayName: "Cousin 1", gender: "male" as const },
      { id: "g3_c2", displayName: "Cousin 2", gender: "female" as const },
    ];
    const step1Unions = [
      { ...baseUnions[0], childIds: ["g2_a", "g2_b"] },
      baseUnions[1],
      baseUnions[2],
      { id: "u_g2b", partnerIds: ["g2_b", "g2_b_sp"], childIds: ["g3_c1", "g3_c2"], birthOrderKnown: true },
    ];
    assertAdjacentMaleLeft({ schemaVersion: 1, people: step1People, unions: step1Unions });

    // Step 2: Add Gen-3 sibling with spouse & child
    const step2People = [
      ...step1People,
      { id: "g3_sib", displayName: "Wife Brother", gender: "male" as const },
      { id: "g3_sib_sp", displayName: "Brother Wife", gender: "female" as const },
      { id: "g4_nephew", displayName: "Nephew", gender: "male" as const },
    ];
    const step2Unions = [
      step1Unions[0],
      { ...step1Unions[1], childIds: [femaleId, "g3_sib"] },
      step1Unions[2],
      step1Unions[3],
      { id: "u_g3sib", partnerIds: ["g3_sib", "g3_sib_sp"], childIds: ["g4_nephew"], birthOrderKnown: true },
    ];
    assertAdjacentMaleLeft({ schemaVersion: 1, people: step2People, unions: step2Unions });

    // Step 3: Add Gen-4 child to the target Gen-3 couple
    const step3People = [
      ...step2People,
      { id: "g4_child", displayName: "Gen4 Child", gender: "female" as const },
    ];
    const step3Unions = step2Unions.map((u) =>
      u.id === "u_g3" ? { ...u, childIds: ["g4_child"] } : u,
    );
    assertAdjacentMaleLeft({ schemaVersion: 1, people: step3People, unions: step3Unions });
  });

  it("keeps married sibling-couple units adjacent and preserves birthOrderKnown order (UAT-04)", () => {
    for (const fixture of [T3_three_gen, T4_large_siblings]) {
      const result = computeFamilyLayout(fixture);
      assertLayoutInvariants(fixture, result);
      const personById = new Map(
        result.nodes
          .filter((n) => n.kind !== "union")
          .map((n) => [n.entityId, n]),
      );

      for (const union of fixture.unions) {
        if (union.partnerIds.length !== 2) continue;
        const p1 = personById.get(union.partnerIds[0]);
        const p2 = personById.get(union.partnerIds[1]);
        if (!p1 || !p2 || Math.abs(p1.centerY - p2.centerY) >= 0.01) continue;

        const row = result.nodes
          .filter(
            (n) => n.kind !== "union" && Math.abs(n.centerY - p1.centerY) < 0.01,
          )
          .sort((a, b) => a.centerX - b.centerX);
        const i1 = row.findIndex((n) => n.entityId === p1.entityId);
        const i2 = row.findIndex((n) => n.entityId === p2.entityId);
        expect(Math.abs(i1 - i2)).toBe(1);

        // Opposite-gender 1-to-1 same-row couple -> male left of female
        if (p1.person?.gender === "male" && p2.person?.gender === "female") {
          expect(p1.centerX).toBeLessThan(p2.centerX);
        } else if (p1.person?.gender === "female" && p2.person?.gender === "male") {
          expect(p2.centerX).toBeLessThan(p1.centerX);
        }
      }
    }
  });

  it("orders layer 0 opposite-gender root couple male-left / female-right even when female ID < male ID", () => {
    const graph: FamilyGraph = {
      schemaVersion: 1,
      people: [
        { id: "a_mother", displayName: "Mother", gender: "female" },
        { id: "z_father", displayName: "Father", gender: "male" },
        { id: "c1", displayName: "Child", gender: "unknown" },
      ],
      unions: [
        { id: "u_root", partnerIds: ["a_mother", "z_father"], childIds: ["c1"], birthOrderKnown: true },
      ],
    };
    const result = computeFamilyLayout(graph);
    assertLayoutInvariants(graph, result);
    const father = result.nodes.find((n) => n.entityId === "z_father");
    const mother = result.nodes.find((n) => n.entityId === "a_mother");
    expect(father).toBeDefined();
    expect(mother).toBeDefined();
    expect(father!.layer).toBe(0);
    expect(mother!.layer).toBe(0);
    expect(father!.centerX).toBeLessThan(mother!.centerX);
  });

  it("centers shared partner in multi-spouse same-row clusters ordered by earliest startDate then union id", () => {
    // Canonical T5 fixture
    const t5Result = computeFamilyLayout(T5_remarriage_concurrent);
    assertLayoutInvariants(T5_remarriage_concurrent, t5Result);
    const t5Anchor = t5Result.nodes.find((n) => n.entityId === "anchor");
    const t5SpA = t5Result.nodes.find((n) => n.entityId === "spouse_a");
    const t5SpB = t5Result.nodes.find((n) => n.entityId === "spouse_b");
    expect(t5Anchor).toBeDefined();
    expect(t5SpA).toBeDefined();
    expect(t5SpB).toBeDefined();
    // Shared anchor centered between both spouses
    expect(
      (t5SpA!.centerX < t5Anchor!.centerX && t5Anchor!.centerX < t5SpB!.centerX) ||
        (t5SpB!.centerX < t5Anchor!.centerX && t5Anchor!.centerX < t5SpA!.centerX),
    ).toBe(true);

    // Dated remarriages: earliest startDate spouse on left, later startDate spouse on right
    const datedGraph: FamilyGraph = {
      schemaVersion: 1,
      people: T5_remarriage_concurrent.people,
      unions: [
        {
          id: "u_first_1990",
          partnerIds: ["anchor", "spouse_a"],
          childIds: ["c_div"],
          unionStatus: "divorced",
          startDate: { year: 1990 },
          birthOrderKnown: true,
        },
        {
          id: "u_remarry_2002",
          partnerIds: ["anchor", "spouse_a"],
          childIds: ["c_rem"],
          unionStatus: "active",
          startDate: { year: 2002 },
          birthOrderKnown: true,
        },
        {
          id: "u_second_1998",
          partnerIds: ["anchor", "spouse_b"],
          childIds: ["c_con1", "c_con2"],
          unionStatus: "active",
          startDate: { year: 1998 },
          birthOrderKnown: true,
        },
      ],
    };
    const datedResult = computeFamilyLayout(datedGraph);
    assertLayoutInvariants(datedGraph, datedResult);
    const spA = datedResult.nodes.find((n) => n.entityId === "spouse_a")!;
    const anc = datedResult.nodes.find((n) => n.entityId === "anchor")!;
    const spB = datedResult.nodes.find((n) => n.entityId === "spouse_b")!;
    expect(spA.centerX).toBeLessThan(anc.centerX);
    expect(anc.centerX).toBeLessThan(spB.centerX);
  });

  it("enforces male-left / female-right on cross-cousin diamond T6 even with inverted parent branches", () => {
    const t6Result = computeFamilyLayout(T6_cross_cousin_diamond);
    assertLayoutInvariants(T6_cross_cousin_diamond, t6Result);
    expect(
      t6Result.nodes.find((n) => n.entityId === "cousin_son")!.centerX,
    ).toBeLessThan(
      t6Result.nodes.find((n) => n.entityId === "cousin_dau")!.centerX,
    );

    const invertedT6: FamilyGraph = {
      ...T6_cross_cousin_diamond,
      unions: T6_cross_cousin_diamond.unions.map((u) =>
        u.id === "u_gp" ? { ...u, childIds: ["aunt", "father"] } : u,
      ),
    };
    const invResult = computeFamilyLayout(invertedT6);
    assertLayoutInvariants(invertedT6, invResult);
    const son = invResult.nodes.find((n) => n.entityId === "cousin_son")!;
    const dau = invResult.nodes.find((n) => n.entityId === "cousin_dau")!;
    expect(Math.abs(son.centerY - dau.centerY)).toBeLessThan(0.01);
    expect(son.centerX).toBeLessThan(dau.centerX);
  });

  it("enforces male-left / female-right on same-row uncle-niece (T7a/T7b) while skipping cross-row T7c", () => {
    const r7a = computeFamilyLayout(T7a_uncle_niece);
    assertLayoutInvariants(T7a_uncle_niece, r7a);
    expect(r7a.nodes.find((n) => n.entityId === "uncle")!.centerX).toBeLessThan(
      r7a.nodes.find((n) => n.entityId === "niece")!.centerX,
    );

    const r7b = computeFamilyLayout(T7b_consecutive_collateral);
    assertLayoutInvariants(T7b_consecutive_collateral, r7b);
    expect(r7b.nodes.find((n) => n.entityId === "g1_uncle")!.centerX).toBeLessThan(
      r7b.nodes.find((n) => n.entityId === "g2_sis")!.centerX,
    );
    expect(r7b.nodes.find((n) => n.entityId === "g2_uncle")!.centerX).toBeLessThan(
      r7b.nodes.find((n) => n.entityId === "g3_niece")!.centerX,
    );

    const r7c = computeFamilyLayout(T7c_reciprocal_collateral);
    assertLayoutInvariants(T7c_reciprocal_collateral, r7c);
    expect(
      r7c.edges.filter((e) => e.kind === "partner-to-union" && e.isCrossRow).length,
    ).toBeGreaterThan(0);
  });

  it("uses deterministic ID tie-break for same-gender, unknown, and non_binary couples", () => {
    const pairs: Array<{ idA: string; gA: "male" | "female" | "unknown" | "non_binary"; idB: string; gB: "male" | "female" | "unknown" | "non_binary" }> = [
      { idA: "p_a", gA: "female", idB: "p_z", gB: "female" },
      { idA: "p_a", gA: "male", idB: "p_z", gB: "male" },
      { idA: "p_a", gA: "unknown", idB: "p_z", gB: "male" },
      { idA: "p_a", gA: "non_binary", idB: "p_z", gB: "female" },
    ];
    for (const pair of pairs) {
      const graph: FamilyGraph = {
        schemaVersion: 1,
        people: [
          { id: pair.idB, displayName: "B", gender: pair.gB },
          { id: pair.idA, displayName: "A", gender: pair.gA },
        ],
        unions: [{ id: "u1", partnerIds: [pair.idB, pair.idA], childIds: [] }],
      };
      const result = computeFamilyLayout(graph);
      assertLayoutInvariants(graph, result);
      expect(result.nodes.find((n) => n.entityId === pair.idA)!.centerX).toBeLessThan(
        result.nodes.find((n) => n.entityId === pair.idB)!.centerX,
      );
    }
  });

  it("splits only cycle-participating couple units on double-crossed sibling exchange while preserving birthOrderKnown", () => {
    const graph: FamilyGraph = {
      schemaVersion: 1,
      people: [
        { id: "x_m", displayName: "X Father", gender: "male" },
        { id: "x_f", displayName: "X Mother", gender: "female" },
        { id: "y_m", displayName: "Y Father", gender: "male" },
        { id: "y_f", displayName: "Y Mother", gender: "female" },
        { id: "x1", displayName: "X Child 1", gender: "male" },
        { id: "x2", displayName: "X Child 2", gender: "female" },
        { id: "y1", displayName: "Y Child 1", gender: "male" },
        { id: "y2", displayName: "Y Child 2", gender: "female" },
      ],
      unions: [
        { id: "ux", partnerIds: ["x_m", "x_f"], childIds: ["x1", "x2"], birthOrderKnown: true },
        { id: "uy", partnerIds: ["y_m", "y_f"], childIds: ["y1", "y2"], birthOrderKnown: true },
        // Double-crossed sibling exchange: x1 <-> y2 and x2 <-> y1
        { id: "um1", partnerIds: ["x1", "y2"], childIds: [] },
        { id: "um2", partnerIds: ["y1", "x2"], childIds: [] },
      ],
    };

    const result = computeFamilyLayout(graph);
    assertLayoutInvariants(graph, result);
    expect(result.nodes.find((n) => n.entityId === "x1")!.centerX).toBeLessThan(
      result.nodes.find((n) => n.entityId === "x2")!.centerX,
    );
    expect(result.nodes.find((n) => n.entityId === "y1")!.centerX).toBeLessThan(
      result.nodes.find((n) => n.entityId === "y2")!.centerX,
    );
  });
});
