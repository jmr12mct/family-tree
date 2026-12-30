import { fireEvent, render, screen, within } from "@testing-library/react";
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

  it("renders language pack toggle, Relationship Finder, and Anchor pill in both Personal Mode and Demo Mode while keeping AI Note Import disabled in Demo Mode", () => {
    const onChangeLanguagePack = vi.fn();
    const onOpenRelationshipFinder = vi.fn();
    const onOpenNoteImport = vi.fn();
    const onClearAnchor = vi.fn();
    const noopAsync = vi.fn().mockResolvedValue(undefined);
    const noop = vi.fn();

    const { rerender } = render(
      <TopBar
        isDemoMode={false}
        canUndo={false}
        isMutating={false}
        personCount={1}
        warningCount={0}
        languagePack="en-generic"
        anchorPersonName="K. Murugan"
        onChangeLanguagePack={onChangeLanguagePack}
        onOpenRelationshipFinder={onOpenRelationshipFinder}
        onOpenNoteImport={onOpenNoteImport}
        onClearAnchor={onClearAnchor}
        onUndo={noopAsync}
        onAddPerson={noop}
        onExportJson={noopAsync}
        onOpenImport={noop}
        onToggleDemoMode={noop}
      />,
    );

    const toggleGroup = screen.getByRole("group", {
      name: "Kinship language pack",
    });
    const enBtn = within(toggleGroup).getByRole("button", { name: "English" });
    const taBtn = within(toggleGroup).getByRole("button", {
      name: "தமிழ் (ta-IN)",
    });
    expect(enBtn).toHaveAttribute("aria-pressed", "true");
    expect(taBtn).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(taBtn);
    expect(onChangeLanguagePack).toHaveBeenCalledWith("ta-IN");

    expect(
      screen.getByRole("button", { name: "Relationship Finder" }),
    ).toBeDisabled();

    expect(screen.getByText("Anchor: K. Murugan")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear Anchor" }));
    expect(onClearAnchor).toHaveBeenCalledTimes(1);

    const noteImportBtn = screen.getByRole("button", {
      name: "Import from Notes (AI)",
    });
    expect(noteImportBtn).toBeEnabled();
    fireEvent.click(noteImportBtn);
    expect(onOpenNoteImport).toHaveBeenCalledTimes(1);

    // >= 2 people enables Relationship Finder
    rerender(
      <TopBar
        isDemoMode={false}
        canUndo={false}
        isMutating={false}
        personCount={3}
        warningCount={0}
        languagePack="ta-IN"
        anchorPersonName="K. Murugan"
        onChangeLanguagePack={onChangeLanguagePack}
        onOpenRelationshipFinder={onOpenRelationshipFinder}
        onClearAnchor={onClearAnchor}
        onUndo={noopAsync}
        onAddPerson={noop}
        onExportJson={noopAsync}
        onOpenImport={noop}
        onToggleDemoMode={noop}
      />,
    );

    const finderBtn = screen.getByRole("button", {
      name: "Relationship Finder",
    });
    expect(finderBtn).toBeEnabled();
    fireEvent.click(finderBtn);
    expect(onOpenRelationshipFinder).toHaveBeenCalledTimes(1);

    // Demo Mode keeps language toggle, Relationship Finder, and Anchor pill enabled while disabling AI Note Import
    rerender(
      <TopBar
        isDemoMode={true}
        canUndo={false}
        isMutating={false}
        personCount={3}
        warningCount={0}
        languagePack="ta-IN"
        anchorPersonName="K. Murugan"
        onChangeLanguagePack={onChangeLanguagePack}
        onOpenRelationshipFinder={onOpenRelationshipFinder}
        onClearAnchor={onClearAnchor}
        onUndo={noopAsync}
        onAddPerson={noop}
        onExportJson={noopAsync}
        onOpenImport={noop}
        onToggleDemoMode={noop}
      />,
    );

    const demoEnBtn = within(
      screen.getByRole("group", { name: "Kinship language pack" }),
    ).getByRole("button", { name: "English" });
    const demoTaBtn = within(
      screen.getByRole("group", { name: "Kinship language pack" }),
    ).getByRole("button", { name: "தமிழ் (ta-IN)" });
    expect(demoEnBtn).toBeEnabled();
    expect(demoTaBtn).toBeEnabled();
    fireEvent.click(demoEnBtn);
    expect(onChangeLanguagePack).toHaveBeenCalledWith("en-generic");

    const demoFinderBtn = screen.getByRole("button", {
      name: "Relationship Finder",
    });
    expect(demoFinderBtn).toBeEnabled();
    fireEvent.click(demoFinderBtn);
    expect(onOpenRelationshipFinder).toHaveBeenCalledTimes(2);

    const demoNoteImportBtn = screen.getByRole("button", {
      name: "Import from Notes (AI)",
    });
    expect(demoNoteImportBtn).toBeDisabled();
    expect(demoNoteImportBtn).toHaveAttribute(
      "title",
      "AI Note Import is disabled in Demo Mode (read-only offline mode)",
    );

    const anchorPill = screen.getByTestId("topbar-anchor-pill");
    expect(anchorPill).toHaveTextContent("Anchor: K. Murugan");
    fireEvent.click(within(anchorPill).getByRole("button", { name: "Clear Anchor" }));
    expect(onClearAnchor).toHaveBeenCalledTimes(2);
  });

  it("shows Warming up... badge while keeping Import from Notes (AI) enabled in Personal Mode, and hides badge in Demo Mode", () => {
    const noopAsync = vi.fn().mockResolvedValue(undefined);
    const noop = vi.fn();

    const { rerender } = render(
      <TopBar
        isDemoMode={false}
        canUndo={false}
        isMutating={false}
        isAiWarmingUp={true}
        personCount={2}
        warningCount={0}
        onOpenNoteImport={noop}
        onUndo={noopAsync}
        onAddPerson={noop}
        onExportJson={noopAsync}
        onOpenImport={noop}
        onToggleDemoMode={noop}
      />,
    );

    const noteImportBtn = screen.getByRole("button", {
      name: /Import from Notes \(AI\)/i,
    });
    expect(noteImportBtn).toBeEnabled();
    expect(within(noteImportBtn).getByText("Warming up...")).toHaveClass(
      "ft-btn-badge",
      "is-warming",
    );
    fireEvent.click(noteImportBtn);
    expect(noop).toHaveBeenCalledTimes(1);

    rerender(
      <TopBar
        isDemoMode={true}
        canUndo={false}
        isMutating={false}
        isAiWarmingUp={true}
        personCount={2}
        warningCount={0}
        onOpenNoteImport={noop}
        onUndo={noopAsync}
        onAddPerson={noop}
        onExportJson={noopAsync}
        onOpenImport={noop}
        onToggleDemoMode={noop}
      />,
    );

    const demoNoteImportBtn = screen.getByRole("button", {
      name: /Import from Notes \(AI\)/i,
    });
    expect(demoNoteImportBtn).toBeDisabled();
    expect(screen.queryByText("Warming up...")).not.toBeInTheDocument();
  });
});

describe("WarningsBar", () => {
  it("renders plain-English labels for all 11 warning codes, collapses, and focuses entities", () => {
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
      {
        code: "WARN_VRAM_OFFLOAD",
        message: "Model partially offloaded to RAM.",
      },
      {
        code: "WARN_UNMAPPED_KINSHIP_TERM",
        message: "Unrecognized kinship term skipped.",
      },
      {
        code: "WARN_INITIAL_CONFLICT",
        message: "Patronymic initials differ.",
      },
      {
        code: "WARN_FUZZY_MATCH_CANDIDATE",
        message: "Possible match found in tree.",
      },
      {
        code: "WARN_FIELD_OVERWRITE",
        message: "Existing field differs from note.",
      },
      {
        code: "WARN_CLAIM_QUARANTINED",
        message: "Claim violated date rule and was skipped.",
      },
    ];

    render(<WarningsBar warnings={warnings} onFocusEntity={onFocusEntity} />);

    expect(screen.getByText("Birth order conflict")).toBeInTheDocument();
    expect(screen.getByText("Parallel-cousin check")).toBeInTheDocument();
    expect(screen.getByText("Aunt-nephew check")).toBeInTheDocument();
    expect(screen.getByText("Empty union pruned")).toBeInTheDocument();
    expect(screen.getByText("Merge field kept from target")).toBeInTheDocument();
    expect(screen.getByText("Partial RAM offload")).toBeInTheDocument();
    expect(screen.getByText("Unmapped kinship term")).toBeInTheDocument();
    expect(screen.getByText("Initial conflict")).toBeInTheDocument();
    expect(screen.getByText("Possible existing match")).toBeInTheDocument();
    expect(screen.getByText("Field overwrite")).toBeInTheDocument();
    expect(screen.getByText("Claim quarantined")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Partners appear to be parallel cousins."));
    expect(onFocusEntity).toHaveBeenCalledWith("u2");

    fireEvent.click(screen.getByRole("button", { name: /Hide Warnings/i }));
    expect(
      screen.queryByText("Partners appear to be parallel cousins."),
    ).not.toBeInTheDocument();
  });
});
