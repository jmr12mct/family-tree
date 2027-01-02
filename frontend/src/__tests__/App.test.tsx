import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import {
  ApiClientError,
  type ApiClient,
  type FamilyGraph,
  type GraphMutationResponse,
  type GraphStateResponse,
  type Person,
  type ProposalResponse,
  type Union,
} from "../api/client";
import { SIMPLE_DEMO_GRAPH } from "../demo";

const ALICE_ID = "11111111-1111-4111-8111-111111111111";
const BOB_ID = "22222222-2222-4222-8222-222222222222";
const CAROL_ID = "33333333-3333-4333-8333-333333333333";
const UNION_AB_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const PRUNED_UNION_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

function makePerson(id: string, displayName: string, extra: Partial<Person> = {}): Person {
  return {
    id,
    displayName,
    aliases: [],
    isPlaceholder: false,
    gender: "unknown",
    birthDate: null,
    deathDate: null,
    isLiving: true,
    nativePlace: null,
    notes: null,
    ...extra,
  };
}

function makeUnion(
  id: string,
  partnerIds: string[],
  childIds: string[] = [],
  extra: Partial<Union> = {},
): Union {
  return {
    id,
    partnerIds,
    childIds,
    birthOrderKnown: false,
    unionType: "marriage",
    unionStatus: "active",
    startDate: null,
    endDate: null,
    notes: null,
    ...extra,
  };
}

const ALICE = makePerson(ALICE_ID, "Alice", { gender: "female", nativePlace: "Marudham" });
const BOB = makePerson(BOB_ID, "Bob", { gender: "male", nativePlace: "Mullaiyur" });
const CAROL = makePerson(CAROL_ID, "Carol", { gender: "female" });

const BASE_GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [ALICE, BOB],
  unions: [makeUnion(UNION_AB_ID, [ALICE_ID, BOB_ID], [])],
};

function makeStateResponse(
  graph: FamilyGraph,
  snapshotId = 1,
  canUndo = false,
  warnings: GraphStateResponse["warnings"] = [],
): GraphStateResponse {
  return {
    snapshotId,
    canUndo,
    graph,
    warnings,
  };
}

function makeMutationResponse(
  graph: FamilyGraph,
  affected: GraphMutationResponse["affected"] = {},
  snapshotId = 2,
  canUndo = true,
  warnings: GraphMutationResponse["warnings"] = [],
): GraphMutationResponse {
  return {
    snapshotId,
    canUndo,
    graph,
    warnings,
    affected,
  };
}

function createMockApiClient(
  initialGraph: FamilyGraph = BASE_GRAPH,
  warnings: GraphStateResponse["warnings"] = [],
): ApiClient {
  return {
    baseUrl: "http://127.0.0.1:8000",
    getHealth: vi.fn().mockResolvedValue({
      status: "ok",
      dbReachable: true,
      schemaVersion: 1,
    }),
    getGraph: vi.fn().mockResolvedValue(makeStateResponse(initialGraph, 1, false, warnings)),
    exportGraph: vi.fn().mockResolvedValue(initialGraph),
    importGraph: vi.fn().mockResolvedValue(makeMutationResponse(initialGraph)),
    undoGraph: vi.fn().mockResolvedValue(makeMutationResponse(initialGraph, {}, 1, false)),
    createPerson: vi.fn(),
    updatePerson: vi.fn(),
    getPersonDeleteImpact: vi.fn(),
    deletePerson: vi.fn(),
    mergePeople: vi.fn(),
    createUnion: vi.fn(),
    updateUnion: vi.fn(),
    getUnionDeleteImpact: vi.fn(),
    deleteUnion: vi.fn(),
    getKinshipBetween: vi.fn(),
    getKinshipFrom: vi.fn().mockResolvedValue({
      egoId: ALICE_ID,
      pack: "en-generic",
      labels: {},
    }),
    getIngestionStatus: vi.fn().mockResolvedValue({
      ollamaReachable: true,
      modelConfigured: "gemma4:e4b",
      modelAvailable: true,
      modelLoaded: false,
      warmingUp: false,
      vramFullyResident: null,
      sizeBytes: null,
      sizeVramBytes: null,
      warnings: [],
      guidance: "Ready",
    }),
    extractFromNotes: vi.fn(),
    recompileIngestion: vi.fn(),
    applyIngestion: vi.fn(),
    rejectIngestion: vi.fn().mockResolvedValue({ recorded: true }),
  };
}

describe("App black-box integration", () => {
  let createObjectUrlSpy: ReturnType<typeof vi.fn>;
  let revokeObjectUrlSpy: ReturnType<typeof vi.fn>;
  let anchorClickSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    createObjectUrlSpy = vi.fn(() => "blob:mock-download");
    revokeObjectUrlSpy = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      writable: true,
      value: createObjectUrlSpy,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      writable: true,
      value: revokeObjectUrlSpy,
    });
    anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
  });

  afterEach(() => {
    cleanup();
    anchorClickSpy.mockRestore();
    vi.restoreAllMocks();
  });

  it("boots in Personal Mode and keeps Demo Mode (switch presets, alias search, read-only inspect, sample download, exit) 100% isolated from backend mutations", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const mockClient = createMockApiClient({ schemaVersion: 1, people: [], unions: [] });

    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId("tree-canvas-empty")).toBeInTheDocument();
    });
    expect(mockClient.getGraph).toHaveBeenCalledTimes(1);

    // Enter Demo Mode
    vi.mocked(mockClient.getIngestionStatus).mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Demo Mode" }));
    expect(screen.getByTestId("demo-banner")).toBeInTheDocument();
    expect(screen.getByText("DEMO MODE")).toBeInTheDocument();

    // Switch Simple <-> Tamil
    fireEvent.click(screen.getByRole("button", { name: "Simple Family" }));
    expect(screen.getByRole("button", { name: "Simple Family" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText("7 people")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Tamil Multi-Generation" }));
    expect(
      screen.getByRole("button", { name: "Tamil Multi-Generation" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("22 people")).toBeInTheDocument();

    // Search alias "Kutty" -> selects K. Murugan
    const searchInput = screen.getByRole("combobox", {
      name: /Search relatives by name or alias/i,
    });
    fireEvent.change(searchInput, { target: { value: "Kutty" } });
    const option = await screen.findByRole("option", { name: /K\. Murugan/i });
    expect(option).toHaveTextContent('aka "Kutty"');
    fireEvent.mouseDown(option);

    // Inspect read-only fields
    expect(
      screen.getByText("Demo Mode is read-only. Changes are disabled."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Display Name")).toHaveValue("K. Murugan");
    expect(screen.getByLabelText("Display Name")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Add Spouse/Partner" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Export JSON" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Import JSON" })).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Import from Notes (AI)" }),
    ).toBeDisabled();

    // Download sample JSON client-side
    fireEvent.click(screen.getByRole("button", { name: "Download Sample JSON" }));
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);

    // Exit Demo Mode back to Personal Mode (verify 0 ingestion calls during Demo Mode)
    expect(mockClient.getIngestionStatus).not.toHaveBeenCalled();
    fireEvent.click(within(screen.getByTestId("demo-banner")).getByRole("button", { name: "Exit Demo" }));
    expect(screen.queryByTestId("demo-banner")).not.toBeInTheDocument();
    expect(screen.getByTestId("tree-canvas-empty")).toBeInTheDocument();

    // Zero backend mutation/export/import/undo calls and zero fetch calls
    expect(mockClient.getGraph).toHaveBeenCalledTimes(1);
    expect(mockClient.createPerson).not.toHaveBeenCalled();
    expect(mockClient.updatePerson).not.toHaveBeenCalled();
    expect(mockClient.deletePerson).not.toHaveBeenCalled();
    expect(mockClient.mergePeople).not.toHaveBeenCalled();
    expect(mockClient.createUnion).not.toHaveBeenCalled();
    expect(mockClient.updateUnion).not.toHaveBeenCalled();
    expect(mockClient.deleteUnion).not.toHaveBeenCalled();
    expect(mockClient.exportGraph).not.toHaveBeenCalled();
    expect(mockClient.importGraph).not.toHaveBeenCalled();
    expect(mockClient.undoGraph).not.toHaveBeenCalled();
    expect(mockClient.getKinshipFrom).not.toHaveBeenCalled();
    expect(mockClient.getKinshipBetween).not.toHaveBeenCalled();
    expect(mockClient.extractFromNotes).not.toHaveBeenCalled();
    expect(mockClient.applyIngestion).not.toHaveBeenCalled();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("executes Quick Actions (addSpouse, addChild, addParents, addSibling) happy paths and exact undo rollbacks on ApiClientError", async () => {
    const soloAliceGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE],
      unions: [],
    };
    const mockClient = createMockApiClient(soloAliceGraph);
    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${ALICE_ID}`)).toBeInTheDocument();
    });

    // Select Alice
    fireEvent.click(screen.getByTestId(`person-card-${ALICE_ID}`));

    // 1. Add Spouse happy path (2 steps)
    const spouseId = "44444444-4444-4444-8444-444444444444";
    const unionId = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";
    const spousePerson = makePerson(spouseId, "Suresh");
    const graphWithSpouse: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, spousePerson],
      unions: [makeUnion(unionId, [ALICE_ID, spouseId])],
    };

    vi.mocked(mockClient.createPerson).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [ALICE, spousePerson], unions: [] }, { createdPersonId: spouseId }, 2, true),
    );
    vi.mocked(mockClient.createUnion).mockResolvedValueOnce(
      makeMutationResponse(graphWithSpouse, { createdUnionId: unionId }, 3, true),
    );

    fireEvent.click(screen.getByRole("button", { name: "Add Spouse/Partner" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Suresh" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Spouse/Partner" }));

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${spouseId}`)).toBeInTheDocument();
    });
    expect(mockClient.undoGraph).not.toHaveBeenCalled();

    // 2. Add Child happy path (2 steps: createPerson + updateUnion)
    const childId = "55555555-5555-4555-8555-555555555555";
    const childPerson = makePerson(childId, "Meera");
    const graphWithChild: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, spousePerson, childPerson],
      unions: [makeUnion(unionId, [ALICE_ID, spouseId], [childId])],
    };

    vi.mocked(mockClient.createPerson).mockResolvedValueOnce(
      makeMutationResponse(graphWithSpouse, { createdPersonId: childId }, 4, true),
    );
    vi.mocked(mockClient.updateUnion).mockResolvedValueOnce(
      makeMutationResponse(graphWithChild, { updatedUnionIds: [unionId] }, 5, true),
    );

    fireEvent.click(screen.getByRole("button", { name: "Add Child" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Meera" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Child" }));

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${childId}`)).toBeInTheDocument();
    });

    // 3. Add Parents rollback -> 2 undos when createUnion fails
    const p1Id = "66666666-6666-4666-8666-666666666666";
    const p2Id = "77777777-7777-4777-8777-777777777777";
    vi.mocked(mockClient.createPerson)
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, { createdPersonId: p1Id }, 6, true))
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, { createdPersonId: p2Id }, 7, true));
    vi.mocked(mockClient.createUnion).mockRejectedValueOnce(
      new ApiClientError("Parent date invalid.", { status: 422, code: "ERR_CHILD_NOT_YOUNGER_THAN_PARENT" }),
    );
    vi.mocked(mockClient.undoGraph)
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, {}, 6, true))
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, {}, 5, true));

    fireEvent.click(screen.getByRole("button", { name: "Add Parents" }));
    fireEvent.click(screen.getByLabelText("Use placeholder parents"));
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Parents" }));

    await waitFor(() => {
      expect(mockClient.undoGraph).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Parent date invalid.");

    // 4. Add Sibling without parent union: rollback (2 undos), then happy path ("Unknown Parent" + sibling + union)
    vi.mocked(mockClient.undoGraph).mockClear();
    const unkParentId = "88888888-8888-4888-8888-888888888888";
    const siblingId = "99999999-9999-4999-8999-999999999999";
    const parentUnionId = "dddddddd-dddd-4ddd-8ddd-dddddddddddd";

    vi.mocked(mockClient.createPerson)
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, { createdPersonId: unkParentId }, 6, true))
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, { createdPersonId: siblingId }, 7, true));
    vi.mocked(mockClient.createUnion).mockRejectedValueOnce(
      new ApiClientError("Sibling link failed.", { status: 422, code: "ERR_VALIDATION_FAILED" }),
    );
    vi.mocked(mockClient.undoGraph)
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, {}, 6, true))
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, {}, 5, true));

    fireEvent.click(screen.getByRole("button", { name: "Add Sibling" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Karthik" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Sibling" }));

    await waitFor(() => {
      expect(mockClient.undoGraph).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Sibling link failed.");

    // Happy path for Add Sibling without parent union
    const unkParent = makePerson(unkParentId, "Unknown Parent", {
      isPlaceholder: true,
      gender: "unknown",
      isLiving: null,
    });
    const siblingPerson = makePerson(siblingId, "Karthik", { gender: "male" });
    const graphWithSibling: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, spousePerson, childPerson, unkParent, siblingPerson],
      unions: [
        ...(graphWithChild.unions ?? []),
        makeUnion(parentUnionId, [unkParentId], [ALICE_ID, siblingId], {
          unionType: "unknown",
          unionStatus: "unknown",
        }),
      ],
    };

    vi.mocked(mockClient.createPerson)
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, { createdPersonId: unkParentId }, 6, true))
      .mockResolvedValueOnce(makeMutationResponse(graphWithChild, { createdPersonId: siblingId }, 7, true));
    vi.mocked(mockClient.createUnion).mockResolvedValueOnce(
      makeMutationResponse(graphWithSibling, { createdUnionId: parentUnionId }, 8, true),
    );

    fireEvent.click(screen.getByRole("button", { name: "Add Sibling" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Karthik" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Add Sibling" }));

    await waitFor(() => {
      expect(screen.getByTestId(`placeholder-card-${unkParentId}`)).toBeInTheDocument();
      expect(screen.getByTestId(`person-card-${siblingId}`)).toBeInTheDocument();
    });
  });

  it("handles mergePeople selection transfer & error persistence, delete-impact clearing stale selection, and pruned union warning clicks", async () => {
    const graphWithCarol: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, CAROL],
      unions: BASE_GRAPH.unions,
    };
    const warnings: GraphStateResponse["warnings"] = [
      {
        code: "WARN_UNION_PRUNED",
        message: "Automatically pruned 1 empty or solo childless union(s).",
        entityIds: [PRUNED_UNION_ID],
      },
    ];
    const mockClient = createMockApiClient(graphWithCarol, warnings);
    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${CAROL_ID}`)).toBeInTheDocument();
    });

    // 1. Click pruned union warning -> safely notifies without breaking selection
    fireEvent.click(screen.getByTestId(`person-card-${ALICE_ID}`));
    fireEvent.click(screen.getByRole("button", { name: /Empty union pruned/i }));
    expect(screen.getByRole("status")).toHaveTextContent(/automatically pruned/i);
    expect(screen.getByLabelText("Display Name")).toHaveValue("Alice");

    // 2. Merge Carol -> Alice: error keeps modal open; success closes modal and selects Alice
    fireEvent.click(screen.getByTestId(`person-card-${CAROL_ID}`));
    fireEvent.click(screen.getByRole("button", { name: "Merge Duplicate" }));

    const dialog = screen.getByRole("dialog", { name: /Merge Duplicate into Another Person/i });
    fireEvent.click(within(dialog).getByRole("radio", { name: /Alice/i }));

    vi.mocked(mockClient.mergePeople).mockRejectedValueOnce(
      new ApiClientError("Merge conflict detected.", { status: 422, code: "ERR_VALIDATION_FAILED" }),
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm Merge" }));

    await waitFor(() => {
      expect(within(dialog).getByRole("alert")).toHaveTextContent("Merge conflict detected.");
    });
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    vi.mocked(mockClient.mergePeople).mockResolvedValueOnce(
      makeMutationResponse(BASE_GRAPH, { deletedPersonIds: [CAROL_ID], updatedPersonIds: [ALICE_ID] }, 2, true),
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Confirm Merge" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByLabelText("Display Name")).toHaveValue("Alice");
    });

    // 3. Delete Union via /delete-impact clears stale union selection
    vi.mocked(mockClient.getUnionDeleteImpact).mockResolvedValueOnce({
      unionId: UNION_AB_ID,
      partnerCount: 2,
      childCount: 0,
    });
    vi.mocked(mockClient.deleteUnion).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [ALICE, BOB], unions: [] }, {
        deletedUnionIds: [UNION_AB_ID],
      }, 3, true),
    );

    fireEvent.click(screen.getByTestId(`union-hub-${UNION_AB_ID}`));
    fireEvent.click(screen.getByRole("button", { name: "Delete Union" }));

    const deleteUnionDialog = await screen.findByRole("dialog", { name: "Delete Union" });
    await waitFor(() => {
      expect(within(deleteUnionDialog).getByRole("button", { name: "Confirm Delete Union" })).toBeEnabled();
    });
    fireEvent.click(within(deleteUnionDialog).getByRole("button", { name: "Confirm Delete Union" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(
      screen.getByText(/Select a person or union on the tree to view or edit details/i),
    ).toBeInTheDocument();

    // 4. Delete Person via /delete-impact clears stale person selection
    vi.mocked(mockClient.getPersonDeleteImpact).mockResolvedValueOnce({
      personId: BOB_ID,
      partnerUnionCount: 0,
      childUnionCount: 0,
      wouldPruneUnionIds: [],
    });
    vi.mocked(mockClient.deletePerson).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [ALICE], unions: [] }, {
        deletedPersonIds: [BOB_ID],
      }, 4, true),
    );

    fireEvent.click(screen.getByTestId(`person-card-${BOB_ID}`));
    fireEvent.click(screen.getByRole("button", { name: "Delete Person" }));

    const deletePersonDialog = await screen.findByRole("dialog", { name: "Delete Person" });
    await waitFor(() => {
      expect(within(deletePersonDialog).getByRole("button", { name: "Confirm Delete Person" })).toBeEnabled();
    });
    fireEvent.click(within(deletePersonDialog).getByRole("button", { name: "Confirm Delete Person" }));

    await waitFor(() => {
      expect(screen.queryByTestId(`person-card-${BOB_ID}`)).not.toBeInTheDocument();
    });
    expect(
      screen.getByText(/Select a person or union on the tree to view or edit details/i),
    ).toBeInTheDocument();
  });

  it("supports Export JSON, Import JSON error display + confirmed replace, and 1-click Undo", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${ALICE_ID}`)).toBeInTheDocument();
    });

    // Export JSON
    fireEvent.click(screen.getByRole("button", { name: "Export JSON" }));
    await waitFor(() => {
      expect(mockClient.exportGraph).toHaveBeenCalledTimes(1);
    });
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);

    // Import JSON -> error keeps modal open
    fireEvent.click(screen.getByRole("button", { name: "Import JSON" }));
    const importDialog = screen.getByRole("dialog", { name: "Import Family Tree JSON Backup" });
    const fileInput = within(importDialog).getByLabelText("Backup JSON File");

    const invalidFile = new File(
      [JSON.stringify({ schemaVersion: 99, people: [], unions: [] })],
      "bad-v99.json",
      { type: "application/json" },
    );
    fireEvent.change(fileInput, { target: { files: [invalidFile] } });

    await waitFor(() => {
      expect(within(importDialog).getByText("bad-v99.json")).toBeInTheDocument();
    });

    vi.mocked(mockClient.importGraph).mockRejectedValueOnce(
      new ApiClientError("Unsupported schemaVersion; expected 1.", {
        status: 422,
        code: "ERR_UNSUPPORTED_SCHEMA_VERSION",
        details: [{ loc: ["schemaVersion"], msg: "Unsupported schemaVersion; expected 1." }],
      }),
    );

    fireEvent.click(within(importDialog).getByRole("button", { name: "Replace entire Personal Tree" }));

    await waitFor(() => {
      expect(
        within(importDialog).getByText("schemaVersion: Unsupported schemaVersion; expected 1."),
      ).toBeInTheDocument();
    });
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    // Valid import -> confirmed replace + 1-click Undo
    const validFile = new File(
      [JSON.stringify(SIMPLE_DEMO_GRAPH)],
      "valid-backup.json",
      { type: "application/json" },
    );
    fireEvent.change(fileInput, { target: { files: [validFile] } });
    await waitFor(() => {
      expect(within(importDialog).getByText("valid-backup.json")).toBeInTheDocument();
    });

    vi.mocked(mockClient.importGraph).mockResolvedValueOnce(
      makeMutationResponse(SIMPLE_DEMO_GRAPH, {}, 2, true),
    );
    fireEvent.click(within(importDialog).getByRole("button", { name: "Replace entire Personal Tree" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(screen.getByText("7 people")).toBeInTheDocument();

    const undoButton = screen.getByRole("button", { name: "Undo" });
    expect(undoButton).toBeEnabled();

    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(BASE_GRAPH, {}, 1, false),
    );
    fireEvent.click(undoButton);

    await waitFor(() => {
      expect(mockClient.undoGraph).toHaveBeenCalledTimes(1);
      expect(screen.getByText("2 people")).toBeInTheDocument();
    });
  });

  it("wires Canvas Anchor, bilingual ta-IN badges, delete fallback, Relationship Finder, and Demo Mode kinship isolation", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const mockClient = createMockApiClient(BASE_GRAPH);
    vi.mocked(mockClient.getKinshipFrom)
      .mockResolvedValueOnce({
        egoId: ALICE_ID,
        pack: "en-generic",
        labels: {
          [BOB_ID]: {
            primaryLabel: "Husband",
            romanized: null,
            tamilScript: null,
            englishGloss: "Husband",
            hopCount: 1,
            isConsanguineal: false,
            fallbackApplied: false,
          },
        },
      })
      .mockResolvedValueOnce({
        egoId: ALICE_ID,
        pack: "ta-IN",
        labels: {
          [BOB_ID]: {
            primaryLabel: "Kanavar / கணவர்",
            romanized: "Kanavar",
            tamilScript: "கணவர்",
            englishGloss: "Husband",
            hopCount: 1,
            isConsanguineal: false,
            fallbackApplied: false,
          },
        },
      });
    vi.mocked(mockClient.getKinshipBetween).mockResolvedValueOnce({
      egoId: ALICE_ID,
      targetId: BOB_ID,
      pack: "ta-IN",
      primary: {
        primaryLabel: "Kanavar / கணவர்",
        romanized: "Kanavar",
        tamilScript: "கணவர்",
        englishGloss: "Husband",
        hopCount: 1,
        affinalHopCount: 1,
        isConsanguineal: false,
        fallbackApplied: false,
        hops: [],
      },
      secondary: [],
      message: null,
    });

    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${ALICE_ID}`)).toBeInTheDocument();
    });

    // Anchor on Alice from Inspector
    fireEvent.click(screen.getByTestId(`person-card-${ALICE_ID}`));
    fireEvent.click(screen.getByRole("button", { name: "Set as Anchor" }));

    await waitFor(() => {
      expect(screen.getByTestId(`kinship-badge-${ALICE_ID}`)).toHaveTextContent(
        "Anchor",
      );
      expect(screen.getByTestId(`kinship-badge-${BOB_ID}`)).toHaveTextContent(
        "Husband",
      );
    });
    expect(screen.getByText("Anchor: Alice")).toBeInTheDocument();

    // Toggle to ta-IN in TopBar
    fireEvent.click(
      within(
        screen.getByRole("group", { name: "Kinship language pack" }),
      ).getByRole("button", { name: "தமிழ் (ta-IN)" }),
    );
    await waitFor(() => {
      expect(screen.getByTestId(`kinship-badge-${BOB_ID}`)).toHaveTextContent(
        "Kanavar / கணவர்",
      );
    });

    // Open Relationship Finder (pre-populated with Alice as Ego)
    fireEvent.click(
      screen.getByRole("button", { name: "Relationship Finder" }),
    );
    const rfDialog = screen.getByRole("dialog", { name: "Relationship Finder" });
    expect(within(rfDialog).getByTestId("rf-ego-selected")).toHaveTextContent(
      "Alice",
    );
    fireEvent.click(
      within(
        within(rfDialog).getByRole("listbox", { name: "Person B (Target)" }),
      ).getByRole("option", { name: /Bob/i }),
    );
    await waitFor(() => {
      expect(
        within(rfDialog).getByTestId("relationship-finder-results"),
      ).toHaveTextContent("Kanavar / கணவர்");
    });
    fireEvent.click(within(rfDialog).getByRole("button", { name: "Close" }));

    // Delete anchored Alice -> anchor clears cleanly with zero extra getKinshipFrom calls
    vi.mocked(mockClient.getPersonDeleteImpact).mockResolvedValueOnce({
      personId: ALICE_ID,
      partnerUnionCount: 1,
      childUnionCount: 0,
      wouldPruneUnionIds: [UNION_AB_ID],
    });
    vi.mocked(mockClient.deletePerson).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [BOB], unions: [] }, {
        deletedPersonIds: [ALICE_ID],
        prunedUnionIds: [UNION_AB_ID],
      }, 2, true),
    );
    fireEvent.click(screen.getByRole("button", { name: "Delete Person" }));
    const deleteDialog = await screen.findByRole("dialog", {
      name: "Delete Person",
    });
    await waitFor(() => {
      expect(
        within(deleteDialog).getByRole("button", {
          name: "Confirm Delete Person",
        }),
      ).toBeEnabled();
    });
    fireEvent.click(
      within(deleteDialog).getByRole("button", { name: "Confirm Delete Person" }),
    );
    await waitFor(() => {
      expect(
        screen.queryByTestId(`person-card-${ALICE_ID}`),
      ).not.toBeInTheDocument();
    });
    expect(screen.queryByTestId("topbar-anchor-pill")).not.toBeInTheDocument();
    expect(
      screen.queryByTestId(`kinship-badge-${BOB_ID}`),
    ).not.toBeInTheDocument();
    expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(2);

    // Enter Demo Mode -> offline kinship controls enabled while AI Note Import & mutations stay disabled
    const DEMO_MURUGAN_ID = "c24e20f7-50fd-4cfc-acd3-2cd6fab23196";
    const DEMO_MEENAKSHI_ID = "d9ed4d1c-4e13-43a9-b013-c7b8c8410fd3";
    const DEMO_SENTHIL_ID = "1897fbd0-3d34-4903-a3f8-7744328ada71";

    fireEvent.click(screen.getByRole("button", { name: "Demo Mode" }));
    expect(
      screen.getByRole("button", { name: "Relationship Finder" }),
    ).toBeEnabled();
    expect(
      within(
        screen.getByRole("group", { name: "Kinship language pack" }),
      ).getByRole("button", { name: "தமிழ் (ta-IN)" }),
    ).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Import from Notes (AI)" }),
    ).toBeDisabled();

    // Language pack carried over as ta-IN from Personal Mode; test toggling en-generic <-> ta-IN with Anchor on K. Murugan
    fireEvent.click(screen.getByTestId(`person-card-${DEMO_MURUGAN_ID}`));
    const demoSetAnchorBtn = screen.getByRole("button", {
      name: "Set as Anchor",
    });
    expect(demoSetAnchorBtn).toBeEnabled();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete Person" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Merge Duplicate" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "+ Add Person" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Undo" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Export JSON" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Import JSON" })).toBeDisabled();

    fireEvent.click(demoSetAnchorBtn);
    expect(screen.getByTestId("topbar-anchor-pill")).toHaveTextContent(
      "Anchor: K. Murugan",
    );
    expect(screen.getByTestId(`kinship-badge-${DEMO_MURUGAN_ID}`)).toHaveTextContent(
      "Anchor",
    );
    expect(screen.getByTestId(`kinship-badge-${DEMO_MEENAKSHI_ID}`)).toHaveTextContent(
      "Manaivi / மனைவி",
    );
    expect(screen.getByTestId(`kinship-badge-${DEMO_SENTHIL_ID}`)).toHaveTextContent(
      "Marumagan / மருமகன்",
    );

    // Switch to English in TopBar
    fireEvent.click(
      within(
        screen.getByRole("group", { name: "Kinship language pack" }),
      ).getByRole("button", { name: "English" }),
    );
    expect(screen.getByTestId(`kinship-badge-${DEMO_MEENAKSHI_ID}`)).toHaveTextContent(
      "Wife",
    );
    expect(screen.getByTestId(`kinship-badge-${DEMO_SENTHIL_ID}`)).toHaveTextContent(
      "Cross-Nephew",
    );

    // Open Relationship Finder in Demo Mode and inspect uncle-niece dual paths (V. Meenakshi -> K. Murugan)
    fireEvent.click(
      screen.getByRole("button", { name: "Relationship Finder" }),
    );
    const demoRfDialog = screen.getByRole("dialog", {
      name: "Relationship Finder",
    });
    fireEvent.click(
      within(
        within(demoRfDialog).getByRole("listbox", { name: "Person A (Ego)" }),
      ).getByRole("option", { name: /V\. Meenakshi/i }),
    );
    fireEvent.click(
      within(
        within(demoRfDialog).getByRole("listbox", { name: "Person B (Target)" }),
      ).getByRole("option", { name: /K\. Murugan/i }),
    );
    await waitFor(() => {
      const results = within(demoRfDialog).getByTestId(
        "relationship-finder-results",
      );
      expect(results).toHaveTextContent("Husband");
      expect(results).toHaveTextContent("also Mother's Brother");
    });

    // Toggle to ta-IN inside Demo Relationship Finder
    fireEvent.click(
      within(
        within(demoRfDialog).getByRole("group", {
          name: "Relationship Finder language pack",
        }),
      ).getByRole("button", { name: "தமிழ் (ta-IN)" }),
    );
    await waitFor(() => {
      const results = within(demoRfDialog).getByTestId(
        "relationship-finder-results",
      );
      expect(results).toHaveTextContent("Kanavar / கணவர்");
      expect(results).toHaveTextContent("also Maama / மாமா (Mother's Brother)");
    });
    fireEvent.click(within(demoRfDialog).getByRole("button", { name: "Close" }));

    // Clear Anchor from TopBar pill
    fireEvent.click(
      within(screen.getByTestId("topbar-anchor-pill")).getByRole("button", {
        name: "Clear Anchor",
      }),
    );
    expect(screen.queryByTestId("topbar-anchor-pill")).not.toBeInTheDocument();
    expect(
      screen.queryByTestId(`kinship-badge-${DEMO_MEENAKSHI_ID}`),
    ).not.toBeInTheDocument();

    // Still zero extra backend kinship calls and zero fetch calls!
    expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(2);
    expect(mockClient.getKinshipBetween).toHaveBeenCalledTimes(1);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("wires Import from Notes (AI) -> extract -> ambiguity recompile -> apply -> 1-click Undo and Demo Mode isolation", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const mockClient = createMockApiClient(BASE_GRAPH);

    const kavithaId = "44444444-4444-4444-8444-444444444444";
    const kavithaPerson = makePerson(kavithaId, "Kavitha", { gender: "female" });
    const graphWithKavitha: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, kavithaPerson],
      unions: BASE_GRAPH.unions,
    };

    const extraction = {
      people: [
        {
          tempId: "p1",
          displayName: "Kavitha",
          aliases: [],
          gender: "female" as const,
          isPlaceholderHint: false,
          birthCirca: false,
          deathCirca: false,
        },
      ],
      claims: [
        {
          claimId: "c1",
          subjectRef: "p1",
          objectRef: "ANCHOR",
          claimKind: "kinship_term" as const,
          relationTerm: "chithi",
          sideHint: "unknown" as const,
          seniorityHint: "younger" as const,
          unionType: "unknown" as const,
          unionStatus: "unknown" as const,
        },
      ],
      ambiguityNotes: [],
    };

    const initialProposal: ProposalResponse = {
      baseSnapshotId: 1,
      extraction,
      anchorPersonId: ALICE_ID,
      ambiguities: [
        {
          claimId: "c1",
          relationTerm: "chithi",
          subjectRef: "p1",
          subjectName: "Kavitha",
          objectRef: "ANCHOR",
          objectName: "Alice",
          candidates: [
            {
              patternKey: "mother_younger_sister",
              englishLabel: "Mother's Younger Sister",
              taLabel: "Chithi / சித்தி",
              side: "maternal",
              seniority: "younger",
              targetGender: "female",
            },
            {
              patternKey: "father_younger_brother_wife",
              englishLabel: "Father's Younger Brother's Wife",
              taLabel: "Chithi / சித்தி",
              side: "paternal",
              seniority: "younger",
              targetGender: "female",
            },
          ],
          selectedPatternKey: null,
          isSkipped: false,
          resolved: false,
        },
      ],
      unresolvedAmbiguityCount: 1,
      fuzzyMatches: [],
      initialConflicts: [],
      fieldOverwrites: [],
      quarantinedClaims: [],
      warnings: [],
      diff: {
        newPeopleCount: 1,
        updatedPeopleCount: 0,
        reusedPlaceholderCount: 0,
        newUnionsCount: 0,
        updatedUnionsCount: 0,
        people: [
          {
            tempId: null,
            personId: ALICE_ID,
            displayName: "Alice",
            gender: "female",
            isPlaceholder: false,
            action: "anchor",
          },
        ],
        unions: [],
      },
      proposedGraph: BASE_GRAPH,
      metrics: null,
    };

    const resolvedProposal: ProposalResponse = {
      ...initialProposal,
      ambiguities: [
        {
          ...initialProposal.ambiguities[0],
          selectedPatternKey: "mother_younger_sister",
          resolved: true,
        },
      ],
      unresolvedAmbiguityCount: 0,
      diff: {
        ...initialProposal.diff,
        newPeopleCount: 1,
        newUnionsCount: 1,
        people: [
          ...initialProposal.diff.people,
          {
            tempId: "p1",
            personId: kavithaId,
            displayName: "Kavitha",
            gender: "female",
            isPlaceholder: false,
            action: "create",
          },
        ],
      },
      proposedGraph: graphWithKavitha,
    };

    vi.mocked(mockClient.extractFromNotes).mockResolvedValueOnce(initialProposal);
    vi.mocked(mockClient.recompileIngestion).mockResolvedValueOnce(resolvedProposal);
    vi.mocked(mockClient.applyIngestion).mockResolvedValueOnce(
      makeMutationResponse(graphWithKavitha, { updatedPersonIds: [kavithaId] }, 2, true),
    );
    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(BASE_GRAPH, {}, 1, false),
    );

    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${ALICE_ID}`)).toBeInTheDocument();
    });

    // Select Alice so Anchor defaults to Alice
    fireEvent.click(screen.getByTestId(`person-card-${ALICE_ID}`));

    fireEvent.click(screen.getByRole("button", { name: "Import from Notes (AI)" }));
    const dialog = await screen.findByRole("dialog", { name: "Import from Notes (AI)" });

    await waitFor(() => {
      expect(within(dialog).getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });
    expect(
      within(dialog).getByLabelText("Who is speaking in this note? (Optional Anchor)"),
    ).toHaveValue(ALICE_ID);

    fireEvent.change(within(dialog).getByLabelText("Family Notes"), {
      target: { value: "En chithi Kavitha" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Extract Proposal" }));

    await waitFor(() => {
      expect(within(dialog).getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    const approveBtn = within(dialog).getByRole("button", { name: "Approve All" });
    expect(approveBtn).toBeDisabled();

    // Resolve ambiguity -> triggers recompile while preserving anchorPersonId
    fireEvent.change(
      within(dialog).getByLabelText(/Meaning for chithi/i),
      { target: { value: "mother_younger_sister" } },
    );

    await waitFor(() => {
      expect(mockClient.recompileIngestion).toHaveBeenCalledWith(
        expect.objectContaining({
          baseSnapshotId: 1,
          resolutions: expect.objectContaining({
            anchorPersonId: ALICE_ID,
            termChoices: { c1: "mother_younger_sister" },
          }),
        }),
      );
      expect(within(dialog).getByRole("button", { name: "Approve All" })).toBeEnabled();
    });

    fireEvent.click(within(dialog).getByRole("button", { name: "Approve All" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByTestId(`person-card-${kavithaId}`)).toBeInTheDocument();
      expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByText("Anchor: Alice")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/1-click Undo/i);

    // 1-click Undo reverts the imported proposal and refreshes kinship badges for the retained anchor
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => {
      expect(screen.queryByTestId(`person-card-${kavithaId}`)).not.toBeInTheDocument();
      expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(2);
    });
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("shows Warming up... badge on TopBar button while warming up and clears when ready", async () => {
    vi.useFakeTimers();
    try {
      const mockClient = createMockApiClient(BASE_GRAPH);
      vi.mocked(mockClient.getIngestionStatus)
        .mockResolvedValueOnce({
          ollamaReachable: true,
          modelConfigured: "gemma4:e4b",
          modelAvailable: true,
          modelLoaded: false,
          warmingUp: true,
          vramFullyResident: null,
          sizeBytes: null,
          sizeVramBytes: null,
          warnings: [],
          guidance: "Warming up...",
        })
        .mockResolvedValueOnce({
          ollamaReachable: true,
          modelConfigured: "gemma4:e4b",
          modelAvailable: true,
          modelLoaded: true,
          warmingUp: false,
          vramFullyResident: true,
          sizeBytes: 4000,
          sizeVramBytes: 4000,
          warnings: [],
          guidance: "Ready",
        });

      render(<App client={mockClient} />);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });

      const noteImportBtn = screen.getByRole("button", {
        name: /Import from Notes \(AI\)/i,
      });
      expect(noteImportBtn).toBeEnabled();
      expect(within(noteImportBtn).getByText("Warming up...")).toBeInTheDocument();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(1500);
      });

      expect(within(noteImportBtn).queryByText("Warming up...")).not.toBeInTheDocument();
      expect(noteImportBtn).toBeEnabled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("collapses Inspector to free full canvas width and auto-expands on card selection or Search (#64)", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    render(<App client={mockClient} />);

    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${ALICE_ID}`)).toBeInTheDocument();
    });

    // Inspector starts expanded
    expect(screen.getByTestId("inspector-collapse-btn")).toBeInTheDocument();
    expect(screen.queryByTestId("inspector-expand-btn")).not.toBeInTheDocument();

    // Collapse Inspector
    fireEvent.click(screen.getByTestId("inspector-collapse-btn"));
    expect(screen.queryByLabelText("Inspector Panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("inspector-expand-btn")).toHaveAttribute(
      "aria-expanded",
      "false",
    );

    // Click card -> auto-expands
    fireEvent.click(screen.getByTestId(`person-card-${ALICE_ID}`));
    expect(screen.getByLabelText("Inspector Panel")).toBeInTheDocument();
    expect(screen.getByLabelText("Display Name")).toHaveValue("Alice");

    // Collapse again and click Show Inspector
    fireEvent.click(screen.getByTestId("inspector-collapse-btn"));
    expect(screen.queryByLabelText("Inspector Panel")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("inspector-expand-btn"));
    expect(screen.getByLabelText("Inspector Panel")).toBeInTheDocument();

    // Collapse again and jump via Search -> auto-expands
    fireEvent.click(screen.getByTestId("inspector-collapse-btn"));
    const searchInput = screen.getByRole("combobox", {
      name: /Search relatives by name or alias/i,
    });
    fireEvent.change(searchInput, { target: { value: "Bob" } });
    const option = await screen.findByRole("option", { name: /Bob/i });
    fireEvent.mouseDown(option);
    expect(screen.getByLabelText("Inspector Panel")).toBeInTheDocument();
    expect(screen.getByLabelText("Display Name")).toHaveValue("Bob");
  });

  it("applies a partial selective subset via Apply Selected and restores the prior tree on 1-click Undo (#68)", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const kavithaId = "44444444-4444-4444-8444-444444444444";
    const rameshId = "55555555-5555-4555-8555-555555555555";
    const kavithaPerson = makePerson(kavithaId, "Kavitha", { gender: "female" });
    const graphWithKavithaOnly: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, kavithaPerson],
      unions: BASE_GRAPH.unions,
    };

    const extraction = {
      people: [
        {
          tempId: "p1",
          displayName: "Kavitha",
          aliases: [],
          gender: "female" as const,
          isPlaceholderHint: false,
          birthCirca: false,
          deathCirca: false,
        },
        {
          tempId: "p2",
          displayName: "Ramesh",
          aliases: [],
          gender: "male" as const,
          isPlaceholderHint: false,
          birthCirca: false,
          deathCirca: false,
        },
      ],
      claims: [
        {
          claimId: "c1",
          subjectRef: "p1",
          objectRef: "ANCHOR",
          claimKind: "direct" as const,
          directRelation: "sibling_of" as const,
          sideHint: "unknown" as const,
          seniorityHint: "younger" as const,
          unionType: "unknown" as const,
          unionStatus: "unknown" as const,
          sourceQuote: "My younger sister Kavitha",
        },
        {
          claimId: "c2",
          subjectRef: "p2",
          objectRef: "p1",
          claimKind: "direct" as const,
          directRelation: "spouse_of" as const,
          sideHint: "unknown" as const,
          seniorityHint: "unknown" as const,
          unionType: "marriage" as const,
          unionStatus: "active" as const,
          sourceQuote: "her husband Ramesh",
        },
      ],
      ambiguityNotes: [],
    };

    const fullProposal: ProposalResponse = {
      baseSnapshotId: 1,
      extraction,
      anchorPersonId: ALICE_ID,
      ambiguities: [],
      unresolvedAmbiguityCount: 0,
      fuzzyMatches: [],
      initialConflicts: [],
      fieldOverwrites: [],
      quarantinedClaims: [],
      warnings: [],
      diff: {
        newPeopleCount: 2,
        updatedPeopleCount: 0,
        reusedPlaceholderCount: 0,
        newUnionsCount: 1,
        updatedUnionsCount: 0,
        people: [
          {
            tempId: null,
            personId: ALICE_ID,
            displayName: "Alice",
            gender: "female",
            isPlaceholder: false,
            action: "anchor",
          },
          {
            tempId: "p1",
            personId: kavithaId,
            displayName: "Kavitha",
            gender: "female",
            isLiving: true,
            isPlaceholder: false,
            action: "create",
          },
          {
            tempId: "p2",
            personId: rameshId,
            displayName: "Ramesh",
            gender: "male",
            isLiving: true,
            isPlaceholder: false,
            action: "create",
          },
        ],
        unions: [],
      },
      proposedGraph: graphWithKavithaOnly,
      metrics: null,
    };

    const partialProposal: ProposalResponse = {
      ...fullProposal,
      diff: {
        ...fullProposal.diff,
        newPeopleCount: 1,
        newUnionsCount: 0,
        people: fullProposal.diff.people.slice(0, 2),
      },
    };

    vi.mocked(mockClient.extractFromNotes).mockResolvedValueOnce(fullProposal);
    vi.mocked(mockClient.recompileIngestion).mockResolvedValueOnce(partialProposal);
    vi.mocked(mockClient.applyIngestion).mockResolvedValueOnce(
      makeMutationResponse(graphWithKavithaOnly, { updatedPersonIds: [kavithaId] }, 2, true),
    );
    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(BASE_GRAPH, {}, 1, false),
    );

    render(<App client={mockClient} />);
    await waitFor(() => {
      expect(screen.getByTestId(`person-card-${ALICE_ID}`)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId(`person-card-${ALICE_ID}`));
    fireEvent.click(screen.getByRole("button", { name: "Import from Notes (AI)" }));
    const dialog = await screen.findByRole("dialog", { name: "Import from Notes (AI)" });

    await waitFor(() => {
      expect(within(dialog).getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(within(dialog).getByLabelText("Family Notes"), {
      target: { value: "My younger sister Kavitha and her husband Ramesh" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(within(dialog).getByTestId("proposed-people-section")).toBeInTheDocument();
    });

    expect(within(dialog).getByRole("button", { name: "Approve All" })).toBeEnabled();

    fireEvent.click(
      within(dialog).getByRole("checkbox", { name: "Include person Ramesh" }),
    );
    await waitFor(() => {
      expect(mockClient.recompileIngestion).toHaveBeenCalledWith(
        expect.objectContaining({
          resolutions: expect.objectContaining({
            skippedPersonTempIds: ["p2"],
          }),
        }),
      );
      expect(within(dialog).getByRole("button", { name: "Apply Selected" })).toBeEnabled();
    });

    fireEvent.click(within(dialog).getByRole("button", { name: "Apply Selected" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByTestId(`person-card-${kavithaId}`)).toBeInTheDocument();
      expect(screen.queryByTestId(`person-card-${rameshId}`)).not.toBeInTheDocument();
    });
    expect(mockClient.applyIngestion).toHaveBeenCalledWith(
      expect.objectContaining({
        resolutions: expect.objectContaining({
          skippedPersonTempIds: ["p2"],
        }),
      }),
    );

    // 1-click Undo restores prior tree
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => {
      expect(mockClient.undoGraph).toHaveBeenCalledTimes(1);
      expect(screen.queryByTestId(`person-card-${kavithaId}`)).not.toBeInTheDocument();
    });
  });
});
