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
