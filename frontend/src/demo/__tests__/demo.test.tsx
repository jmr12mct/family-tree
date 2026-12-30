import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { FamilyGraph } from "../../api/client";
import { computeFamilyLayout } from "../../layout/pedigreeLayout";
import { LAYOUT_CONSTANTS, type LayoutNode } from "../../layout/types";
import {
  DEMO_PRESETS,
  DemoBanner,
  SIMPLE_DEMO_GRAPH,
  TAMIL_DEMO_GRAPH,
  getDemoKinshipBetween,
  getDemoKinshipFrom,
} from "../index";

const UUID_V4_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

describe("Demo fixtures", () => {
  it("provides valid schemaVersion 1 presets with canonical sorted UUIDv4 IDs and layout compatibility", () => {
    for (const preset of Object.values(DEMO_PRESETS)) {
      const { graph } = preset;
      expect(graph.schemaVersion).toBe(1);

      const people = graph.people ?? [];
      const unions = graph.unions ?? [];

      const personIds = people.map((p) => p.id);
      const unionIds = unions.map((u) => u.id);

      for (const id of [...personIds, ...unionIds]) {
        expect(id).toMatch(UUID_V4_RE);
      }

      expect(personIds).toEqual([...personIds].sort());
      expect(unionIds).toEqual([...unionIds].sort());

      for (const person of people) {
        if (person.isLiving === true) {
          expect(person.deathDate).toBeNull();
        }
      }

      const layout = computeFamilyLayout({
        schemaVersion: graph.schemaVersion,
        people,
        unions,
      });
      expect(layout.nodes.length).toBe(people.length + unions.length);
      expect(layout.bounds.width).toBeGreaterThan(0);
      expect(layout.bounds.height).toBeGreaterThan(0);
    }

    expect((SIMPLE_DEMO_GRAPH.people ?? []).length).toBeGreaterThanOrEqual(6);
    expect((SIMPLE_DEMO_GRAPH.people ?? []).length).toBeLessThanOrEqual(8);

    const tamilPeople = TAMIL_DEMO_GRAPH.people ?? [];
    const tamilUnions = TAMIL_DEMO_GRAPH.unions ?? [];
    expect(tamilPeople.length).toBeGreaterThanOrEqual(18);
    expect(tamilPeople.length).toBeLessThanOrEqual(26);
    expect(tamilPeople.some((p) => p.isPlaceholder)).toBe(true);
    expect(tamilPeople.some((p) => (p.aliases ?? []).length > 0)).toBe(true);
    expect(tamilUnions.some((u) => u.unionStatus === "divorced")).toBe(true);
    expect(
      tamilUnions.some(
        (u) =>
          u.birthOrderKnown &&
          (u.childIds ?? []).join(",") !== [...(u.childIds ?? [])].sort().join(","),
      ),
    ).toBe(true);
  });

  it("satisfies all ADR-002 layout invariants (zero overlaps, minGutter >= 32, y monotonicity, birthOrderKnown, determinism) on simple and tamil presets", () => {
    for (const preset of Object.values(DEMO_PRESETS)) {
      const { graph } = preset;
      const people = graph.people ?? [];
      const unions = graph.unions ?? [];
      const normalizedGraph = {
        schemaVersion: graph.schemaVersion,
        people,
        unions,
      };
      const layout = computeFamilyLayout(normalizedGraph);

      const personNodeById = new Map<string, LayoutNode>();
      const unionNodeById = new Map<string, LayoutNode>();
      for (const node of layout.nodes) {
        if (node.kind === "union") {
          unionNodeById.set(node.entityId, node);
        } else {
          personNodeById.set(node.entityId, node);
        }
      }

      for (let i = 0; i < layout.nodes.length; i++) {
        const a = layout.nodes[i];
        for (let j = i + 1; j < layout.nodes.length; j++) {
          const b = layout.nodes[j];
          const yOverlap =
            a.y < b.y + b.height - 0.01 && b.y < a.y + a.height - 0.01;
          const xOverlap =
            a.x < b.x + b.width - 0.01 && b.x < a.x + a.width - 0.01;
          expect(xOverlap && yOverlap).toBe(false);
          if (yOverlap) {
            const hGap = Math.max(b.x - (a.x + a.width), a.x - (b.x + b.width));
            expect(hGap).toBeGreaterThanOrEqual(LAYOUT_CONSTANTS.horizontalGutter - 0.02);
          }
        }
      }

      for (const union of unions) {
        const uNode = unionNodeById.get(union.id);
        expect(uNode).toBeDefined();
        if (!uNode) continue;

        for (const pid of union.partnerIds) {
          const pNode = personNodeById.get(pid);
          expect(pNode).toBeDefined();
          if (pNode) {
            expect(pNode.y + pNode.height).toBeLessThan(uNode.y);
          }
        }

        const cids = union.childIds ?? [];
        for (const cid of cids) {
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

        if (union.birthOrderKnown && cids.length > 1) {
          for (let i = 0; i < cids.length - 1; i++) {
            const left = personNodeById.get(cids[i]);
            const right = personNodeById.get(cids[i + 1]);
            expect(left).toBeDefined();
            expect(right).toBeDefined();
            if (left && right) {
              expect(left.centerX).toBeLessThan(right.centerX);
            }
          }
        }
      }

      const reversedGraph: FamilyGraph = {
        schemaVersion: graph.schemaVersion,
        people: [...people].reverse(),
        unions: [...unions].reverse().map((u) => ({
          ...u,
          partnerIds: [...u.partnerIds].reverse(),
          childIds: u.birthOrderKnown ? u.childIds : [...(u.childIds ?? [])].reverse(),
        })),
      };
      const reversedLayout = computeFamilyLayout({
        schemaVersion: reversedGraph.schemaVersion,
        people: reversedGraph.people ?? [],
        unions: reversedGraph.unions ?? [],
      });
      expect(JSON.stringify(reversedLayout)).toBe(JSON.stringify(layout));
    }
  });
});

describe("DemoBanner", () => {
  it("renders DEMO MODE badge, preset switchers, sample download, and exit button with zero fetch calls", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const onSelectPreset = vi.fn();
    const onDownloadSampleJson = vi.fn();
    const onExitDemo = vi.fn();

    render(
      <DemoBanner
        activePreset="simple"
        onSelectPreset={onSelectPreset}
        onDownloadSampleJson={onDownloadSampleJson}
        onExitDemo={onExitDemo}
      />,
    );

    expect(screen.getByText("DEMO MODE")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Simple Family" }),
    ).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(
      screen.getByRole("button", { name: "Tamil Multi-Generation" }),
    );
    expect(onSelectPreset).toHaveBeenCalledWith("tamil");

    fireEvent.click(
      screen.getByRole("button", { name: "Download Sample JSON" }),
    );
    expect(onDownloadSampleJson).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Exit Demo" }));
    expect(onExitDemo).toHaveBeenCalledTimes(1);

    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });
});

describe("Demo kinship lookup helpers", () => {
  const MURUGAN_ID = "c24e20f7-50fd-4cfc-acd3-2cd6fab23196";
  const MEENAKSHI_ID = "d9ed4d1c-4e13-43a9-b013-c7b8c8410fd3";
  const SENTHIL_ID = "1897fbd0-3d34-4903-a3f8-7744328ada71";

  it("returns precomputed anchor labels and dual uncle-niece paths offline with zero fetch calls", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");

    const enFrom = getDemoKinshipFrom("tamil", MURUGAN_ID, "en-generic");
    expect(enFrom.egoId).toBe(MURUGAN_ID);
    expect(enFrom.pack).toBe("en-generic");
    expect(enFrom.labels?.[MEENAKSHI_ID]?.primaryLabel).toBe("Wife");
    expect(enFrom.labels?.[SENTHIL_ID]?.primaryLabel).toBe("Cross-Nephew");

    const taFrom = getDemoKinshipFrom("tamil", MURUGAN_ID, "ta-IN");
    expect(taFrom.labels?.[MEENAKSHI_ID]?.primaryLabel).toBe("Manaivi / மனைவி");
    expect(taFrom.labels?.[SENTHIL_ID]?.primaryLabel).toBe("Marumagan / மருமகன்");

    const enBetween = getDemoKinshipBetween(
      "tamil",
      MEENAKSHI_ID,
      MURUGAN_ID,
      "en-generic",
    );
    expect(enBetween.primary?.primaryLabel).toBe("Husband");
    expect(
      (enBetween.secondary ?? []).some(
        (path) => path.primaryLabel === "Mother's Brother",
      ),
    ).toBe(true);

    const taBetween = getDemoKinshipBetween(
      "tamil",
      MEENAKSHI_ID,
      MURUGAN_ID,
      "ta-IN",
    );
    expect(taBetween.primary?.primaryLabel).toBe("Kanavar / கணவர்");
    expect(
      (taBetween.secondary ?? []).some(
        (path) => path.primaryLabel === "Maama / மாமா",
      ),
    ).toBe(true);

    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });

  it("serves extended Tamil kinship (Kollu, Orappadi, co-spouse suppression, 4-hop parallel) offline with zero fetch calls", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const NILAN = "587b1d81-e31b-40f5-9b17-6df6f4d16628";
    const SUNDARAM = "48772dec-beaa-47c3-8f21-c61adef638bc";
    const KAVITHA = "8aa14e95-c343-4dd3-a072-2002a98f59c2";
    const PONNI = "759fec09-a237-4ef1-b5e9-56b9e26256af";
    const TAMILARASI = "9358dbb9-8d74-4434-98af-df85047f8bc0";
    const ILAKKIYA = "4dd02eb8-8f5a-47a4-96a6-7dcaaaf2ea9e";
    const ARAVIND = "2fd58f14-1757-435a-a7c2-1eb2db615517";
    const VELMURUGAN = "a3dcb852-bc29-452c-8862-c4b0c3e3d790";

    // 1. Kollu (UAT-10)
    const kolluTa = getDemoKinshipBetween("tamil", NILAN, SUNDARAM, "ta-IN");
    expect(kolluTa.primary?.primaryLabel).toBe("Kollu Thatha / கொள்ளுத் தாத்தா");
    expect(kolluTa.primary?.englishGloss).toBe("Father's Father's Father");
    expect(
      getDemoKinshipBetween("tamil", NILAN, SUNDARAM, "en-generic").primary
        ?.primaryLabel,
    ).toBe("Great-Grandfather");
    expect(
      getDemoKinshipBetween("tamil", SUNDARAM, NILAN, "ta-IN").primary
        ?.primaryLabel,
    ).toBe("Kollu Peran / கொள்ளுப் பேரன்");
    expect(
      getDemoKinshipBetween("tamil", SUNDARAM, NILAN, "en-generic").primary
        ?.primaryLabel,
    ).toBe("Great-Grandson");
    expect(
      getDemoKinshipFrom("tamil", NILAN, "ta-IN").labels?.[SUNDARAM]
        ?.primaryLabel,
    ).toBe(kolluTa.primary?.primaryLabel);

    // 2. Orappadi (UAT-08): secondary only; Tier 3 primary outranks it.
    for (const ego of [KAVITHA, PONNI]) {
      const ta = getDemoKinshipBetween("tamil", ego, MEENAKSHI_ID, "ta-IN");
      expect(
        (ta.secondary ?? []).some(
          (path) => path.primaryLabel === "Orappadi / ஓரப்படி",
        ),
      ).toBe(true);
      const en = getDemoKinshipBetween(
        "tamil",
        ego,
        MEENAKSHI_ID,
        "en-generic",
      );
      expect(
        (en.secondary ?? []).some(
          (path) => path.primaryLabel === "Husband's Brother's Wife",
        ),
      ).toBe(true);
    }
    const meenakshiToKavitha = getDemoKinshipBetween(
      "tamil",
      MEENAKSHI_ID,
      KAVITHA,
      "ta-IN",
    );
    expect(meenakshiToKavitha.primary?.primaryLabel).toBe("Athai / அத்தை");
    expect(
      (meenakshiToKavitha.secondary ?? []).some(
        (path) => path.primaryLabel === "Orappadi / ஓரப்படி",
      ),
    ).toBe(true);

    // 3. Co-spouse suppression
    expect(
      getDemoKinshipBetween("tamil", KAVITHA, TAMILARASI, "ta-IN"),
    ).toMatchObject({
      primary: null,
      secondary: [],
      message: "No relationship path within 8 hops.",
    });

    // 4. 4-hop parallel (UAT-09)
    const nilanIlakkiyaTa = getDemoKinshipBetween(
      "tamil",
      NILAN,
      ILAKKIYA,
      "ta-IN",
    );
    expect(nilanIlakkiyaTa.primary?.primaryLabel).toBe("Athai / அத்தை");
    expect(nilanIlakkiyaTa.primary?.englishGloss).toBe(
      "Father's Father's Elder Brother's Daughter",
    );
    expect(
      getDemoKinshipBetween("tamil", NILAN, ILAKKIYA, "en-generic").primary
        ?.primaryLabel,
    ).toBe("Father's Cousin (Aunt)");
    const ilakkiyaNilanTa = getDemoKinshipBetween(
      "tamil",
      ILAKKIYA,
      NILAN,
      "ta-IN",
    );
    expect(ilakkiyaNilanTa.primary?.primaryLabel).toBe("Marumagan / மருமகன்");
    expect(ilakkiyaNilanTa.primary?.fallbackApplied).toBe(false);
    expect(
      getDemoKinshipBetween("tamil", ILAKKIYA, NILAN, "en-generic").primary
        ?.primaryLabel,
    ).toBe("Cousin's Son");
    expect(
      getDemoKinshipBetween("tamil", NILAN, ARAVIND, "ta-IN").primary
        ?.primaryLabel,
    ).toBe("Periyappa / பெரியப்பா");
    expect(
      getDemoKinshipBetween("tamil", NILAN, ARAVIND, "en-generic").primary
        ?.primaryLabel,
    ).toBe("Father's Elder Cousin (Uncle)");
    const aravindNilan = getDemoKinshipBetween(
      "tamil",
      ARAVIND,
      NILAN,
      "en-generic",
    );
    expect(aravindNilan.primary?.primaryLabel).toBe("Cousin's Son");
    expect(aravindNilan.primary?.fallbackApplied).toBe(true);

    // 5. Non-match guard
    const velmuruganKavitha = getDemoKinshipBetween(
      "tamil",
      VELMURUGAN,
      KAVITHA,
      "en-generic",
    );
    expect(velmuruganKavitha.primary?.primaryLabel).toBe(
      "Wife's Younger Brother's Wife",
    );
    expect(velmuruganKavitha.primary?.fallbackApplied).toBe(true);
    expect(velmuruganKavitha.primary?.primaryLabel).not.toContain("Sagalai");
    expect(velmuruganKavitha.primary?.primaryLabel).not.toContain("Orappadi");

    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });

  it("handles same-person and missing-pair edge cases cleanly", () => {
    const samePerson = getDemoKinshipBetween(
      "simple",
      "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
      "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
      "en-generic",
    );
    expect(samePerson).toEqual({
      egoId: "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
      targetId: "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
      pack: "en-generic",
      primary: null,
      secondary: [],
      message: "Same person selected.",
    });

    const missingPair = getDemoKinshipBetween(
      "simple",
      "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
      "00000000-0000-4000-8000-000000000000",
      "ta-IN",
    );
    expect(missingPair).toEqual({
      egoId: "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
      targetId: "00000000-0000-4000-8000-000000000000",
      pack: "ta-IN",
      primary: null,
      secondary: [],
      message: "No relationship path within 8 hops.",
    });

    const missingFrom = getDemoKinshipFrom(
      "simple",
      "00000000-0000-4000-8000-000000000000",
      "en-generic",
    );
    expect(missingFrom).toEqual({
      egoId: "00000000-0000-4000-8000-000000000000",
      pack: "en-generic",
      labels: {},
    });
  });
});
