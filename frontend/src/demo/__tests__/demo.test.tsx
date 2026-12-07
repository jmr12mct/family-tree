import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { computeFamilyLayout } from "../../layout/pedigreeLayout";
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
