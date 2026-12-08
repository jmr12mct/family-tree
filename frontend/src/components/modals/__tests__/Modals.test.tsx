import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { FamilyGraph, Person, Union } from "../../../api/client";
import {
  BackupModals,
  DeleteImpactModal,
  MergeDuplicateModal,
  type DeleteTarget,
} from "../index";

const SOURCE_PERSON: Person = {
  id: "11111111-1111-4111-8111-111111111111",
  displayName: "R. Senthil",
  aliases: ["Kutty"],
  isPlaceholder: false,
  gender: "male",
  birthDate: null,
  deathDate: { year: 2018, month: null, day: null, circa: false, dateNote: null },
  isLiving: false,
  nativePlace: "Marudham",
  notes: null,
};

const PARTNER_PERSON: Person = {
  id: "22222222-2222-4222-8222-222222222222",
  displayName: "S. Kavitha",
  aliases: [],
  isPlaceholder: false,
  gender: "female",
  birthDate: null,
  deathDate: null,
  isLiving: true,
  nativePlace: "Mullaiyur",
  notes: null,
};

const LIVING_TARGET: Person = {
  id: "33333333-3333-4333-8333-333333333333",
  displayName: "Senthil R.",
  aliases: [],
  isPlaceholder: false,
  gender: "male",
  birthDate: null,
  deathDate: null,
  isLiving: true,
  nativePlace: "Kurinji Nagar",
  notes: null,
};

const UNION_1: Union = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  partnerIds: [SOURCE_PERSON.id, PARTNER_PERSON.id],
  childIds: [],
  birthOrderKnown: false,
  unionType: "marriage",
  unionStatus: "active",
  startDate: null,
  endDate: null,
  notes: null,
};

const GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [SOURCE_PERSON, PARTNER_PERSON, LIVING_TARGET],
  unions: [UNION_1],
};

describe("MergeDuplicateModal", () => {
  it("disables co-partners, detects isLiving+deathDate conflict, and omits untouched overrides", async () => {
    const onConfirmMerge = vi.fn().mockResolvedValue(undefined);
    render(
      <MergeDuplicateModal
        isOpen={true}
        sourcePerson={SOURCE_PERSON}
        graph={GRAPH}
        isSubmitting={false}
        errorMessage="Server conflict check"
        onClose={vi.fn()}
        onConfirmMerge={onConfirmMerge}
      />,
    );

    expect(screen.getByText("Co-partner")).toBeInTheDocument();
    const partnerRadio = screen.getByRole("radio", { name: /S\. Kavitha/i });
    expect(partnerRadio).toBeDisabled();

    const targetRadio = screen.getByRole("radio", { name: /Senthil R\./i });
    fireEvent.click(targetRadio);

    // Living target + deceased source with deathDate triggers conflict guard
    expect(
      screen.getByText(/merged profile would be marked Living while also having a death date/i),
    ).toBeInTheDocument();
    const confirmBtn = screen.getByRole("button", { name: "Confirm Merge" });
    expect(confirmBtn).toBeDisabled();

    // Resolve via Set Deceased button
    fireEvent.click(screen.getByRole("button", { name: "Set Deceased" }));
    expect(confirmBtn).toBeEnabled();

    // Override nativePlace to Source
    fireEvent.change(screen.getByLabelText("Override Native Place"), {
      target: { value: "source" },
    });

    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(onConfirmMerge).toHaveBeenCalledTimes(1);
    });

    const req = onConfirmMerge.mock.calls[0][0];
    expect(req).toEqual({
      sourceId: SOURCE_PERSON.id,
      targetId: LIVING_TARGET.id,
      fieldOverrides: {
        isLiving: false,
        nativePlace: "Marudham",
      },
    });
    expect("displayName" in req.fieldOverrides).toBe(false);
    expect("gender" in req.fieldOverrides).toBe(false);
    // Error stays visible because parent controls modal closing
    expect(screen.getByText("Server conflict check")).toBeInTheDocument();
  });

  it("allows clearing target notes via source override when source notes is null", async () => {
    const onConfirmMerge = vi.fn().mockResolvedValue(undefined);
    const targetWithNotes: Person = {
      ...LIVING_TARGET,
      isLiving: false,
      notes: "Target existing notes",
    };
    render(
      <MergeDuplicateModal
        isOpen={true}
        sourcePerson={SOURCE_PERSON}
        graph={{
          schemaVersion: 1,
          people: [SOURCE_PERSON, targetWithNotes],
          unions: [],
        }}
        isSubmitting={false}
        errorMessage={null}
        onClose={vi.fn()}
        onConfirmMerge={onConfirmMerge}
      />,
    );

    fireEvent.click(screen.getByRole("radio", { name: /Senthil R\./i }));
    fireEvent.change(screen.getByLabelText("Override Notes"), {
      target: { value: "source" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Merge" }));

    await waitFor(() => {
      expect(onConfirmMerge).toHaveBeenCalledTimes(1);
    });
    expect(onConfirmMerge.mock.calls[0][0]).toEqual({
      sourceId: SOURCE_PERSON.id,
      targetId: targetWithNotes.id,
      fieldOverrides: { notes: null },
    });
  });
});

describe("DeleteImpactModal", () => {
  it("shows live counts and disables confirm during loading/error/deleting", async () => {
    const onConfirmDelete = vi.fn().mockResolvedValue(undefined);
    const loadingTarget: DeleteTarget = {
      kind: "person",
      person: SOURCE_PERSON,
      impact: null,
      loading: true,
      error: null,
    };

    const { rerender } = render(
      <DeleteImpactModal
        target={loadingTarget}
        isDeleting={false}
        onCancel={vi.fn()}
        onConfirmDelete={onConfirmDelete}
      />,
    );

    expect(
      screen.getByRole("button", { name: "Confirm Delete Person" }),
    ).toBeDisabled();

    rerender(
      <DeleteImpactModal
        target={{
          kind: "person",
          person: SOURCE_PERSON,
          impact: null,
          loading: false,
          error: "Could not load impact",
        }}
        isDeleting={false}
        onCancel={vi.fn()}
        onConfirmDelete={onConfirmDelete}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Confirm Delete Person" }),
    ).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Could not load impact");

    rerender(
      <DeleteImpactModal
        target={{
          kind: "person",
          person: SOURCE_PERSON,
          impact: {
            personId: SOURCE_PERSON.id,
            partnerUnionCount: 2,
            childUnionCount: 1,
            wouldPruneUnionIds: [UNION_1.id],
          },
          loading: false,
          error: null,
        }}
        isDeleting={false}
        onCancel={vi.fn()}
        onConfirmDelete={onConfirmDelete}
      />,
    );

    expect(screen.getByText(/Partner unions affected:/i)).toHaveTextContent("2");
    expect(screen.getByText(/Empty unions automatically pruned:/i)).toHaveTextContent(
      "1",
    );

    const confirmBtn = screen.getByRole("button", { name: "Confirm Delete Person" });
    expect(confirmBtn).toBeEnabled();
    fireEvent.click(confirmBtn);
    await waitFor(() => {
      expect(onConfirmDelete).toHaveBeenCalledTimes(1);
    });
  });
});

describe("BackupModals", () => {
  it("rejects non-object JSON and oversize files, handles malformed schemaVersion/arrays safely, and confirms import", async () => {
    const onConfirmImport = vi.fn().mockResolvedValue(undefined);
    render(
      <BackupModals
        isImportOpen={true}
        isImporting={false}
        importError={null}
        onCloseImport={vi.fn()}
        onConfirmImport={onConfirmImport}
      />,
    );

    const fileInput = screen.getByLabelText("Backup JSON File");

    // 1. Oversize (> 10 MiB)
    const bigFile = new File(["{}"], "big.json", { type: "application/json" });
    Object.defineProperty(bigFile, "size", { value: 10 * 1024 * 1024 + 1 });
    fireEvent.change(fileInput, { target: { files: [bigFile] } });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/10 MiB/i);
    });

    // 2. Array JSON root rejected client-side
    const arrayFile = new File(["[1, 2, 3]"], "array.json", {
      type: "application/json",
    });
    fireEvent.change(fileInput, { target: { files: [arrayFile] } });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/must be an object/i);
    });

    // 3. Malformed graph object with schemaVersion: 99 and non-array people does not throw TypeError
    const malformedPayload = { schemaVersion: 99, people: "bad", unions: null };
    const malformedFile = new File(
      [JSON.stringify(malformedPayload)],
      "v99.json",
      { type: "application/json" },
    );
    fireEvent.change(fileInput, { target: { files: [malformedFile] } });

    await waitFor(() => {
      expect(screen.getByText("v99.json")).toBeInTheDocument();
    });
    expect(screen.getByText(/Schema Version:/i)).toHaveTextContent("99");
    expect(screen.getByText(/People:/i)).toHaveTextContent("?");
    expect(screen.getByText(/Unions:/i)).toHaveTextContent("?");

    fireEvent.click(
      screen.getByRole("button", { name: "Replace entire Personal Tree" }),
    );
    await waitFor(() => {
      expect(onConfirmImport).toHaveBeenCalledWith(malformedPayload);
    });
  });

  it("renders backend importError and importErrorDetails inline without closing", () => {
    render(
      <BackupModals
        isImportOpen={true}
        isImporting={false}
        importError="Unsupported schemaVersion; expected 1."
        importErrorDetails={[
          { loc: ["schemaVersion"], msg: "Unsupported schemaVersion; expected 1." },
        ]}
        onCloseImport={vi.fn()}
        onConfirmImport={vi.fn().mockResolvedValue(undefined)}
      />,
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(
      screen.getByText("schemaVersion: Unsupported schemaVersion; expected 1."),
    ).toBeInTheDocument();
  });

  it("rejects string JSON root client-side and allows exact 10 MiB boundary", async () => {
    const onConfirmImport = vi.fn().mockResolvedValue(undefined);
    render(
      <BackupModals
        isImportOpen={true}
        isImporting={false}
        importError={null}
        onCloseImport={vi.fn()}
        onConfirmImport={onConfirmImport}
      />,
    );

    const fileInput = screen.getByLabelText("Backup JSON File");
    const stringFile = new File(['"hello"'], "str.json", {
      type: "application/json",
    });
    fireEvent.change(fileInput, { target: { files: [stringFile] } });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/must be an object/i);
    });

    const exact10MiBFile = new File(
      [JSON.stringify({ schemaVersion: 2, people: [], unions: [] })],
      "exact-10mib.json",
      { type: "application/json" },
    );
    Object.defineProperty(exact10MiBFile, "size", { value: 10 * 1024 * 1024 });
    fireEvent.change(fileInput, { target: { files: [exact10MiBFile] } });
    await waitFor(() => {
      expect(screen.getByText("exact-10mib.json")).toBeInTheDocument();
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
