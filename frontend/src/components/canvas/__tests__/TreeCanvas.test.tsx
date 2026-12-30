import { fireEvent, render, screen } from "@testing-library/react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import type { FamilyGraph, KinshipAnchorLabel } from "../../../api/client";
import { LAYOUT_CONSTANTS } from "../../../layout/types";
import * as pedigreeLayoutModule from "../../../layout/pedigreeLayout";
import { TreeCanvas, type FocusRequest } from "../index";

class JsdomPointerEvent extends MouseEvent {
  readonly pointerId: number;
  constructor(type: string, params: PointerEventInit = {}) {
    super(type, params);
    this.pointerId = params.pointerId ?? 0;
  }
}

beforeAll(() => {
  if (typeof globalThis.PointerEvent === "undefined") {
    vi.stubGlobal("PointerEvent", JsdomPointerEvent);
  }
});

afterAll(() => {
  vi.unstubAllGlobals();
});

const SAMPLE_GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [
    {
      id: "11111111-1111-4111-8111-111111111111",
      displayName: "S. Karpagam with a Very Long Display Name for Ellipsis Check",
      aliases: ["Akka", "Karpu"],
      isPlaceholder: false,
      gender: "female",
      birthDate: { year: 1950, month: 2, day: 15, circa: false, dateNote: null },
      deathDate: null,
      isLiving: true,
      nativePlace: "Marudham",
      notes: null,
    },
    {
      id: "22222222-2222-4222-8222-222222222222",
      displayName: "Unknown Father",
      aliases: [],
      isPlaceholder: true,
      gender: "male",
      birthDate: null,
      deathDate: null,
      isLiving: null,
      nativePlace: "Neythal Puram",
      notes: null,
    },
    {
      id: "33333333-3333-4333-8333-333333333333",
      displayName: "V. Meenakshi",
      aliases: [],
      isPlaceholder: false,
      gender: "female",
      birthDate: { year: 1972, month: null, day: null, circa: true, dateNote: null },
      deathDate: { year: 2020, month: 1, day: null, circa: false, dateNote: null },
      isLiving: false,
      nativePlace: "Kurinji Nagar",
      notes: null,
    },
  ],
  unions: [
    {
      id: "44444444-4444-4444-8444-444444444444",
      partnerIds: [
        "11111111-1111-4111-8111-111111111111",
        "22222222-2222-4222-8222-222222222222",
      ],
      childIds: ["33333333-3333-4333-8333-333333333333"],
      birthOrderKnown: true,
      unionType: "marriage",
      unionStatus: "divorced",
      startDate: null,
      endDate: null,
      notes: null,
    },
  ],
};

// Reciprocal inter-generational collateral diamond (T7c) where at least one
// spouse union must span different rows.
const CROSS_ROW_GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [
    { id: "a_par", displayName: "Family A Parent", aliases: [], isPlaceholder: false, gender: "male" },
    { id: "a_sp", displayName: "Family A First Spouse", aliases: [], isPlaceholder: false, gender: "female" },
    { id: "b_par", displayName: "Family B Parent", aliases: [], isPlaceholder: false, gender: "male" },
    { id: "b_sp", displayName: "Family B First Spouse", aliases: [], isPlaceholder: false, gender: "female" },
    { id: "a_child", displayName: "Family A Child", aliases: [], isPlaceholder: false, gender: "female" },
    { id: "b_child", displayName: "Family B Child", aliases: [], isPlaceholder: false, gender: "female" },
    { id: "r_child1", displayName: "Reciprocal Child 1", aliases: [], isPlaceholder: false, gender: "male" },
    { id: "r_child2", displayName: "Reciprocal Child 2", aliases: [], isPlaceholder: false, gender: "female" },
  ],
  unions: [
    {
      id: "u_a",
      partnerIds: ["a_par", "a_sp"],
      childIds: ["a_child"],
      birthOrderKnown: true,
      unionType: "marriage",
      unionStatus: "active",
    },
    {
      id: "u_b",
      partnerIds: ["b_par", "b_sp"],
      childIds: ["b_child"],
      birthOrderKnown: true,
      unionType: "marriage",
      unionStatus: "active",
    },
    {
      id: "u_recip1",
      partnerIds: ["a_par", "b_child"],
      childIds: ["r_child1"],
      birthOrderKnown: true,
      unionType: "marriage",
      unionStatus: "active",
    },
    {
      id: "u_recip2",
      partnerIds: ["b_par", "a_child"],
      childIds: ["r_child2"],
      birthOrderKnown: true,
      unionType: "marriage",
      unionStatus: "active",
    },
  ],
};

function makeDefaultProps(overrides: Partial<React.ComponentProps<typeof TreeCanvas>> = {}) {
  return {
    graph: SAMPLE_GRAPH,
    selectedPersonId: null,
    selectedUnionId: null,
    highlightedEntityIds: [],
    focusRequest: null,
    isDemoMode: false,
    onSelectPerson: vi.fn(),
    onSelectUnion: vi.fn(),
    onClearSelection: vi.fn(),
    onAddFirstPerson: vi.fn(),
    onTryDemoFamily: vi.fn(),
    ...overrides,
  };
}

describe("TreeCanvas", () => {
  it("renders empty-state onboarding CTAs when graph has zero people", () => {
    const onAddFirstPerson = vi.fn();
    const onTryDemoFamily = vi.fn();

    render(
      <TreeCanvas
        {...makeDefaultProps({
          graph: { schemaVersion: 1, people: [], unions: [] },
          onAddFirstPerson,
          onTryDemoFamily,
        })}
      />,
    );

    expect(screen.getByTestId("tree-canvas-empty")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "+ Add First Person" }));
    expect(onAddFirstPerson).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Try Demo Family" }));
    expect(onTryDemoFamily).toHaveBeenCalledTimes(1);
  });

  it("renders person cards, placeholder cards, union hubs, and edges inside viewport group", () => {
    const onSelectPerson = vi.fn();
    const onSelectUnion = vi.fn();

    render(
      <TreeCanvas
        {...makeDefaultProps({
          selectedPersonId: "11111111-1111-4111-8111-111111111111",
          onSelectPerson,
          onSelectUnion,
        })}
      />,
    );

    expect(screen.getByTestId("canvas-viewport-group")).toBeInTheDocument();

    const p1Card = screen.getByTestId("person-card-11111111-1111-4111-8111-111111111111");
    expect(p1Card).toHaveAttribute("aria-selected", "true");
    expect(p1Card).toHaveTextContent("Living");
    expect(p1Card).toHaveTextContent("b. 1950");
    expect(p1Card).toHaveTextContent("Marudham");
    expect(p1Card).toHaveTextContent("aka Akka +1");

    const p3Card = screen.getByTestId("person-card-33333333-3333-4333-8333-333333333333");
    expect(p3Card).toHaveTextContent("Deceased");
    expect(p3Card).toHaveTextContent("c. 1972 – 2020");

    const phCard = screen.getByTestId("placeholder-card-22222222-2222-4222-8222-222222222222");
    expect(phCard).toHaveTextContent("Placeholder");
    expect(phCard).toHaveTextContent("Unknown Father");

    fireEvent.click(phCard);
    expect(onSelectPerson).toHaveBeenCalledWith("22222222-2222-4222-8222-222222222222");

    const hub = screen.getByTestId("union-hub-44444444-4444-4444-8444-444444444444");
    expect(hub).toHaveAttribute("data-union-status", "divorced");
    fireEvent.click(hub);
    expect(onSelectUnion).toHaveBeenCalledWith("44444444-4444-4444-8444-444444444444");
  });

  it("renders cross-row spouse edges with data-cross-row='true'", () => {
    render(<TreeCanvas {...makeDefaultProps({ graph: CROSS_ROW_GRAPH })} />);

    const edgeLayer = screen.getByTestId("canvas-edge-layer");
    const crossRowPaths = edgeLayer.querySelectorAll('path[data-cross-row="true"]');
    expect(crossRowPaths.length).toBeGreaterThan(0);
  });

  it("pans without clearing selection when dragged > 4px, and clears selection on clean background click", () => {
    const onClearSelection = vi.fn();
    render(<TreeCanvas {...makeDefaultProps({ onClearSelection })} />);

    const svg = screen.getByLabelText("Family tree canvas");
    const viewportGroup = screen.getByTestId("canvas-viewport-group");
    const initialTransform = viewportGroup.getAttribute("transform");

    // Drag 20px right, 15px down (> 4px threshold)
    fireEvent.pointerDown(svg, { pointerId: 1, button: 0, clientX: 100, clientY: 100 });
    fireEvent.pointerMove(svg, { pointerId: 1, clientX: 120, clientY: 115 });
    fireEvent.pointerUp(svg, { pointerId: 1, clientX: 120, clientY: 115 });

    expect(onClearSelection).not.toHaveBeenCalled();
    expect(viewportGroup.getAttribute("transform")).not.toBe(initialTransform);
    expect(viewportGroup.getAttribute("transform")).toContain("translate(20, 15)");

    // Clean click (0px movement) clears selection (jsdom 31 enforces W3C primary mouse pointerId = 1)
    fireEvent.pointerDown(svg, { pointerId: 1, button: 0, clientX: 50, clientY: 50 });
    fireEvent.pointerUp(svg, { pointerId: 1, clientX: 50, clientY: 50 });
    expect(onClearSelection).toHaveBeenCalledTimes(1);
  });

  it("supports zoom in, zoom out, fit to screen, wheel zoom, and focusRequest centering without recomputing layout", () => {
    const layoutSpy = vi.spyOn(pedigreeLayoutModule, "computeFamilyLayout");
    const { rerender } = render(<TreeCanvas {...makeDefaultProps()} />);
    expect(layoutSpy).toHaveBeenCalledTimes(1);

    const zoomLabel = screen.getByTestId("canvas-zoom-label");
    expect(zoomLabel).toHaveTextContent("100%");

    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(zoomLabel).toHaveTextContent("120%");

    fireEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(zoomLabel).toHaveTextContent("100%");

    fireEvent.click(screen.getByRole("button", { name: "Fit to screen" }));
    expect(screen.getByTestId("canvas-viewport-group").getAttribute("transform")).toContain("translate(");

    // Wheel zoom
    const svg = screen.getByLabelText("Family tree canvas");
    fireEvent.wheel(svg, { deltaY: -100, clientX: 200, clientY: 200 });

    // Focus request updates viewport transform without recomputing layout
    const focusRequest: FocusRequest = {
      entityId: "33333333-3333-4333-8333-333333333333",
      nonce: 1,
    };
    rerender(<TreeCanvas {...makeDefaultProps({ focusRequest })} />);
    expect(layoutSpy).toHaveBeenCalledTimes(1);

    const scaleMatch = /scale\(([^)]+)\)/.exec(
      screen.getByTestId("canvas-viewport-group").getAttribute("transform") ?? "",
    );
    expect(scaleMatch).not.toBeNull();
    expect(Number(scaleMatch?.[1])).toBeGreaterThanOrEqual(0.85);

    layoutSpy.mockRestore();
  });

  it("renders Anchor and bilingual kinship badges on PersonCard and PlaceholderCard while preserving fixed dimensions in both Personal and Demo Mode", () => {
    const p1Id = "11111111-1111-4111-8111-111111111111";
    const phId = "22222222-2222-4222-8222-222222222222";
    const p3Id = "33333333-3333-4333-8333-333333333333";

    const kinshipLabelsByPersonId: Record<string, KinshipAnchorLabel> = {
      [phId]: {
        primaryLabel: "Kanavar / கணவர்",
        romanized: "Kanavar",
        tamilScript: "கணவர்",
        englishGloss: "Husband",
        hopCount: 1,
        isConsanguineal: false,
        fallbackApplied: false,
      },
      [p3Id]: {
        primaryLabel: "Magal / மகள்",
        romanized: "Magal",
        tamilScript: "மகள்",
        englishGloss: "Daughter",
        hopCount: 1,
        isConsanguineal: true,
        fallbackApplied: false,
      },
    };

    const { rerender } = render(
      <TreeCanvas
        {...makeDefaultProps({
          anchorPersonId: p1Id,
          kinshipLabelsByPersonId,
          isDemoMode: false,
        })}
      />,
    );

    expect(LAYOUT_CONSTANTS.personWidth).toBe(180);
    expect(LAYOUT_CONSTANTS.personHeight).toBe(76);
    expect(LAYOUT_CONSTANTS.placeholderWidth).toBe(150);
    expect(LAYOUT_CONSTANTS.placeholderHeight).toBe(52);

    const anchorBadge = screen.getByTestId(`kinship-badge-${p1Id}`);
    expect(anchorBadge).toHaveTextContent("Anchor");
    expect(screen.getByTestId(`person-card-${p1Id}`)).toHaveClass("is-anchor");

    const phBadge = screen.getByTestId(`kinship-badge-${phId}`);
    expect(phBadge).toHaveTextContent("Kanavar / கணவர்");
    expect(phBadge).toHaveAttribute("title", "Kanavar / கணவர் — Husband");
    expect(phBadge.closest(".placeholder-card-meta")).not.toBeNull();

    const childBadge = screen.getByTestId(`kinship-badge-${p3Id}`);
    expect(childBadge).toHaveTextContent("Magal / மகள்");
    expect(childBadge).toHaveAttribute("title", "Magal / மகள் — Daughter");

    // Demo Mode also renders anchor & kinship badges when provided
    rerender(
      <TreeCanvas
        {...makeDefaultProps({
          anchorPersonId: p1Id,
          kinshipLabelsByPersonId,
          isDemoMode: true,
        })}
      />,
    );
    expect(screen.getByTestId(`kinship-badge-${p1Id}`)).toHaveTextContent(
      "Anchor",
    );
    expect(screen.getByTestId(`kinship-badge-${phId}`)).toHaveTextContent(
      "Kanavar / கணவர்",
    );
    expect(screen.getByTestId(`kinship-badge-${p3Id}`)).toHaveTextContent(
      "Magal / மகள்",
    );
  });

  it("fits wide graphs below 20% down to 5% and clamps manual zoom-out at 5% (#57)", () => {
    const wideGraph: FamilyGraph = {
      schemaVersion: 1,
      people: Array.from({ length: 50 }, (_, idx) => ({
        id: `wide-${String(idx).padStart(2, "0")}`,
        displayName: `Person ${idx}`,
        aliases: [],
        isPlaceholder: false,
        gender: "unknown" as const,
      })),
      unions: [],
    };

    render(<TreeCanvas {...makeDefaultProps({ graph: wideGraph })} />);

    // Fit to screen on 50 horizontal cards (~11,000px wide) inside fallback 800x600 viewport
    fireEvent.click(screen.getByRole("button", { name: "Fit to screen" }));
    const fitTransform =
      screen.getByTestId("canvas-viewport-group").getAttribute("transform") ?? "";
    const fitScaleMatch = /scale\(([^)]+)\)/.exec(fitTransform);
    expect(fitScaleMatch).not.toBeNull();
    const fitScale = Number(fitScaleMatch?.[1]);
    expect(fitScale).toBeLessThan(0.2);
    expect(fitScale).toBeGreaterThanOrEqual(0.05);

    // Manual zoom-out clamps strictly at 5% (0.05)
    const zoomOutBtn = screen.getByRole("button", { name: "Zoom out" });
    for (let i = 0; i < 25; i++) {
      fireEvent.click(zoomOutBtn);
    }
    const minTransform =
      screen.getByTestId("canvas-viewport-group").getAttribute("transform") ?? "";
    const minScaleMatch = /scale\(([^)]+)\)/.exec(minTransform);
    expect(minScaleMatch).not.toBeNull();
    expect(Number(minScaleMatch?.[1])).toBeCloseTo(0.05, 5);
    expect(screen.getByTestId("canvas-zoom-label")).toHaveTextContent("5%");
  });
});
