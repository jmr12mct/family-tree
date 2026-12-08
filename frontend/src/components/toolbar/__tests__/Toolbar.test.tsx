import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { WarningItem } from "../../../api/client";
import { TopBar, WarningsBar } from "../index";

describe("TopBar", () => {
  it("renders search slot and enforces disabled states on Undo and mutating actions", () => {
    const onUndo = vi.fn().mockResolvedValue(undefined);
    const onAddPerson = vi.fn();
    const onExportJson = vi.fn().mockResolvedValue(undefined);
    const onOpenImport = vi.fn();
    const onToggleDemoMode = vi.fn();

    const { rerender } = render(
      <TopBar
        isDemoMode={false}
        canUndo={false}
        isMutating={false}
        personCount={4}
        warningCount={1}
        searchSlot={<input aria-label="Search family" />}
        onUndo={onUndo}
        onAddPerson={onAddPerson}
        onExportJson={onExportJson}
        onOpenImport={onOpenImport}
        onToggleDemoMode={onToggleDemoMode}
      />,
    );

    expect(screen.getByLabelText("Search family")).toBeInTheDocument();
    expect(screen.getByText(/4 people/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "+ Add Person" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Demo Mode" })).toBeEnabled();

    rerender(
      <TopBar
        isDemoMode={false}
        canUndo={true}
        isMutating={false}
        personCount={4}
        warningCount={1}
        onUndo={onUndo}
        onAddPerson={onAddPerson}
        onExportJson={onExportJson}
        onOpenImport={onOpenImport}
        onToggleDemoMode={onToggleDemoMode}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(onUndo).toHaveBeenCalledTimes(1);

    rerender(
      <TopBar
        isDemoMode={true}
        canUndo={true}
        isMutating={false}
        personCount={4}
        warningCount={0}
        onUndo={onUndo}
        onAddPerson={onAddPerson}
        onExportJson={onExportJson}
        onOpenImport={onOpenImport}
        onToggleDemoMode={onToggleDemoMode}
      />,
    );

    expect(screen.getByRole("button", { name: "Undo" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "+ Add Person" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Export JSON" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Import JSON" })).toBeDisabled();
    const exitBtn = screen.getByRole("button", { name: "Exit Demo" });
    expect(exitBtn).toBeEnabled();
    fireEvent.click(exitBtn);
    expect(onToggleDemoMode).toHaveBeenCalledTimes(1);
  });
});

describe("WarningsBar", () => {
  it("renders plain-English labels for all 5 warning codes, collapses, and focuses entities", () => {
    const onFocusEntity = vi.fn();
    const warnings: WarningItem[] = [
      {
        code: "WARN_BIRTH_ORDER_DATE_CONFLICT",
        message: "Child dates conflict with listed order.",
        entityIds: ["u1"],
      },
      {
        code: "WARN_PARALLEL_COUSIN_UNION",
        message: "Partners appear to be parallel cousins.",
        entityIds: ["u2"],
      },
      {
        code: "WARN_AUNT_NEPHEW_UNION",
        message: "Union pairs an aunt with her nephew.",
        entityIds: ["u3"],
      },
      {
        code: "WARN_UNION_PRUNED",
        message: "Automatically pruned 1 empty union.",
        entityIds: ["u4"],
      },
      {
        code: "WARN_MERGE_FIELD_CONFLICT",
        message: "Kept target nativePlace on merge.",
        entityIds: ["p1"],
      },
    ];

    render(<WarningsBar warnings={warnings} onFocusEntity={onFocusEntity} />);

    expect(screen.getByText("Birth order conflict")).toBeInTheDocument();
    expect(screen.getByText("Parallel-cousin check")).toBeInTheDocument();
    expect(screen.getByText("Aunt-nephew check")).toBeInTheDocument();
    expect(screen.getByText("Empty union pruned")).toBeInTheDocument();
    expect(screen.getByText("Merge field kept from target")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Partners appear to be parallel cousins."));
    expect(onFocusEntity).toHaveBeenCalledWith("u2");

    fireEvent.click(screen.getByRole("button", { name: /Hide Warnings/i }));
    expect(
      screen.queryByText("Partners appear to be parallel cousins."),
    ).not.toBeInTheDocument();
  });
});
