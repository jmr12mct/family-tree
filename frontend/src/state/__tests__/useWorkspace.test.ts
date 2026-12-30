import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiClientError,
  createApiClient,
  type ApiClient,
  type FamilyGraph,
  type GraphMutationResponse,
  type GraphStateResponse,
  type KinshipFromResponse,
  type Person,
  type PersonDeleteImpactResponse,
  type Union,
  type UnionDeleteImpactResponse,
} from "../../api/client";
import { SIMPLE_DEMO_GRAPH, TAMIL_DEMO_GRAPH } from "../../demo";
import { useWorkspace } from "../useWorkspace";
import { formatApiErrorMessage } from "../workspaceHelpers";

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
): GraphStateResponse {
  return {
    snapshotId,
    canUndo,
    graph,
    warnings: [],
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

function createMockApiClient(initialGraph: FamilyGraph = BASE_GRAPH) {
  const client: ApiClient = {
    baseUrl: "http://127.0.0.1:8000",
    getHealth: vi.fn().mockResolvedValue({
      status: "ok",
      dbReachable: true,
      schemaVersion: 1,
    }),
    getGraph: vi.fn().mockResolvedValue(makeStateResponse(initialGraph)),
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
  return client;
}

describe("useWorkspace", () => {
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
    anchorClickSpy.mockRestore();
    vi.restoreAllMocks();
  });

  it("boots in Personal Mode by calling getGraph once", async () => {
    const mockClient = createMockApiClient();
    const { result } = renderHook(() => useWorkspace(mockClient));

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    expect(mockClient.getGraph).toHaveBeenCalledTimes(1);
    expect(result.current.mode).toBe("personal");
    expect(result.current.isDemoMode).toBe(false);
    expect(result.current.snapshotId).toBe(1);
    expect(result.current.graph).toEqual(BASE_GRAPH);
  });

  it("isolates Demo Mode switches, sample JSON download, and blocked mutations from backend calls", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const mockClient = createMockApiClient();
    const { result } = renderHook(() => useWorkspace(mockClient));

    await waitFor(() => {
      expect(result.current.isLoading).toBe(false);
    });

    act(() => {
      result.current.enterDemoMode("simple");
    });

    expect(result.current.isDemoMode).toBe(true);
    expect(result.current.demoPresetId).toBe("simple");
    expect(result.current.graph).toEqual(SIMPLE_DEMO_GRAPH);
    expect(result.current.canUndo).toBe(false);

    act(() => {
      result.current.selectDemoPreset("tamil");
    });
    expect(result.current.demoPresetId).toBe("tamil");
    expect(result.current.graph).toEqual(TAMIL_DEMO_GRAPH);

    act(() => {
      result.current.downloadDemoSampleJson();
    });
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);
    expect(revokeObjectUrlSpy).toHaveBeenCalledWith("blob:mock-download");

    // Mutating/export/import/undo helpers must no-op in Demo Mode
    await act(async () => {
      await result.current.createPerson({
        displayName: "Blocked",
        gender: "male",
        isPlaceholder: false,
      });
      await result.current.exportPersonalJson();
      await result.current.importPersonalJson(SIMPLE_DEMO_GRAPH);
      await result.current.undoGraph();
    });

    act(() => {
      result.current.exitDemoMode();
    });

    expect(result.current.isDemoMode).toBe(false);
    expect(result.current.graph).toEqual(BASE_GRAPH);
    expect(mockClient.getGraph).toHaveBeenCalledTimes(1);
    expect(mockClient.createPerson).not.toHaveBeenCalled();
    expect(mockClient.exportGraph).not.toHaveBeenCalled();
    expect(mockClient.importGraph).not.toHaveBeenCalled();
    expect(mockClient.undoGraph).not.toHaveBeenCalled();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("handles addSpouse, addChild, and addParents happy paths and exact multi-step undo rollbacks", async () => {
    const mockClient = createMockApiClient();
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    // 1. addSpouse happy path
    const newSpouseId = "44444444-4444-4444-8444-444444444444";
    const spousePerson = makePerson(newSpouseId, "Spouse One", { gender: "male" });
    const afterSpouseCreate: FamilyGraph = {
      schemaVersion: 1,
      people: [...(BASE_GRAPH.people ?? []), spousePerson],
      unions: BASE_GRAPH.unions,
    };
    const afterSpouseUnion: FamilyGraph = {
      schemaVersion: 1,
      people: afterSpouseCreate.people,
      unions: [
        ...(BASE_GRAPH.unions ?? []),
        makeUnion("cccccccc-cccc-4ccc-8ccc-cccccccccccc", [ALICE_ID, newSpouseId]),
      ],
    };

    vi.mocked(mockClient.createPerson).mockResolvedValueOnce(
      makeMutationResponse(afterSpouseCreate, { createdPersonId: newSpouseId }, 2, true),
    );
    vi.mocked(mockClient.createUnion).mockResolvedValueOnce(
      makeMutationResponse(afterSpouseUnion, { createdUnionId: "cccccccc-cccc-4ccc-8ccc-cccccccccccc" }, 3, true),
    );

    await act(async () => {
      await result.current.addSpouse({
        anchorPersonId: ALICE_ID,
        partner: { displayName: "Spouse One", gender: "male", isPlaceholder: false },
        unionType: "marriage",
        unionStatus: "active",
      });
    });

    expect(result.current.graph).toEqual(afterSpouseUnion);
    expect(mockClient.undoGraph).not.toHaveBeenCalled();

    // 2. addChild rollback (1 undo when updateUnion fails)
    const newChildId = "55555555-5555-4555-8555-555555555555";
    vi.mocked(mockClient.createPerson).mockResolvedValueOnce(
      makeMutationResponse(afterSpouseUnion, { createdPersonId: newChildId }, 4, true),
    );
    vi.mocked(mockClient.updateUnion).mockRejectedValueOnce(
      new ApiClientError("Child birthDate must be strictly later than parent birthDate.", {
        status: 422,
        code: "ERR_CHILD_NOT_YOUNGER_THAN_PARENT",
      }),
    );
    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(afterSpouseUnion, {}, 3, true),
    );

    await act(async () => {
      await result.current.addChild({
        anchorPersonId: ALICE_ID,
        targetUnionId: UNION_AB_ID,
        child: { displayName: "Younger", gender: "female", isPlaceholder: false },
      });
    });

    expect(mockClient.undoGraph).toHaveBeenCalledTimes(1);
    expect(result.current.errorMessage).toContain(
      "Child birthDate must be strictly later than parent birthDate.",
    );
    expect(result.current.graph).toEqual(afterSpouseUnion);

    // 3. addParents (2 parents) rollback -> exact 2 undos when createUnion fails
    vi.mocked(mockClient.undoGraph).mockClear();
    const p1Id = "66666666-6666-4666-8666-666666666666";
    const p2Id = "77777777-7777-4777-8777-777777777777";
    vi.mocked(mockClient.createPerson)
      .mockResolvedValueOnce(makeMutationResponse(afterSpouseUnion, { createdPersonId: p1Id }, 4, true))
      .mockResolvedValueOnce(makeMutationResponse(afterSpouseUnion, { createdPersonId: p2Id }, 5, true));
    vi.mocked(mockClient.createUnion).mockRejectedValueOnce(
      new ApiClientError("Ancestry cycle detected.", {
        status: 422,
        code: "ERR_ANCESTRY_CYCLE",
      }),
    );
    vi.mocked(mockClient.undoGraph)
      .mockResolvedValueOnce(makeMutationResponse(afterSpouseUnion, {}, 4, true))
      .mockResolvedValueOnce(makeMutationResponse(afterSpouseUnion, {}, 3, true));

    await act(async () => {
      await result.current.addParents({
        childPersonId: ALICE_ID,
        usePlaceholders: true,
        parentOne: { displayName: "Unknown Father", gender: "male", isPlaceholder: true },
        parentTwo: { displayName: "Unknown Mother", gender: "female", isPlaceholder: true },
      });
    });

    expect(mockClient.undoGraph).toHaveBeenCalledTimes(2);
    expect(result.current.errorMessage).toContain("Ancestry cycle detected.");
  });

  it("addSibling without parent union creates Unknown Parent + sibling + union, and rolls back 2 undos on failure", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    const placeholderParentId = "88888888-8888-4888-8888-888888888888";
    const siblingId = "99999999-9999-4999-8999-999999999999";
    const parentUnionId = "dddddddd-dddd-4ddd-8ddd-dddddddddddd";

    const placeholderPerson = makePerson(placeholderParentId, "Unknown Parent", {
      isPlaceholder: true,
      gender: "unknown",
      isLiving: null,
    });
    const siblingPerson = makePerson(siblingId, "Arjun", { gender: "male" });
    const finalGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, placeholderPerson, siblingPerson],
      unions: [
        ...(BASE_GRAPH.unions ?? []),
        makeUnion(parentUnionId, [placeholderParentId], [ALICE_ID, siblingId], {
          unionType: "unknown",
          unionStatus: "unknown",
        }),
      ],
    };

    vi.mocked(mockClient.createPerson)
      .mockResolvedValueOnce(
        makeMutationResponse(
          { schemaVersion: 1, people: [ALICE, BOB, placeholderPerson], unions: BASE_GRAPH.unions },
          { createdPersonId: placeholderParentId },
          2,
          true,
        ),
      )
      .mockResolvedValueOnce(
        makeMutationResponse(
          {
            schemaVersion: 1,
            people: [ALICE, BOB, placeholderPerson, siblingPerson],
            unions: BASE_GRAPH.unions,
          },
          { createdPersonId: siblingId },
          3,
          true,
        ),
      );
    vi.mocked(mockClient.createUnion).mockResolvedValueOnce(
      makeMutationResponse(finalGraph, { createdUnionId: parentUnionId }, 4, true),
    );

    await act(async () => {
      await result.current.addSibling({
        anchorPersonId: ALICE_ID,
        sibling: { displayName: "Arjun", gender: "male", isPlaceholder: false },
      });
    });

    expect(mockClient.createPerson).toHaveBeenNthCalledWith(1, {
      displayName: "Unknown Parent",
      aliases: [],
      isPlaceholder: true,
      gender: "unknown",
      birthDate: null,
      deathDate: null,
      isLiving: null,
      nativePlace: null,
      notes: null,
    });
    expect(mockClient.createUnion).toHaveBeenCalledWith({
      partnerIds: [placeholderParentId],
      childIds: [ALICE_ID, siblingId],
      birthOrderKnown: false,
      unionType: "unknown",
      unionStatus: "unknown",
    });
    expect(result.current.graph).toEqual(finalGraph);

    // Now test failure on step 3 against BASE_GRAPH -> exactly 2 undos
    const rollbackClient = createMockApiClient(BASE_GRAPH);
    const { result: rollbackResult } = renderHook(() => useWorkspace(rollbackClient));
    await waitFor(() => expect(rollbackResult.current.isLoading).toBe(false));

    vi.mocked(rollbackClient.createPerson)
      .mockResolvedValueOnce(makeMutationResponse(BASE_GRAPH, { createdPersonId: placeholderParentId }, 2, true))
      .mockResolvedValueOnce(makeMutationResponse(BASE_GRAPH, { createdPersonId: siblingId }, 3, true));
    vi.mocked(rollbackClient.createUnion).mockRejectedValueOnce(
      new ApiClientError("Link failed", { status: 422, code: "ERR_VALIDATION_FAILED" }),
    );
    vi.mocked(rollbackClient.undoGraph)
      .mockResolvedValueOnce(makeMutationResponse(BASE_GRAPH, {}, 2, true))
      .mockResolvedValueOnce(makeMutationResponse(BASE_GRAPH, {}, 1, false));

    await act(async () => {
      await rollbackResult.current.addSibling({
        anchorPersonId: ALICE_ID,
        sibling: { displayName: "Arjun", gender: "male", isPlaceholder: false },
      });
    });

    expect(rollbackClient.undoGraph).toHaveBeenCalledTimes(2);
    expect(rollbackResult.current.errorMessage).toBe("Link failed");
    expect(rollbackResult.current.graph).toEqual(BASE_GRAPH);
  });

  it("confirmMerge transfers selection from sourceId to targetId on success and keeps modal open on error", async () => {
    const graphWithCarol: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, CAROL],
      unions: BASE_GRAPH.unions,
    };
    const mockClient = createMockApiClient(graphWithCarol);
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.selectPerson(CAROL_ID);
      result.current.openMergeModal(CAROL_ID);
    });
    expect(result.current.isMergeModalOpen).toBe(true);

    vi.mocked(mockClient.mergePeople).mockRejectedValueOnce(
      new ApiClientError("Cannot merge co-partners.", {
        status: 422,
        code: "ERR_MERGE_PARTNERS",
      }),
    );

    await act(async () => {
      await result.current.confirmMerge({ sourceId: CAROL_ID, targetId: ALICE_ID });
    });

    expect(result.current.isMergeModalOpen).toBe(true);
    expect(result.current.mergeError).toBe("Cannot merge co-partners.");
    expect(result.current.selectedPersonId).toBe(CAROL_ID);

    const mergedGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB],
      unions: BASE_GRAPH.unions,
    };
    vi.mocked(mockClient.mergePeople).mockResolvedValueOnce(
      makeMutationResponse(mergedGraph, { deletedPersonIds: [CAROL_ID], updatedPersonIds: [ALICE_ID] }, 2, true),
    );

    await act(async () => {
      await result.current.confirmMerge({ sourceId: CAROL_ID, targetId: ALICE_ID });
    });

    expect(result.current.isMergeModalOpen).toBe(false);
    expect(result.current.mergeError).toBeNull();
    expect(result.current.selectedPersonId).toBe(ALICE_ID);
  });

  it("deletePerson and deleteUnion fetch delete-impact and clear stale selection on confirm", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const personImpact: PersonDeleteImpactResponse = {
      personId: BOB_ID,
      partnerUnionCount: 1,
      childUnionCount: 0,
      wouldPruneUnionIds: [UNION_AB_ID],
    };
    const unionImpact: UnionDeleteImpactResponse = {
      unionId: UNION_AB_ID,
      partnerCount: 2,
      childCount: 0,
    };
    vi.mocked(mockClient.getPersonDeleteImpact).mockResolvedValueOnce(personImpact);
    vi.mocked(mockClient.getUnionDeleteImpact).mockResolvedValueOnce(unionImpact);
    vi.mocked(mockClient.deletePerson).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [ALICE], unions: [] }, {
        deletedPersonIds: [BOB_ID],
        prunedUnionIds: [UNION_AB_ID],
      }),
    );
    vi.mocked(mockClient.deleteUnion).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [ALICE, BOB], unions: [] }, {
        deletedUnionIds: [UNION_AB_ID],
      }),
    );

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    // Delete person clears selectedPersonId
    act(() => result.current.selectPerson(BOB_ID));
    await act(async () => {
      await result.current.requestDeletePerson(BOB_ID);
    });
    expect(mockClient.getPersonDeleteImpact).toHaveBeenCalledWith(BOB_ID);
    expect(result.current.deleteTarget?.kind).toBe("person");

    await act(async () => {
      await result.current.confirmDelete();
    });
    expect(result.current.deleteTarget).toBeNull();
    expect(result.current.selectedPersonId).toBeNull();

    // Delete union clears selectedUnionId
    const mockClient2 = createMockApiClient(BASE_GRAPH);
    vi.mocked(mockClient2.getUnionDeleteImpact).mockResolvedValueOnce(unionImpact);
    vi.mocked(mockClient2.deleteUnion).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [ALICE, BOB], unions: [] }, {
        deletedUnionIds: [UNION_AB_ID],
      }),
    );
    const { result: result2 } = renderHook(() => useWorkspace(mockClient2));
    await waitFor(() => expect(result2.current.isLoading).toBe(false));

    act(() => result2.current.selectUnion(UNION_AB_ID));
    await act(async () => {
      await result2.current.requestDeleteUnion(UNION_AB_ID);
    });
    expect(mockClient2.getUnionDeleteImpact).toHaveBeenCalledWith(UNION_AB_ID);

    await act(async () => {
      await result2.current.confirmDelete();
    });
    expect(result2.current.deleteTarget).toBeNull();
    expect(result2.current.selectedUnionId).toBeNull();
  });

  it("safely notifies when focusing a pruned union ID without breaking existing selection", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.selectPerson(ALICE_ID);
      result.current.focusEntity(PRUNED_UNION_ID);
    });

    expect(result.current.selectedPersonId).toBe(ALICE_ID);
    expect(result.current.selectedUnionId).toBeNull();
    expect(result.current.focusRequest).toBeNull();
    expect(result.current.noticeMessage).toMatch(/automatically pruned/i);
  });

  it("handles JSON export, invalid import error details, confirmed replace, and 1-click Undo", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    // Export
    await act(async () => {
      await result.current.exportPersonalJson();
    });
    expect(mockClient.exportGraph).toHaveBeenCalledTimes(1);
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1);

    // Import failure keeps modal open and surfaces details
    act(() => result.current.openImportModal());
    expect(result.current.isImportOpen).toBe(true);

    vi.mocked(mockClient.importGraph).mockRejectedValueOnce(
      new ApiClientError("Unsupported schemaVersion; expected 1.", {
        status: 422,
        code: "ERR_UNSUPPORTED_SCHEMA_VERSION",
        details: [{ loc: ["schemaVersion"], msg: "Unsupported schemaVersion; expected 1." }],
      }),
    );

    await act(async () => {
      await result.current.importPersonalJson({ schemaVersion: 99, people: [], unions: [] });
    });

    expect(result.current.isImportOpen).toBe(true);
    expect(result.current.importError).toContain("Unsupported schemaVersion");
    expect(result.current.importErrorDetails).toHaveLength(1);

    // Valid import closes modal, updates graph, and allows 1-click Undo
    vi.mocked(mockClient.importGraph).mockResolvedValueOnce(
      makeMutationResponse(SIMPLE_DEMO_GRAPH, {}, 5, true),
    );
    await act(async () => {
      await result.current.importPersonalJson(SIMPLE_DEMO_GRAPH);
    });

    expect(result.current.isImportOpen).toBe(false);
    expect(result.current.importError).toBeNull();
    expect(result.current.graph).toEqual(SIMPLE_DEMO_GRAPH);
    expect(result.current.canUndo).toBe(true);
    expect(result.current.noticeMessage).toMatch(/1-click Undo/i);

    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(BASE_GRAPH, {}, 4, true),
    );
    await act(async () => {
      await result.current.undoGraph();
    });
    expect(result.current.graph).toEqual(BASE_GRAPH);
  });

  it("strips canary PII from non-JSON HTTP errors, network errors, and generic JS errors", async () => {
    const canary = "CanaryPiiDisplayName";
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(`<html>Unhandled server error mentioning ${canary}</html>`, {
        status: 500,
      }),
    );
    const client = createApiClient(
      "http://127.0.0.1:8000",
      mockFetch as unknown as typeof fetch,
    );

    let httpError: unknown;
    try {
      await client.createPerson({
        displayName: canary,
        isPlaceholder: false,
        gender: "male",
      });
    } catch (err) {
      httpError = err;
    }

    expect(httpError).toBeInstanceOf(ApiClientError);
    expect(formatApiErrorMessage(httpError, "Fallback error")).toBe(
      "Request failed with status 500",
    );

    const networkErr = new ApiClientError(`Socket error for ${canary}`, {
      status: 0,
      code: "ERR_NETWORK",
    });
    const formattedNet = formatApiErrorMessage(networkErr, "Fallback error");
    expect(formattedNet).not.toContain(canary);
    expect(formattedNet).toMatch(/Unable to reach the local FamilyTree server/i);

    expect(formatApiErrorMessage(new Error(`Leak ${canary}`), "Safe fallback")).toBe(
      "Safe fallback",
    );
  });

  it("blocks double-fire mutations with a synchronous mutex until the in-flight call settles", async () => {
    let resolveCreate!: (value: GraphMutationResponse) => void;
    const pendingCreate = new Promise<GraphMutationResponse>((resolve) => {
      resolveCreate = resolve;
    });

    const mockClient = createMockApiClient(BASE_GRAPH);
    vi.mocked(mockClient.createPerson).mockReturnValueOnce(pendingCreate);

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    let firstPromise!: Promise<void>;
    let secondPromise!: Promise<void>;
    act(() => {
      firstPromise = result.current.createPerson({
        displayName: "First Click",
        gender: "female",
        isPlaceholder: false,
      });
      secondPromise = result.current.createPerson({
        displayName: "Rapid Double Click",
        gender: "female",
        isPlaceholder: false,
      });
    });

    expect(mockClient.createPerson).toHaveBeenCalledTimes(1);
    expect(result.current.isMutating).toBe(true);

    const updatedGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [...(BASE_GRAPH.people ?? []), CAROL],
      unions: BASE_GRAPH.unions,
    };

    await act(async () => {
      resolveCreate(
        makeMutationResponse(updatedGraph, { createdPersonId: CAROL_ID }, 2, true),
      );
      await Promise.all([firstPromise, secondPromise]);
    });

    expect(mockClient.createPerson).toHaveBeenCalledTimes(1);
    expect(result.current.isMutating).toBe(false);
    expect(result.current.selectedPersonId).toBe(CAROL_ID);

    // Mutex releases cleanly for subsequent mutations
    vi.mocked(mockClient.createPerson).mockResolvedValueOnce(
      makeMutationResponse(updatedGraph, { createdPersonId: CAROL_ID }, 3, true),
    );
    await act(async () => {
      await result.current.createPerson({
        displayName: "Next Click",
        gender: "female",
        isPlaceholder: false,
      });
    });
    expect(mockClient.createPerson).toHaveBeenCalledTimes(2);
  });

  it("guards Demo Mode UI state against late resolution or rejection of in-flight Personal Mode mutations", async () => {
    // 1. Late resolution after switching to Demo Mode
    let resolveCreate!: (value: GraphMutationResponse) => void;
    const pendingCreate = new Promise<GraphMutationResponse>((resolve) => {
      resolveCreate = resolve;
    });

    const mockClient = createMockApiClient(BASE_GRAPH);
    vi.mocked(mockClient.createPerson).mockReturnValueOnce(pendingCreate);

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    let createPromise!: Promise<void>;
    act(() => {
      result.current.startCreatePerson();
      createPromise = result.current.createPerson({
        displayName: "Carol",
        gender: "female",
        isPlaceholder: false,
      });
    });

    act(() => {
      result.current.enterDemoMode("simple");
    });
    expect(result.current.isDemoMode).toBe(true);

    const graphAfterCreate: FamilyGraph = {
      schemaVersion: 1,
      people: [...(BASE_GRAPH.people ?? []), CAROL],
      unions: BASE_GRAPH.unions,
    };

    await act(async () => {
      resolveCreate(
        makeMutationResponse(graphAfterCreate, { createdPersonId: CAROL_ID }, 2, true),
      );
      await createPromise;
    });

    expect(result.current.isDemoMode).toBe(true);
    expect(result.current.graph).toEqual(SIMPLE_DEMO_GRAPH);
    expect(result.current.selectedPersonId).toBeNull();
    expect(result.current.focusRequest).toBeNull();
    expect(result.current.errorMessage).toBeNull();
    expect(result.current.isCreatingPerson).toBe(false);
    expect(result.current.isMutating).toBe(false);

    // Exiting Demo Mode shows Personal Mode stayed in sync with the completed mutation
    act(() => {
      result.current.exitDemoMode();
    });
    expect(result.current.graph).toEqual(graphAfterCreate);

    // 2. Late rejection after switching to Demo Mode does not leak errorMessage
    let rejectCreate!: (reason?: unknown) => void;
    const failingCreate = new Promise<GraphMutationResponse>((_, reject) => {
      rejectCreate = reject;
    });
    vi.mocked(mockClient.createPerson).mockReturnValueOnce(failingCreate);

    let failedPromise!: Promise<void>;
    act(() => {
      failedPromise = result.current.createPerson({
        displayName: "Failing Person",
        gender: "male",
        isPlaceholder: false,
      });
    });

    act(() => {
      result.current.enterDemoMode("simple");
    });

    await act(async () => {
      rejectCreate(
        new ApiClientError("Server validation failed.", {
          status: 422,
          code: "ERR_VALIDATION_FAILED",
        }),
      );
      await failedPromise;
    });

    expect(result.current.isDemoMode).toBe(true);
    expect(result.current.errorMessage).toBeNull();
    expect(result.current.selectedPersonId).toBeNull();
    expect(result.current.focusRequest).toBeNull();
    expect(result.current.isMutating).toBe(false);

    // 3. Multi-step rollback still undoes orphaned personal person if mode switches mid-flight
    act(() => {
      result.current.exitDemoMode();
    });
    let rejectUnion!: (reason?: unknown) => void;
    const pendingUnion = new Promise<GraphMutationResponse>((_, reject) => {
      rejectUnion = reject;
    });
    const orphanId = "99999999-9999-4999-8999-999999999999";
    vi.mocked(mockClient.createPerson).mockResolvedValueOnce(
      makeMutationResponse(graphAfterCreate, { createdPersonId: orphanId }, 3, true),
    );
    vi.mocked(mockClient.createUnion).mockReturnValueOnce(pendingUnion);
    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(graphAfterCreate, {}, 2, true),
    );

    let spousePromise!: Promise<void>;
    act(() => {
      spousePromise = result.current.addSpouse({
        anchorPersonId: ALICE_ID,
        partner: { displayName: "Orphan Spouse", gender: "male", isPlaceholder: false },
        unionType: "marriage",
        unionStatus: "active",
      });
    });

    await waitFor(() => expect(mockClient.createUnion).toHaveBeenCalledTimes(1));

    act(() => {
      result.current.enterDemoMode("simple");
    });

    await act(async () => {
      rejectUnion(
        new ApiClientError("Union creation failed.", {
          status: 422,
          code: "ERR_VALIDATION_FAILED",
        }),
      );
      await spousePromise;
    });

    expect(mockClient.undoGraph).toHaveBeenCalledTimes(1);
    expect(result.current.isDemoMode).toBe(true);
    expect(result.current.errorMessage).toBeNull();
    expect(result.current.selectedPersonId).toBeNull();
  });

  it("fetches kinship labels for anchor, re-fetches on languagePack toggle, and resets cleanly on delete/merge/import without calling getKinshipFrom", async () => {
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

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.setAnchorPerson(ALICE_ID);
    });

    await waitFor(() => {
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]?.primaryLabel).toBe(
        "Husband",
      );
    });
    expect(mockClient.getKinshipFrom).toHaveBeenCalledWith(ALICE_ID, "en-generic");

    act(() => {
      result.current.toggleLanguagePack();
    });

    await waitFor(() => {
      expect(result.current.languagePack).toBe("ta-IN");
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]?.primaryLabel).toBe(
        "Kanavar / கணவர்",
      );
    });
    expect(mockClient.getKinshipFrom).toHaveBeenCalledWith(ALICE_ID, "ta-IN");
    expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(2);

    // Deleting the anchored person immediately clears anchor and labels WITHOUT calling getKinshipFrom
    vi.mocked(mockClient.getPersonDeleteImpact).mockResolvedValueOnce({
      personId: ALICE_ID,
      partnerUnionCount: 1,
      childUnionCount: 0,
      wouldPruneUnionIds: [UNION_AB_ID],
    });
    vi.mocked(mockClient.deletePerson).mockResolvedValueOnce(
      makeMutationResponse({ schemaVersion: 1, people: [BOB], unions: [] }, {
        deletedPersonIds: [ALICE_ID],
      }, 2, true),
    );

    await act(async () => {
      await result.current.requestDeletePerson(ALICE_ID);
    });
    await act(async () => {
      await result.current.confirmDelete();
    });

    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});
    expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(2);
  });

  it("handles getKinshipFrom errors (404 clears anchor, non-404 surfaces error) and sequence guards stale responses", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);

    let resolveFirst!: (value: KinshipFromResponse) => void;
    const firstPending = new Promise<KinshipFromResponse>((resolve) => {
      resolveFirst = resolve;
    });

    vi.mocked(mockClient.getKinshipFrom)
      .mockReturnValueOnce(firstPending)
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

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.setAnchorPerson(ALICE_ID);
    });
    await waitFor(() => expect(result.current.isKinshipLoading).toBe(true));

    // Toggle language pack before first response settles
    act(() => {
      result.current.setLanguagePack("ta-IN");
    });

    await waitFor(() => {
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]?.primaryLabel).toBe(
        "Kanavar / கணவர்",
      );
    });

    // Late resolution of first request must not overwrite ta-IN labels
    await act(async () => {
      resolveFirst({
        egoId: ALICE_ID,
        pack: "en-generic",
        labels: {
          [BOB_ID]: {
            primaryLabel: "Stale Husband",
            romanized: null,
            tamilScript: null,
            englishGloss: "Husband",
            hopCount: 1,
            isConsanguineal: false,
            fallbackApplied: false,
          },
        },
      });
    });
    expect(result.current.kinshipLabelsByPersonId[BOB_ID]?.primaryLabel).toBe(
      "Kanavar / கணவர்",
    );

    // Non-404 error clears stale labels and surfaces errorMessage while keeping anchor
    vi.mocked(mockClient.getKinshipFrom).mockRejectedValueOnce(
      new ApiClientError("Kinship solver temporarily failed.", {
        status: 500,
        code: "ERR_INTERNAL_ERROR",
      }),
    );
    act(() => {
      result.current.setLanguagePack("en-generic");
    });
    await waitFor(() => {
      expect(result.current.errorMessage).toBe("Kinship solver temporarily failed.");
    });
    expect(result.current.kinshipLabelsByPersonId).toEqual({});
    expect(result.current.isKinshipLoading).toBe(false);
    expect(result.current.anchorPersonId).toBe(ALICE_ID);

    // 404 ERR_NOT_FOUND clears anchorPersonId as well
    vi.mocked(mockClient.getKinshipFrom).mockRejectedValueOnce(
      new ApiClientError("Person not found.", {
        status: 404,
        code: "ERR_NOT_FOUND",
      }),
    );
    act(() => {
      result.current.setLanguagePack("ta-IN");
    });
    await waitFor(() => {
      expect(result.current.anchorPersonId).toBeNull();
    });
    expect(result.current.kinshipLabelsByPersonId).toEqual({});
  });

  it("supports synchronous offline Anchor kinship and Relationship Finder in Demo Mode, resets anchor across mode/preset switches, and makes zero kinship API calls", async () => {
    const DEMO_MURUGAN_ID = "c24e20f7-50fd-4cfc-acd3-2cd6fab23196";
    const DEMO_MEENAKSHI_ID = "d9ed4d1c-4e13-43a9-b013-c7b8c8410fd3";
    const DEMO_SENTHIL_ID = "1897fbd0-3d34-4903-a3f8-7744328ada71";

    const mockClient = createMockApiClient(BASE_GRAPH);
    vi.mocked(mockClient.getKinshipFrom).mockResolvedValueOnce({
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
    });

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.setAnchorPerson(ALICE_ID);
      result.current.openRelationshipFinder();
    });
    await waitFor(() => {
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]?.primaryLabel).toBe(
        "Husband",
      );
    });
    expect(result.current.isRelationshipFinderOpen).toBe(true);

    // Entering Demo Mode resets Personal Mode anchor, labels, and Relationship Finder
    act(() => {
      result.current.enterDemoMode("tamil");
    });
    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});
    expect(result.current.isRelationshipFinderOpen).toBe(false);

    // Setting an anchor and toggling language pack in Demo Mode computes labels synchronously with zero backend calls
    act(() => {
      result.current.setAnchorPerson(DEMO_MURUGAN_ID);
      result.current.openRelationshipFinder();
    });
    expect(result.current.anchorPersonId).toBe(DEMO_MURUGAN_ID);
    expect(result.current.isRelationshipFinderOpen).toBe(true);
    expect(
      result.current.kinshipLabelsByPersonId[DEMO_MEENAKSHI_ID]?.primaryLabel,
    ).toBe("Wife");
    expect(
      result.current.kinshipLabelsByPersonId[DEMO_SENTHIL_ID]?.primaryLabel,
    ).toBe("Cross-Nephew");

    act(() => {
      result.current.toggleLanguagePack();
    });
    expect(result.current.languagePack).toBe("ta-IN");
    expect(
      result.current.kinshipLabelsByPersonId[DEMO_MEENAKSHI_ID]?.primaryLabel,
    ).toBe("Manaivi / மனைவி");
    expect(
      result.current.kinshipLabelsByPersonId[DEMO_SENTHIL_ID]?.primaryLabel,
    ).toBe("Marumagan / மருமகன்");

    // Switching demo preset resets anchorPersonId and labels so IDs never leak across presets
    act(() => {
      result.current.selectDemoPreset("simple");
    });
    expect(result.current.demoPresetId).toBe("simple");
    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});
    expect(result.current.isRelationshipFinderOpen).toBe(false);

    // Non-existent ID for active preset is ignored cleanly
    act(() => {
      result.current.setAnchorPerson(ALICE_ID);
    });
    expect(result.current.anchorPersonId).toBeNull();

    // Exiting Demo Mode resets demo anchor & finder cleanly
    act(() => {
      result.current.setAnchorPerson("3cf2eb5e-b258-4b2e-979b-0a8f786b6271");
      result.current.openRelationshipFinder();
    });
    expect(result.current.anchorPersonId).toBe(
      "3cf2eb5e-b258-4b2e-979b-0a8f786b6271",
    );

    act(() => {
      result.current.exitDemoMode();
    });
    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});
    expect(result.current.isRelationshipFinderOpen).toBe(false);
    expect(mockClient.getKinshipFrom).toHaveBeenCalledTimes(1);
    expect(mockClient.getKinshipBetween).not.toHaveBeenCalled();
  });

  it("clears anchorPersonId and kinshipLabelsByPersonId synchronously on every render commit when anchor disappears via delete, merge, undo, or import", async () => {
    const graphWithCarol: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, CAROL],
      unions: BASE_GRAPH.unions,
    };
    const mockClient = createMockApiClient(graphWithCarol);
    vi.mocked(mockClient.getKinshipFrom).mockResolvedValue({
      egoId: CAROL_ID,
      pack: "en-generic",
      labels: {
        [BOB_ID]: {
          primaryLabel: "Relative",
          romanized: null,
          tamilScript: null,
          englishGloss: "Relative",
          hopCount: 2,
          isConsanguineal: true,
          fallbackApplied: true,
        },
      },
    });

    const renderedCommits: Array<{
      anchorPersonId: string | null;
      labelCount: number;
      hasAnchorInGraph: boolean;
    }> = [];

    const { result } = renderHook(() => {
      const ws = useWorkspace(mockClient);
      renderedCommits.push({
        anchorPersonId: ws.anchorPersonId,
        labelCount: Object.keys(ws.kinshipLabelsByPersonId).length,
        hasAnchorInGraph:
          ws.anchorPersonId === null ||
          (ws.graph.people ?? []).some((p) => p.id === ws.anchorPersonId),
      });
      return ws;
    });
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    // 1. Anchor on Carol, then merge Carol -> Alice (removes Carol)
    act(() => {
      result.current.setAnchorPerson(CAROL_ID);
    });
    await waitFor(() => {
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]).toBeDefined();
    });

    vi.mocked(mockClient.mergePeople).mockResolvedValueOnce(
      makeMutationResponse(
        BASE_GRAPH,
        { deletedPersonIds: [CAROL_ID], updatedPersonIds: [ALICE_ID] },
        2,
        true,
      ),
    );
    await act(async () => {
      await result.current.confirmMerge({
        sourceId: CAROL_ID,
        targetId: ALICE_ID,
      });
    });
    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});

    // 2. Anchor on Alice, then undo back to graph without Alice
    act(() => {
      result.current.setAnchorPerson(ALICE_ID);
    });
    await waitFor(() => {
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]).toBeDefined();
    });
    vi.mocked(mockClient.undoGraph).mockResolvedValueOnce(
      makeMutationResponse(
        { schemaVersion: 1, people: [BOB], unions: [] },
        {},
        1,
        false,
      ),
    );
    await act(async () => {
      await result.current.undoGraph();
    });
    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});

    // 3. Anchor on Bob, then import SIMPLE_DEMO_GRAPH (does not contain Bob)
    act(() => {
      result.current.setAnchorPerson(BOB_ID);
    });
    await waitFor(() => {
      expect(result.current.kinshipLabelsByPersonId[BOB_ID]).toBeDefined();
    });
    vi.mocked(mockClient.importGraph).mockResolvedValueOnce(
      makeMutationResponse(SIMPLE_DEMO_GRAPH, {}, 3, true),
    );
    await act(async () => {
      await result.current.importPersonalJson(SIMPLE_DEMO_GRAPH);
    });
    expect(result.current.anchorPersonId).toBeNull();
    expect(result.current.kinshipLabelsByPersonId).toEqual({});

    // Every single commit must maintain both invariants with zero 1-frame stale flash
    for (const commit of renderedCommits) {
      expect(commit.hasAnchorInGraph).toBe(true);
      if (commit.anchorPersonId === null) {
        expect(commit.labelCount).toBe(0);
      }
    }
  });

  it("manages Note Import modal state, applyIngestion success/error, and Demo Mode isolation", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.openNoteImportModal();
    });
    expect(result.current.isNoteImportOpen).toBe(true);

    // Demo Mode closes Note Import modal and blocks re-opening or applyIngestion
    act(() => {
      result.current.enterDemoMode("simple");
    });
    expect(result.current.isNoteImportOpen).toBe(false);

    act(() => {
      result.current.openNoteImportModal();
    });
    expect(result.current.isNoteImportOpen).toBe(false);

    await act(async () => {
      await result.current.applyIngestion({
        baseSnapshotId: 1,
        extraction: { people: [], claims: [], ambiguityNotes: [] },
        resolutions: {},
      });
    });
    expect(mockClient.applyIngestion).not.toHaveBeenCalled();

    // Exit Demo Mode and verify applyIngestion error rethrows while keeping modal open
    act(() => {
      result.current.exitDemoMode();
      result.current.openNoteImportModal();
    });
    expect(result.current.isNoteImportOpen).toBe(true);

    vi.mocked(mockClient.applyIngestion).mockRejectedValueOnce(
      new ApiClientError("Tree changed while reviewing proposal; please re-extract.", {
        status: 409,
        code: "ERR_STALE_SNAPSHOT",
      }),
    );

    let caughtError: unknown;
    await act(async () => {
      try {
        await result.current.applyIngestion({
          baseSnapshotId: 1,
          extraction: { people: [], claims: [], ambiguityNotes: [] },
          resolutions: {},
        });
      } catch (err) {
        caughtError = err;
      }
    });
    expect(caughtError).toBeInstanceOf(ApiClientError);
    expect(result.current.isNoteImportOpen).toBe(true);

    // Valid applyIngestion updates graph, closes modal, and surfaces 1-click Undo notice
    const updatedGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [...(BASE_GRAPH.people ?? []), CAROL],
      unions: BASE_GRAPH.unions,
    };
    vi.mocked(mockClient.applyIngestion).mockResolvedValueOnce(
      makeMutationResponse(updatedGraph, { updatedPersonIds: [CAROL_ID] }, 2, true),
    );
    await act(async () => {
      await result.current.applyIngestion({
        baseSnapshotId: 1,
        extraction: { people: [], claims: [], ambiguityNotes: [] },
        resolutions: {},
      });
    });
    expect(result.current.isNoteImportOpen).toBe(false);
    expect(result.current.graph).toEqual(updatedGraph);
    expect(result.current.canUndo).toBe(true);
    expect(result.current.noticeMessage).toMatch(/1-click Undo/i);
  });

  it("auto-sets Canvas Anchor after applyIngestion only when unset", async () => {
    const mockClient = createMockApiClient(BASE_GRAPH);
    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.anchorPersonId).toBeNull();

    const graphWithCarol: FamilyGraph = {
      schemaVersion: 1,
      people: [...(BASE_GRAPH.people ?? []), CAROL],
      unions: BASE_GRAPH.unions,
    };
    vi.mocked(mockClient.applyIngestion)
      .mockResolvedValueOnce(
        makeMutationResponse(graphWithCarol, { updatedPersonIds: [CAROL_ID] }, 2, true),
      )
      .mockResolvedValueOnce(
        makeMutationResponse(graphWithCarol, { updatedPersonIds: [CAROL_ID] }, 3, true),
      );

    // 1. Canvas Anchor unset -> applyIngestion with anchorPersonId=ALICE_ID auto-sets Alice
    await act(async () => {
      await result.current.applyIngestion({
        baseSnapshotId: 1,
        extraction: { people: [], claims: [], ambiguityNotes: [] },
        resolutions: { anchorPersonId: ALICE_ID },
      });
    });
    expect(result.current.anchorPersonId).toBe(ALICE_ID);
    await waitFor(() => {
      expect(mockClient.getKinshipFrom).toHaveBeenCalledWith(ALICE_ID, "en-generic");
    });

    // 2. Canvas Anchor already set to Carol -> applyIngestion with BOB_ID keeps Carol
    act(() => {
      result.current.setAnchorPerson(CAROL_ID);
    });
    expect(result.current.anchorPersonId).toBe(CAROL_ID);

    await act(async () => {
      await result.current.applyIngestion({
        baseSnapshotId: 2,
        extraction: { people: [], claims: [], ambiguityNotes: [] },
        resolutions: { anchorPersonId: BOB_ID },
      });
    });
    expect(result.current.anchorPersonId).toBe(CAROL_ID);
  });

  it("polls AI warm-up status only in Personal Mode, stops when ready, swallows errors silently, and never polls in Demo Mode", async () => {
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

      const { result } = renderHook(() => useWorkspace(mockClient));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });

      expect(result.current.isAiWarmingUp).toBe(true);
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(1);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(1500);
      });
      expect(result.current.isAiWarmingUp).toBe(true);
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(2);

      await act(async () => {
        await vi.advanceTimersByTimeAsync(1500);
      });
      expect(result.current.isAiWarmingUp).toBe(false);
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(3);

      // No more polling once ready
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4500);
      });
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(3);

      // Enter Demo Mode -> zero calls while in Demo Mode
      vi.mocked(mockClient.getIngestionStatus).mockClear();
      act(() => {
        result.current.enterDemoMode("simple");
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4500);
      });
      expect(mockClient.getIngestionStatus).not.toHaveBeenCalled();
      expect(result.current.isAiWarmingUp).toBe(false);

      // Exit Demo Mode -> resumes best-effort probe; if warming up and then entering Demo Mode, clears immediately
      vi.mocked(mockClient.getIngestionStatus).mockResolvedValueOnce({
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
      });
      act(() => {
        result.current.exitDemoMode();
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(result.current.isAiWarmingUp).toBe(true);
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(1);

      act(() => {
        result.current.enterDemoMode("tamil");
      });
      expect(result.current.isAiWarmingUp).toBe(false);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4500);
      });
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(1);

      // Background probe failure is swallowed silently without setting errorMessage
      vi.mocked(mockClient.getIngestionStatus).mockRejectedValueOnce(
        new ApiClientError("Offline", {
          status: 0,
          code: "ERR_NETWORK",
        }),
      );
      act(() => {
        result.current.exitDemoMode();
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(result.current.isAiWarmingUp).toBe(false);
      expect(result.current.errorMessage).toBeNull();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4500);
      });
      expect(mockClient.getIngestionStatus).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("manages collapsible inspector state, auto-expands on selection/create/focus, and clears selectedUnionId when updateUnion prunes a solo union", async () => {
    const soloUnionId = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee";
    const childId = "99999999-9999-4999-8999-999999999999";
    const graphWithSolo: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, makePerson(childId, "Child")],
      unions: [
        makeUnion(UNION_AB_ID, [ALICE_ID, BOB_ID], []),
        makeUnion(soloUnionId, [ALICE_ID], [childId]),
      ],
    };
    const prunedGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [ALICE, BOB, makePerson(childId, "Child")],
      unions: [makeUnion(UNION_AB_ID, [ALICE_ID, BOB_ID], [])],
    };
    const mockClient = createMockApiClient(graphWithSolo);
    vi.mocked(mockClient.updateUnion).mockResolvedValueOnce(
      makeMutationResponse(prunedGraph, { prunedUnionIds: [soloUnionId] }, 2, true),
    );

    const { result } = renderHook(() => useWorkspace(mockClient));
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.isInspectorCollapsed).toBe(false);

    act(() => result.current.collapseInspector());
    expect(result.current.isInspectorCollapsed).toBe(true);

    act(() => result.current.toggleInspector());
    expect(result.current.isInspectorCollapsed).toBe(false);

    act(() => result.current.collapseInspector());
    act(() => result.current.selectPerson(ALICE_ID));
    expect(result.current.isInspectorCollapsed).toBe(false);

    act(() => result.current.collapseInspector());
    act(() => result.current.selectUnion(soloUnionId));
    expect(result.current.isInspectorCollapsed).toBe(false);

    act(() => result.current.collapseInspector());
    act(() => result.current.startCreatePerson());
    expect(result.current.isInspectorCollapsed).toBe(false);

    act(() => result.current.collapseInspector());
    act(() => result.current.focusEntity(PRUNED_UNION_ID));
    // Non-existent entity should NOT auto-expand
    expect(result.current.isInspectorCollapsed).toBe(true);

    act(() => result.current.focusEntity(BOB_ID));
    expect(result.current.isInspectorCollapsed).toBe(false);

    // Pruning a solo union via updateUnion clears stale selectedUnionId
    act(() => result.current.selectUnion(soloUnionId));
    expect(result.current.selectedUnionId).toBe(soloUnionId);
    await act(async () => {
      await result.current.updateUnion(soloUnionId, { childIds: [] });
    });
    expect(result.current.selectedUnionId).toBeNull();
  });
});
