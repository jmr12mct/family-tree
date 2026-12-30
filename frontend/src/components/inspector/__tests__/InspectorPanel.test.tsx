import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { FamilyGraph, Person, Union } from "../../../api/client";
import { InspectorPanel, type InspectorPanelProps } from "../index";

const P1: Person = {
  id: "11111111-1111-4111-8111-111111111111",
  displayName: "R. Senthil",
  aliases: ["Kutty"],
  isPlaceholder: false,
  gender: "male",
  birthDate: { year: 1965, month: null, day: null, circa: false, dateNote: null },
  deathDate: null,
  isLiving: null,
  nativePlace: "Marudham",
  notes: "Eldest branch",
};

const P2: Person = {
  id: "22222222-2222-4222-8222-222222222222",
  displayName: "S. Kavitha",
  aliases: [],
  isPlaceholder: false,
  gender: "female",
  birthDate: { year: 1968, month: null, day: null, circa: false, dateNote: null },
  deathDate: null,
  isLiving: true,
  nativePlace: "Mullaiyur",
  notes: null,
};

const C1: Person = {
  id: "33333333-3333-4333-8333-333333333333",
  displayName: "S. Anbu",
  aliases: [],
  isPlaceholder: false,
  gender: "male",
  birthDate: { year: 1995, month: null, day: null, circa: false, dateNote: null },
  deathDate: null,
  isLiving: true,
  nativePlace: null,
  notes: null,
};

const C2: Person = {
  id: "44444444-4444-4444-8444-444444444444",
  displayName: "S. Meena",
  aliases: [],
  isPlaceholder: false,
  gender: "female",
  birthDate: { year: 1992, month: null, day: null, circa: false, dateNote: null },
  deathDate: null,
  isLiving: true,
  nativePlace: null,
  notes: null,
};

const PLACEHOLDER_FATHER: Person = {
  id: "55555555-5555-4555-8555-555555555555",
  displayName: "Unknown Father",
  aliases: [],
  isPlaceholder: true,
  gender: "male",
  birthDate: null,
  deathDate: null,
  isLiving: null,
  nativePlace: null,
  notes: null,
};

const U1: Union = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  partnerIds: [P1.id, P2.id],
  childIds: [C1.id, C2.id],
  birthOrderKnown: false,
  unionType: "marriage",
  unionStatus: "active",
  startDate: null,
  endDate: null,
  notes: null,
};

const U2: Union = {
  id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  partnerIds: [P1.id],
  childIds: [],
  birthOrderKnown: true,
  unionType: "partnership",
  unionStatus: "divorced",
  startDate: { year: 1988, month: null, day: null, circa: true, dateNote: null },
  endDate: null,
  notes: "Prior union",
};

const GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [P1, P2, C1, C2, PLACEHOLDER_FATHER],
  unions: [U1, U2],
};

function makeProps(overrides: Partial<InspectorPanelProps> = {}): InspectorPanelProps {
  return {
    graph: GRAPH,
    selectedPersonId: null,
    selectedUnionId: null,
    isCreatingPerson: false,
    isDemoMode: false,
    isMutating: false,
    errorMessage: null,
    onDismissError: vi.fn(),
    onCancelCreatePerson: vi.fn(),
    onSelectPerson: vi.fn(),
    onSelectUnion: vi.fn(),
    onCreatePerson: vi.fn().mockResolvedValue(undefined),
    onUpdatePerson: vi.fn().mockResolvedValue(undefined),
    onUpdateUnion: vi.fn().mockResolvedValue(undefined),
    onAddSpouse: vi.fn().mockResolvedValue(undefined),
    onAddChild: vi.fn().mockResolvedValue(undefined),
    onAddParents: vi.fn().mockResolvedValue(undefined),
    onAddSibling: vi.fn().mockResolvedValue(undefined),
    onOpenMergeModal: vi.fn(),
    onRequestDeletePerson: vi.fn(),
    onRequestDeleteUnion: vi.fn(),
    onExitDemoMode: vi.fn(),
    ...overrides,
  };
}

describe("InspectorPanel", () => {
  it("renders empty state when nothing is selected", () => {
    render(<InspectorPanel {...makeProps()} />);
    expect(
      screen.getByText(/Select a person or union on the tree to view or edit details/i),
    ).toBeInTheDocument();
  });

  it("handles 3-state liveness transitions and enforces PersonUpdate nullability", async () => {
    const onUpdatePerson = vi.fn().mockResolvedValue(undefined);
    render(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
          onUpdatePerson,
        })}
      />,
    );

    expect(screen.getByLabelText("Native Place (Ooru)")).toHaveValue("Marudham");

    const deathFieldset = screen.getByRole("group", { name: "Death Date" });
    const deathYearInput = within(deathFieldset).getByLabelText("Year");
    expect(deathYearInput).toBeEnabled();

    // Entering deathDate while Unknown auto-switches to Deceased
    fireEvent.change(deathYearInput, { target: { value: "2020" } });
    expect(screen.getByRole("button", { name: "Deceased" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    // Living button remains clickable, clears deathDate, disables deathDate, and shows notice
    const livingBtn = screen.getByRole("button", { name: "Living" });
    expect(livingBtn).toBeEnabled();
    fireEvent.click(livingBtn);

    expect(livingBtn).toHaveAttribute("aria-pressed", "true");
    expect(deathYearInput).toBeDisabled();
    expect(deathYearInput).toHaveValue(null);
    expect(
      screen.getByText("Death date cleared because status was set to Living."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      expect(onUpdatePerson).toHaveBeenCalledTimes(1);
    });

    const [calledId, payload] = onUpdatePerson.mock.calls[0];
    expect(calledId).toBe(P1.id);
    expect(payload).toMatchObject({
      displayName: "R. Senthil",
      aliases: ["Kutty"],
      isPlaceholder: false,
      gender: "male",
      isLiving: true,
      deathDate: null,
      nativePlace: "Marudham",
    });
    expect(payload.isPlaceholder).not.toBeNull();
    expect(payload.gender).not.toBeNull();
    expect(payload.aliases).not.toBeNull();
    expect(payload.displayName).not.toBeNull();
  });

  it("manages aliases[] validation (trim, dedupe against displayName/existing, remove)", () => {
    render(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
        })}
      />,
    );

    const aliasInput = screen.getByLabelText("Aliases / Pet Names");
    const addBtn = screen.getByRole("button", { name: "Add Alias" });

    // Reject duplicate of displayName (case-insensitive)
    fireEvent.change(aliasInput, { target: { value: "r. senthil" } });
    fireEvent.click(addBtn);
    expect(screen.getByRole("alert")).toHaveTextContent(
      /cannot match the person's display name/i,
    );

    // Reject duplicate of existing alias
    fireEvent.change(aliasInput, { target: { value: "kutty" } });
    fireEvent.click(addBtn);
    expect(screen.getByRole("alert")).toHaveTextContent(/already listed/i);

    // Add valid trimmed alias
    fireEvent.change(aliasInput, { target: { value: "  Chinna  " } });
    fireEvent.click(addBtn);
    expect(screen.getByText("Chinna")).toBeInTheDocument();

    // Remove existing alias
    fireEvent.click(screen.getByRole("button", { name: "Remove alias Kutty" }));
    expect(screen.queryByText("Kutty")).not.toBeInTheDocument();
  });

  it("shows placeholder promotion banner and supports promoting or merging", () => {
    const onOpenMergeModal = vi.fn();
    render(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: PLACEHOLDER_FATHER.id,
          onOpenMergeModal,
        })}
      />,
    );

    expect(screen.getByText("Unknown / Placeholder profile", { selector: "p" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Promote to Named Profile" }));
    expect(screen.getByLabelText("Display Name")).toHaveValue("");
    expect(screen.getByLabelText("Unknown / Placeholder profile")).not.toBeChecked();

    fireEvent.click(screen.getByRole("button", { name: "Merge with Existing" }));
    expect(onOpenMergeModal).toHaveBeenCalledWith(PLACEHOLDER_FATHER.id);
  });

  it("reorders childIds with Move Up/Move Down and enforces UnionUpdate nullability", async () => {
    const onUpdateUnion = vi.fn().mockResolvedValue(undefined);
    render(
      <InspectorPanel
        {...makeProps({
          selectedUnionId: U1.id,
          onUpdateUnion,
        })}
      />,
    );

    const moveAnbuUp = screen.getByRole("button", { name: "Move S. Anbu up" });
    const moveMeenaDown = screen.getByRole("button", { name: "Move S. Meena down" });
    const moveMeenaUp = screen.getByRole("button", { name: "Move S. Meena up" });
    expect(moveAnbuUp).toBeDisabled();
    expect(moveMeenaDown).toBeDisabled();

    fireEvent.click(moveMeenaUp);
    fireEvent.click(
      screen.getByLabelText("Birth order known (left-to-right)"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Save Union" }));

    await waitFor(() => {
      expect(onUpdateUnion).toHaveBeenCalledTimes(1);
    });

    const [unionId, unionPayload] = onUpdateUnion.mock.calls[0];
    expect(unionId).toBe(U1.id);
    expect(unionPayload).toEqual({
      unionType: "marriage",
      unionStatus: "active",
      startDate: null,
      endDate: null,
      notes: null,
      birthOrderKnown: true,
      childIds: [C2.id, C1.id],
    });
  });

  it("switches among multiple partner unions inside Person Inspector", () => {
    render(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
        })}
      />,
    );

    const unionSwitcher = screen.getByLabelText("Select Union");
    expect(unionSwitcher).toHaveValue(U1.id);
    fireEvent.change(unionSwitcher, { target: { value: U2.id } });
    expect(unionSwitcher).toHaveValue(U2.id);
    expect(screen.getByLabelText("Union Notes")).toHaveValue("Prior union");
  });

  it("supports Create Mode and disables edits in Demo Mode", async () => {
    const onCreatePerson = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(
      <InspectorPanel
        {...makeProps({
          isCreatingPerson: true,
          onCreatePerson,
        })}
      />,
    );

    fireEvent.change(screen.getByLabelText("Display Name"), {
      target: { value: "K. Murugan" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Person" }));

    await waitFor(() => {
      expect(onCreatePerson).toHaveBeenCalledWith(
        expect.objectContaining({
          displayName: "K. Murugan",
          isPlaceholder: false,
          gender: "unknown",
        }),
      );
    });

    rerender(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
          isDemoMode: true,
        })}
      />,
    );

    expect(screen.getByText(/Demo Mode is read-only/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete Person" })).toBeDisabled();
  });

  it("clears nativePlace and notes whitespace to null and reorders 3-child union", async () => {
    const onUpdatePerson = vi.fn().mockResolvedValue(undefined);
    const onUpdateUnion = vi.fn().mockResolvedValue(undefined);

    const thirdChild: Person = {
      id: "66666666-6666-4666-8666-666666666666",
      displayName: "S. Kavin",
      aliases: [],
      isPlaceholder: false,
      gender: "male",
      birthDate: { year: 1998, month: null, day: null, circa: false, dateNote: null },
      deathDate: null,
      isLiving: true,
      nativePlace: null,
      notes: null,
    };
    const threeChildUnion: Union = {
      ...U1,
      childIds: [C1.id, C2.id, thirdChild.id],
      notes: "Existing union notes",
    };
    const graph3: FamilyGraph = {
      schemaVersion: 1,
      people: [P1, P2, C1, C2, thirdChild],
      unions: [threeChildUnion],
    };

    const { rerender } = render(
      <InspectorPanel
        {...makeProps({
          graph: graph3,
          selectedPersonId: P1.id,
          onUpdatePerson,
          onUpdateUnion,
        })}
      />,
    );

    fireEvent.change(screen.getByLabelText("Native Place (Ooru)"), {
      target: { value: "   " },
    });
    fireEvent.change(screen.getByLabelText("Notes"), {
      target: { value: "   " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      expect(onUpdatePerson).toHaveBeenCalledTimes(1);
    });
    expect(onUpdatePerson.mock.calls[0][1]).toMatchObject({
      nativePlace: null,
      notes: null,
    });

    rerender(
      <InspectorPanel
        {...makeProps({
          graph: graph3,
          selectedUnionId: threeChildUnion.id,
          onUpdatePerson,
          onUpdateUnion,
        })}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Move S. Kavin up" }));
    fireEvent.click(screen.getByRole("button", { name: "Move S. Kavin up" }));
    fireEvent.change(screen.getByLabelText("Union Notes"), {
      target: { value: "   " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Union" }));

    await waitFor(() => {
      expect(onUpdateUnion).toHaveBeenCalledTimes(1);
    });
    expect(onUpdateUnion).toHaveBeenCalledWith(threeChildUnion.id, {
      unionType: "marriage",
      unionStatus: "active",
      startDate: null,
      endDate: null,
      notes: null,
      birthOrderKnown: false,
      childIds: [thirdChild.id, C1.id, C2.id],
    });
  });

  it("preserves unsaved person draft edits and selected switcher union when unions update for the same person", () => {
    const { rerender } = render(
      <InspectorPanel
        {...makeProps({
          graph: GRAPH,
          selectedPersonId: P1.id,
        })}
      />,
    );

    const personNotes = screen.getByLabelText("Notes");
    fireEvent.change(personNotes, {
      target: { value: "Unsaved draft notes for Senthil" },
    });

    const unionSwitcher = screen.getByLabelText("Select Union");
    expect(unionSwitcher).toHaveValue(U1.id);
    fireEvent.change(unionSwitcher, { target: { value: U2.id } });
    expect(unionSwitcher).toHaveValue(U2.id);

    const updatedU2: Union = {
      ...U2,
      notes: "Updated prior union notes",
    };
    const updatedGraph: FamilyGraph = {
      ...GRAPH,
      unions: [U1, updatedU2],
    };

    rerender(
      <InspectorPanel
        {...makeProps({
          graph: updatedGraph,
          selectedPersonId: P1.id,
        })}
      />,
    );

    expect(screen.getByLabelText("Select Union")).toHaveValue(U2.id);
    expect(screen.getByLabelText("Union Notes")).toHaveValue(
      "Updated prior union notes",
    );
    expect(screen.getByLabelText("Notes")).toHaveValue(
      "Unsaved draft notes for Senthil",
    );
  });

  it("supports Set as Anchor / Clear Anchor in both Personal Mode and Demo Mode while keeping mutations disabled in Demo Mode", () => {
    const onSetAnchorPerson = vi.fn();
    const { rerender } = render(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
          anchorPersonId: null,
          onSetAnchorPerson,
        })}
      />,
    );

    const setAnchorBtn = screen.getByRole("button", { name: "Set as Anchor" });
    expect(setAnchorBtn).toBeEnabled();
    fireEvent.click(setAnchorBtn);
    expect(onSetAnchorPerson).toHaveBeenCalledWith(P1.id);

    rerender(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
          anchorPersonId: P1.id,
          onSetAnchorPerson,
        })}
      />,
    );

    const clearAnchorBtn = screen.getByRole("button", { name: "Clear Anchor" });
    expect(clearAnchorBtn).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(clearAnchorBtn);
    expect(onSetAnchorPerson).toHaveBeenCalledWith(null);

    rerender(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
          anchorPersonId: null,
          isDemoMode: true,
          onSetAnchorPerson,
        })}
      />,
    );

    const demoSetAnchorBtn = screen.getByRole("button", {
      name: "Set as Anchor",
    });
    expect(demoSetAnchorBtn).toBeEnabled();
    expect(demoSetAnchorBtn).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(demoSetAnchorBtn);
    expect(onSetAnchorPerson).toHaveBeenLastCalledWith(P1.id);

    rerender(
      <InspectorPanel
        {...makeProps({
          selectedPersonId: P1.id,
          anchorPersonId: P1.id,
          isDemoMode: true,
          onSetAnchorPerson,
        })}
      />,
    );

    const demoClearAnchorBtn = screen.getByRole("button", {
      name: "Clear Anchor",
    });
    expect(demoClearAnchorBtn).toBeEnabled();
    expect(demoClearAnchorBtn).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.queryByText(/Anchor Kinship is disabled in Demo Mode/i),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Merge Duplicate" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete Person" })).toBeDisabled();
  });

  it("removes child row, warns before pruning empty solo union, and renders Hide Inspector button (#58, #64)", async () => {
    const onCollapse = vi.fn();
    const onUpdateUnion = vi.fn().mockResolvedValue(undefined);
    const soloUnion: Union = {
      id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
      partnerIds: [P1.id],
      childIds: [C1.id],
      birthOrderKnown: false,
      unionType: "unknown",
      unionStatus: "unknown",
      startDate: null,
      endDate: null,
      notes: null,
    };
    const soloGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [P1, C1],
      unions: [soloUnion],
    };

    render(
      <InspectorPanel
        {...makeProps({
          graph: soloGraph,
          selectedUnionId: soloUnion.id,
          onCollapse,
          onUpdateUnion,
        })}
      />,
    );

    const collapseBtn = screen.getByTestId("inspector-collapse-btn");
    expect(collapseBtn).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(collapseBtn);
    expect(onCollapse).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Remove S. Anbu" }));
    expect(
      screen.getByText(
        "Saving with 0 children will automatically remove this single-parent union.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save Union" }));
    await waitFor(() => {
      expect(onUpdateUnion).toHaveBeenCalledWith(
        soloUnion.id,
        expect.objectContaining({ childIds: [] }),
      );
    });
  });

  it("supports Link Existing Child for parentless, 2-parent move, and solo-union move with inline confirmation (#58)", async () => {
    const onUpdateUnion = vi.fn().mockResolvedValue(undefined);
    const orphan: Person = {
      id: "77777777-7777-4777-8777-777777777777",
      displayName: "Orphan Kid",
      aliases: ["Kanna"],
      isPlaceholder: false,
      gender: "male",
      birthDate: { year: 2005, month: null, day: null, circa: false, dateNote: null },
      deathDate: null,
      isLiving: true,
      nativePlace: "Trichy",
      notes: null,
    };
    const soloParent: Person = {
      id: "88888888-8888-4888-8888-888888888888",
      displayName: "Solo Mother",
      aliases: [],
      isPlaceholder: false,
      gender: "female",
      birthDate: null,
      deathDate: null,
      isLiving: true,
      nativePlace: null,
      notes: null,
    };
    const soloKid: Person = {
      id: "99999999-9999-4999-8999-999999999999",
      displayName: "Solo Kid",
      aliases: [],
      isPlaceholder: false,
      gender: "female",
      birthDate: null,
      deathDate: null,
      isLiving: true,
      nativePlace: null,
      notes: null,
    };
    const targetUnion: Union = {
      id: "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
      partnerIds: [P1.id, P2.id],
      childIds: [],
      birthOrderKnown: false,
      unionType: "marriage",
      unionStatus: "active",
      startDate: null,
      endDate: null,
      notes: null,
    };
    const soloUnion: Union = {
      id: "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee",
      partnerIds: [soloParent.id],
      childIds: [soloKid.id],
      birthOrderKnown: false,
      unionType: "unknown",
      unionStatus: "unknown",
      startDate: null,
      endDate: null,
      notes: null,
    };
    const linkGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [P1, P2, C1, orphan, soloParent, soloKid],
      unions: [targetUnion, soloUnion, { ...U1, id: "ffffffff-ffff-4fff-8fff-ffffffffffff", partnerIds: [soloParent.id, orphan.id], childIds: [C1.id] }],
    };

    const { rerender } = render(
      <InspectorPanel
        {...makeProps({
          graph: linkGraph,
          selectedUnionId: targetUnion.id,
          onUpdateUnion,
        })}
      />,
    );

    const candidateList = screen.getByRole("list", {
      name: "Existing child candidates",
    });
    // Partners excluded
    expect(within(candidateList).queryByText("R. Senthil")).not.toBeInTheDocument();
    expect(within(candidateList).queryByText("S. Kavitha")).not.toBeInTheDocument();

    // 1. Parentless candidate -> Link Child immediately without moveExistingChildren
    fireEvent.change(
      screen.getByLabelText("Search existing child to link"),
      { target: { value: "Kanna" } },
    );
    fireEvent.click(within(candidateList).getByRole("button", { name: /Orphan Kid/i }));
    fireEvent.click(screen.getByRole("button", { name: "Link Child" }));
    await waitFor(() => {
      expect(onUpdateUnion).toHaveBeenCalledWith(targetUnion.id, {
        childIds: [orphan.id],
      });
    });

    // 2. Solo-union sole child -> warns about solo union removal & sends moveExistingChildren: true
    fireEvent.change(
      screen.getByLabelText("Search existing child to link"),
      { target: { value: "Solo Kid" } },
    );
    const soloOption = within(candidateList).getByRole("button", {
      name: /Solo Kid/i,
    });
    expect(soloOption).toHaveTextContent("Solo parent: Solo Mother");
    fireEvent.click(soloOption);

    const confirmRegion = screen.getByRole("region", {
      name: "Move child confirmation",
    });
    expect(confirmRegion).toHaveTextContent(
      "Solo Kid is currently a child of Solo Mother. Moving them here will detach them from that union and remove that solo union because it has no other children.",
    );

    // Cancel clears confirmation
    fireEvent.click(within(confirmRegion).getByRole("button", { name: "Cancel" }));
    expect(
      screen.queryByRole("region", { name: "Move child confirmation" }),
    ).not.toBeInTheDocument();

    // Select again and confirm Move Child Here
    fireEvent.click(soloOption);
    fireEvent.click(screen.getByRole("button", { name: "Move Child Here" }));
    await waitFor(() => {
      expect(onUpdateUnion).toHaveBeenLastCalledWith(targetUnion.id, {
        childIds: [soloKid.id],
        moveExistingChildren: true,
      });
    });

    // 3. Hidden in Demo Mode
    rerender(
      <InspectorPanel
        {...makeProps({
          graph: linkGraph,
          selectedUnionId: targetUnion.id,
          isDemoMode: true,
          onUpdateUnion,
        })}
      />,
    );
    expect(
      screen.queryByLabelText("Search existing child to link"),
    ).not.toBeInTheDocument();
  });
});
