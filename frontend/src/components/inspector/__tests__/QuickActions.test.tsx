import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { FamilyGraph, Person, Union } from "../../../api/client";
import { QuickActions, type QuickActionsProps } from "../index";

const PARENT_A: Person = {
  id: "11111111-1111-4111-8111-111111111111",
  displayName: "Alice",
  aliases: [],
  isPlaceholder: false,
  gender: "female",
  birthDate: null,
  deathDate: null,
  isLiving: true,
  nativePlace: null,
  notes: null,
};

const CHILD_B: Person = {
  id: "22222222-2222-4222-8222-222222222222",
  displayName: "Bob",
  aliases: [],
  isPlaceholder: false,
  gender: "male",
  birthDate: null,
  deathDate: null,
  isLiving: true,
  nativePlace: null,
  notes: null,
};

const SIBLING_C: Person = {
  id: "33333333-3333-4333-8333-333333333333",
  displayName: "Carol",
  aliases: [],
  isPlaceholder: false,
  gender: "female",
  birthDate: null,
  deathDate: null,
  isLiving: true,
  nativePlace: null,
  notes: null,
};

const UNION_1: Union = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  partnerIds: [PARENT_A.id],
  childIds: [CHILD_B.id],
  birthOrderKnown: false,
  unionType: "unknown",
  unionStatus: "unknown",
  startDate: null,
  endDate: null,
  notes: null,
};

const GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [PARENT_A, CHILD_B, SIBLING_C],
  unions: [UNION_1],
};

function makeProps(overrides: Partial<QuickActionsProps> = {}): QuickActionsProps {
  return {
    anchorPersonId: PARENT_A.id,
    graph: GRAPH,
    isDemoMode: false,
    isMutating: false,
    onAddSpouse: vi.fn().mockResolvedValue(undefined),
    onAddChild: vi.fn().mockResolvedValue(undefined),
    onAddParents: vi.fn().mockResolvedValue(undefined),
    onAddSibling: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
}

describe("QuickActions", () => {
  it("excludes only anchorPersonId in existing-partner picker and submits Add Spouse", async () => {
    const onAddSpouse = vi.fn().mockResolvedValue(undefined);
    render(<QuickActions {...makeProps({ anchorPersonId: CHILD_B.id, onAddSpouse })} />);

    fireEvent.click(screen.getByRole("button", { name: "Add Spouse/Partner" }));
    fireEvent.click(screen.getByRole("button", { name: "Existing Person" }));

    const select = screen.getByLabelText("Select existing person");
    const optionTexts = Array.from(select.querySelectorAll("option")).map(
      (opt) => opt.textContent,
    );
    expect(optionTexts).toEqual(["Alice", "Carol"]);

    fireEvent.change(select, { target: { value: SIBLING_C.id } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Spouse/Partner" }));

    await waitFor(() => {
      expect(onAddSpouse).toHaveBeenCalledWith(
        expect.objectContaining({
          anchorPersonId: CHILD_B.id,
          existingPartnerId: SIBLING_C.id,
        }),
      );
    });
  });

  it("disables Add Parents when a parent union already exists and keeps Add Sibling enabled", async () => {
    const onAddSibling = vi.fn().mockResolvedValue(undefined);
    render(<QuickActions {...makeProps({ anchorPersonId: CHILD_B.id, onAddSibling })} />);

    expect(screen.getByRole("button", { name: "Add Parents" })).toBeDisabled();
    expect(screen.getByText("Parent union already exists")).toBeInTheDocument();

    const siblingBtn = screen.getByRole("button", { name: "Add Sibling" });
    expect(siblingBtn).toBeEnabled();
    fireEvent.click(siblingBtn);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Dan" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Sibling" }));

    await waitFor(() => {
      expect(onAddSibling).toHaveBeenCalledWith(
        expect.objectContaining({
          anchorPersonId: CHILD_B.id,
          sibling: expect.objectContaining({ displayName: "Dan" }),
        }),
      );
    });
  });

  it("enables Add Parents when no parent union exists and supports placeholder parents toggle", async () => {
    const onAddParents = vi.fn().mockResolvedValue(undefined);
    render(<QuickActions {...makeProps({ anchorPersonId: PARENT_A.id, onAddParents })} />);

    const addParentsBtn = screen.getByRole("button", { name: "Add Parents" });
    expect(addParentsBtn).toBeEnabled();
    fireEvent.click(addParentsBtn);

    fireEvent.click(screen.getByLabelText("Use placeholder parents"));
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Parents" }));

    await waitFor(() => {
      expect(onAddParents).toHaveBeenCalledWith(
        expect.objectContaining({
          childPersonId: PARENT_A.id,
          usePlaceholders: true,
          parentOne: expect.objectContaining({
            displayName: "Unknown Father",
            isPlaceholder: true,
            gender: "male",
          }),
          parentTwo: expect.objectContaining({
            displayName: "Unknown Mother",
            isPlaceholder: true,
            gender: "female",
          }),
        }),
      );
    });
  });

  it("allows Add Sibling even when anchor has no parent union", async () => {
    const onAddSibling = vi.fn().mockResolvedValue(undefined);
    render(<QuickActions {...makeProps({ anchorPersonId: SIBLING_C.id, onAddSibling })} />);

    fireEvent.click(screen.getByRole("button", { name: "Add Sibling" }));
    expect(
      screen.getByText(/an unknown parent placeholder will be created/i),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Eve" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Sibling" }));

    await waitFor(() => {
      expect(onAddSibling).toHaveBeenCalledTimes(1);
    });
  });

  it("syncs filtered existing partner selection when typing in Filter existing people", async () => {
    const onAddSpouse = vi.fn().mockResolvedValue(undefined);
    render(<QuickActions {...makeProps({ anchorPersonId: CHILD_B.id, onAddSpouse })} />);

    fireEvent.click(screen.getByRole("button", { name: "Add Spouse/Partner" }));
    fireEvent.click(screen.getByRole("button", { name: "Existing Person" }));

    const filterInput = screen.getByLabelText("Filter existing people");
    const select = screen.getByLabelText("Select existing person") as HTMLSelectElement;
    expect(select.value).toBe(PARENT_A.id);

    fireEvent.change(filterInput, { target: { value: "Carol" } });
    expect(select.value).toBe(SIBLING_C.id);

    const submitBtn = screen.getByRole("button", { name: "Confirm Add Spouse/Partner" });
    expect(submitBtn).toBeEnabled();
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(onAddSpouse).toHaveBeenCalledTimes(1);
      expect(onAddSpouse).toHaveBeenCalledWith(
        expect.objectContaining({
          anchorPersonId: CHILD_B.id,
          existingPartnerId: SIBLING_C.id,
          partner: expect.objectContaining({ displayName: "Carol" }),
        }),
      );
    });
  });

  it("disables submit and blocks submission when filter matches no existing partners", () => {
    const onAddSpouse = vi.fn().mockResolvedValue(undefined);
    render(<QuickActions {...makeProps({ anchorPersonId: CHILD_B.id, onAddSpouse })} />);

    fireEvent.click(screen.getByRole("button", { name: "Add Spouse/Partner" }));
    fireEvent.click(screen.getByRole("button", { name: "Existing Person" }));

    const filterInput = screen.getByLabelText("Filter existing people");
    fireEvent.change(filterInput, { target: { value: "ZzzNoMatch" } });

    const submitBtn = screen.getByRole("button", { name: "Confirm Add Spouse/Partner" });
    expect(submitBtn).toBeDisabled();

    const form = submitBtn.closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form!);

    expect(onAddSpouse).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Please select an existing person.");
  });
});
