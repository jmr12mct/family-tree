import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  apiClient,
  type ApiClient,
  type ErrorDetail,
  type FamilyGraph,
  type GraphMutationResponse,
  type GraphStateResponse,
  type MergePeopleRequest,
  type Person,
  type PersonCreate,
  type PersonUpdate,
  type UnionUpdate,
  type WarningItem,
} from "../api/client";
import type { FocusRequest } from "../components/canvas";
import type {
  AddChildParams,
  AddParentsParams,
  AddSiblingParams,
  AddSpouseParams,
} from "../components/inspector";
import type { DeleteTarget } from "../components/modals";
import { DEMO_PRESETS, type DemoPresetId } from "../demo";
import {
  EMPTY_GRAPH,
  entityExistsInGraph,
  extractApiErrorDetails,
  findPersonInGraph,
  findUnionInGraph,
  formatApiErrorMessage,
  toPersonCreatePayload,
  triggerJsonDownload,
} from "./workspaceHelpers";

export type WorkspaceMode = "personal" | "demo";

interface PersonalWorkspaceData {
  snapshotId: number | null;
  canUndo: boolean;
  graph: FamilyGraph;
  warnings: WarningItem[];
}

export interface WorkspaceState {
  mode: WorkspaceMode;
  isDemoMode: boolean;
  demoPresetId: DemoPresetId;
  snapshotId: number | null;
  canUndo: boolean;
  graph: FamilyGraph;
  warnings: WarningItem[];
  highlightedEntityIds: string[];
  isLoading: boolean;
  isMutating: boolean;
  errorMessage: string | null;
  noticeMessage: string | null;
  selectedPersonId: string | null;
  selectedUnionId: string | null;
  isCreatingPerson: boolean;
  focusRequest: FocusRequest | null;
  mergeSourcePerson: Person | null;
  isMergeModalOpen: boolean;
  mergeError: string | null;
  deleteTarget: DeleteTarget | null;
  isImportOpen: boolean;
  importError: string | null;
  importErrorDetails: ErrorDetail[];
}

export interface WorkspaceActions {
  refreshPersonalGraph: () => Promise<void>;
  dismissError: () => void;
  dismissNotice: () => void;
  selectPerson: (personId: string) => void;
  selectUnion: (unionId: string) => void;
  clearSelection: () => void;
  startCreatePerson: () => void;
  cancelCreatePerson: () => void;
  focusEntity: (entityId: string) => void;
  createPerson: (payload: PersonCreate) => Promise<void>;
  updatePerson: (personId: string, payload: PersonUpdate) => Promise<void>;
  updateUnion: (unionId: string, payload: UnionUpdate) => Promise<void>;
  addSpouse: (params: AddSpouseParams) => Promise<void>;
  addChild: (params: AddChildParams) => Promise<void>;
  addParents: (params: AddParentsParams) => Promise<void>;
  addSibling: (params: AddSiblingParams) => Promise<void>;
  openMergeModal: (sourcePersonId: string) => void;
  closeMergeModal: () => void;
  confirmMerge: (request: MergePeopleRequest) => Promise<void>;
  requestDeletePerson: (personId: string) => Promise<void>;
  requestDeleteUnion: (unionId: string) => Promise<void>;
  cancelDelete: () => void;
  confirmDelete: () => Promise<void>;
  undoGraph: () => Promise<void>;
  exportPersonalJson: () => Promise<void>;
  openImportModal: () => void;
  closeImportModal: () => void;
  importPersonalJson: (rawGraph: unknown) => Promise<void>;
  enterDemoMode: (presetId?: DemoPresetId) => void;
  exitDemoMode: () => void;
  toggleDemoMode: () => void;
  selectDemoPreset: (presetId: DemoPresetId) => void;
  downloadDemoSampleJson: () => void;
}

export type UseWorkspaceReturn = WorkspaceState & WorkspaceActions;

export function useWorkspace(client: ApiClient = apiClient): UseWorkspaceReturn {
  const [mode, setMode] = useState<WorkspaceMode>("personal");
  const [demoPresetId, setDemoPresetId] = useState<DemoPresetId>("tamil");
  const [personalData, setPersonalData] = useState<PersonalWorkspaceData>({
    snapshotId: null,
    canUndo: false,
    graph: EMPTY_GRAPH,
    warnings: [],
  });

  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isMutating, setIsMutating] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [noticeMessage, setNoticeMessage] = useState<string | null>(null);

  const [selectedPersonId, setSelectedPersonId] = useState<string | null>(null);
  const [selectedUnionId, setSelectedUnionId] = useState<string | null>(null);
  const [isCreatingPerson, setIsCreatingPerson] = useState<boolean>(false);
  const [focusRequest, setFocusRequest] = useState<FocusRequest | null>(null);
  const focusNonceRef = useRef<number>(0);

  const [mergeSourcePersonId, setMergeSourcePersonId] = useState<string | null>(
    null,
  );
  const [mergeError, setMergeError] = useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);
  const deleteImpactSeqRef = useRef<number>(0);

  const [isImportOpen, setIsImportOpen] = useState<boolean>(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [importErrorDetails, setImportErrorDetails] = useState<ErrorDetail[]>(
    [],
  );

  const isDemoMode = mode === "demo";

  const activeGraph = useMemo(
    () =>
      isDemoMode ? DEMO_PRESETS[demoPresetId].graph : personalData.graph,
    [isDemoMode, demoPresetId, personalData.graph],
  );

  const warnings = useMemo(
    () => (isDemoMode ? [] : personalData.warnings),
    [isDemoMode, personalData.warnings],
  );

  const canUndo = isDemoMode ? false : personalData.canUndo;
  const snapshotId = isDemoMode ? null : personalData.snapshotId;

  const highlightedEntityIds = useMemo(() => {
    const ids = new Set<string>();
    for (const warning of warnings) {
      for (const entityId of warning.entityIds ?? []) {
        if (entityExistsInGraph(activeGraph, entityId)) {
          ids.add(entityId);
        }
      }
    }
    return Array.from(ids);
  }, [warnings, activeGraph]);

  const applyPersonalResponse = useCallback(
    (response: GraphStateResponse | GraphMutationResponse) => {
      setPersonalData({
        snapshotId: response.snapshotId,
        canUndo: response.canUndo,
        graph: response.graph,
        warnings: response.warnings ?? [],
      });
    },
    [],
  );

  const reconcileSelectionWithGraph = useCallback(
    (nextGraph: FamilyGraph, clearAll = false) => {
      setIsCreatingPerson(false);
      if (clearAll) {
        setSelectedPersonId(null);
        setSelectedUnionId(null);
        return;
      }
      setSelectedPersonId((prev) =>
        findPersonInGraph(nextGraph, prev) ? prev : null,
      );
      setSelectedUnionId((prev) =>
        findUnionInGraph(nextGraph, prev) ? prev : null,
      );
    },
    [],
  );

  const closeAllModals = useCallback(() => {
    deleteImpactSeqRef.current += 1;
    setMergeSourcePersonId(null);
    setMergeError(null);
    setDeleteTarget(null);
    setIsImportOpen(false);
    setImportError(null);
    setImportErrorDetails([]);
  }, []);

  const refreshPersonalGraph = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const response = await client.getGraph();
      applyPersonalResponse(response);
    } catch (error) {
      setErrorMessage(
        formatApiErrorMessage(error, "Could not load your personal family tree."),
      );
    } finally {
      setIsLoading(false);
    }
  }, [client, applyPersonalResponse]);

  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    client
      .getGraph()
      .then((response) => {
        if (!cancelled) {
          applyPersonalResponse(response);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setErrorMessage(
            formatApiErrorMessage(
              error,
              "Could not load your personal family tree.",
            ),
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [client, applyPersonalResponse]);

  const rollbackCreatedPeople = useCallback(
    async (createdCount: number) => {
      if (createdCount <= 0) {
        return;
      }
      let latestUndoResponse: GraphMutationResponse | null = null;
      try {
        for (let i = 0; i < createdCount; i += 1) {
          latestUndoResponse = await client.undoGraph();
        }
        if (latestUndoResponse) {
          applyPersonalResponse(latestUndoResponse);
          reconcileSelectionWithGraph(latestUndoResponse.graph);
        }
      } catch {
        try {
          const refreshed = await client.getGraph();
          applyPersonalResponse(refreshed);
          reconcileSelectionWithGraph(refreshed.graph);
        } catch {
          // Preserve original action error message for the caller.
        }
      }
    },
    [client, applyPersonalResponse, reconcileSelectionWithGraph],
  );

  const dismissError = useCallback(() => {
    setErrorMessage(null);
  }, []);

  const dismissNotice = useCallback(() => {
    setNoticeMessage(null);
  }, []);

  const selectPerson = useCallback((personId: string) => {
    setSelectedPersonId(personId);
    setSelectedUnionId(null);
    setIsCreatingPerson(false);
  }, []);

  const selectUnion = useCallback((unionId: string) => {
    setSelectedUnionId(unionId);
    setSelectedPersonId(null);
    setIsCreatingPerson(false);
  }, []);

  const clearSelection = useCallback(() => {
    setSelectedPersonId(null);
    setSelectedUnionId(null);
    setIsCreatingPerson(false);
  }, []);

  const startCreatePerson = useCallback(() => {
    if (isDemoMode) {
      return;
    }
    setErrorMessage(null);
    setNoticeMessage(null);
    setIsCreatingPerson(true);
    setSelectedPersonId(null);
    setSelectedUnionId(null);
  }, [isDemoMode]);

  const cancelCreatePerson = useCallback(() => {
    setIsCreatingPerson(false);
  }, []);

  const focusEntity = useCallback(
    (entityId: string) => {
      const person = findPersonInGraph(activeGraph, entityId);
      if (person) {
        setSelectedPersonId(person.id);
        setSelectedUnionId(null);
        setIsCreatingPerson(false);
        setNoticeMessage(null);
        focusNonceRef.current += 1;
        setFocusRequest({ entityId: person.id, nonce: focusNonceRef.current });
        return;
      }

      const union = findUnionInGraph(activeGraph, entityId);
      if (union) {
        setSelectedUnionId(union.id);
        setSelectedPersonId(null);
        setIsCreatingPerson(false);
        setNoticeMessage(null);
        focusNonceRef.current += 1;
        setFocusRequest({ entityId: union.id, nonce: focusNonceRef.current });
        return;
      }

      setNoticeMessage(
        "That union was automatically pruned because it no longer had two partners or any children.",
      );
    },
    [activeGraph],
  );

  const createPerson = useCallback(
    async (payload: PersonCreate) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.createPerson(payload);
        applyPersonalResponse(response);
        setIsCreatingPerson(false);
        const createdId = response.affected.createdPersonId ?? null;
        if (createdId && findPersonInGraph(response.graph, createdId)) {
          setSelectedPersonId(createdId);
          setSelectedUnionId(null);
          focusNonceRef.current += 1;
          setFocusRequest({ entityId: createdId, nonce: focusNonceRef.current });
        }
      } catch (error) {
        setErrorMessage(
          formatApiErrorMessage(error, "Could not create person."),
        );
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse],
  );

  const updatePerson = useCallback(
    async (personId: string, payload: PersonUpdate) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.updatePerson(personId, payload);
        applyPersonalResponse(response);
      } catch (error) {
        setErrorMessage(
          formatApiErrorMessage(error, "Could not save person changes."),
        );
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse],
  );

  const updateUnion = useCallback(
    async (unionId: string, payload: UnionUpdate) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.updateUnion(unionId, payload);
        applyPersonalResponse(response);
      } catch (error) {
        setErrorMessage(
          formatApiErrorMessage(error, "Could not save union changes."),
        );
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse],
  );

  const addSpouse = useCallback(
    async (params: AddSpouseParams) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      let createdPersonCount = 0;

      try {
        if (params.existingPartnerId) {
          const response = await client.createUnion({
            partnerIds: [params.anchorPersonId, params.existingPartnerId],
            childIds: [],
            birthOrderKnown: false,
            unionType: params.unionType,
            unionStatus: params.unionStatus,
          });
          applyPersonalResponse(response);
          return;
        }

        const partnerRes = await client.createPerson(
          toPersonCreatePayload(params.partner),
        );
        createdPersonCount = 1;
        const newPartnerId = partnerRes.affected.createdPersonId;
        if (!newPartnerId) {
          throw new Error("Missing created partner ID.");
        }

        const unionRes = await client.createUnion({
          partnerIds: [params.anchorPersonId, newPartnerId],
          childIds: [],
          birthOrderKnown: false,
          unionType: params.unionType,
          unionStatus: params.unionStatus,
        });
        applyPersonalResponse(unionRes);
      } catch (error) {
        if (createdPersonCount > 0) {
          await rollbackCreatedPeople(createdPersonCount);
        }
        setErrorMessage(
          formatApiErrorMessage(error, "Could not add spouse or partner."),
        );
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse, rollbackCreatedPeople],
  );

  const addChild = useCallback(
    async (params: AddChildParams) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      let createdPersonCount = 0;

      try {
        const childRes = await client.createPerson(
          toPersonCreatePayload(params.child),
        );
        createdPersonCount = 1;
        const newChildId = childRes.affected.createdPersonId;
        if (!newChildId) {
          throw new Error("Missing created child ID.");
        }

        if (params.targetUnionId) {
          const existingUnion = findUnionInGraph(
            childRes.graph,
            params.targetUnionId,
          );
          const existingChildren = existingUnion?.childIds ?? [];
          const unionRes = await client.updateUnion(params.targetUnionId, {
            childIds: [...existingChildren, newChildId],
          });
          applyPersonalResponse(unionRes);
        } else {
          const unionRes = await client.createUnion({
            partnerIds: [params.anchorPersonId],
            childIds: [newChildId],
            birthOrderKnown: false,
            unionType: "unknown",
            unionStatus: "unknown",
          });
          applyPersonalResponse(unionRes);
        }
      } catch (error) {
        if (createdPersonCount > 0) {
          await rollbackCreatedPeople(createdPersonCount);
        }
        setErrorMessage(formatApiErrorMessage(error, "Could not add child."));
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse, rollbackCreatedPeople],
  );

  const addParents = useCallback(
    async (params: AddParentsParams) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      let createdPersonCount = 0;

      try {
        const partnerIds: string[] = [];
        const p1Res = await client.createPerson(
          toPersonCreatePayload(params.parentOne),
        );
        createdPersonCount = 1;
        if (!p1Res.affected.createdPersonId) {
          throw new Error("Missing created first parent ID.");
        }
        partnerIds.push(p1Res.affected.createdPersonId);

        if (params.parentTwo) {
          const p2Res = await client.createPerson(
            toPersonCreatePayload(params.parentTwo),
          );
          createdPersonCount = 2;
          if (!p2Res.affected.createdPersonId) {
            throw new Error("Missing created second parent ID.");
          }
          partnerIds.push(p2Res.affected.createdPersonId);
        }

        const unionRes = await client.createUnion({
          partnerIds,
          childIds: [params.childPersonId],
          birthOrderKnown: false,
          unionType: "unknown",
          unionStatus: "unknown",
        });
        applyPersonalResponse(unionRes);
      } catch (error) {
        if (createdPersonCount > 0) {
          await rollbackCreatedPeople(createdPersonCount);
        }
        setErrorMessage(formatApiErrorMessage(error, "Could not add parents."));
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse, rollbackCreatedPeople],
  );

  const addSibling = useCallback(
    async (params: AddSiblingParams) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      let createdPersonCount = 0;

      try {
        const parentUnion = (personalData.graph.unions ?? []).find((union) =>
          (union.childIds ?? []).includes(params.anchorPersonId),
        );

        if (parentUnion) {
          const siblingRes = await client.createPerson(
            toPersonCreatePayload(params.sibling),
          );
          createdPersonCount = 1;
          const newSiblingId = siblingRes.affected.createdPersonId;
          if (!newSiblingId) {
            throw new Error("Missing created sibling ID.");
          }
          const updatedChildren = [
            ...(parentUnion.childIds ?? []),
            newSiblingId,
          ];
          const unionRes = await client.updateUnion(parentUnion.id, {
            childIds: updatedChildren,
          });
          applyPersonalResponse(unionRes);
          return;
        }

        const placeholderRes = await client.createPerson({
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
        createdPersonCount = 1;
        const placeholderParentId = placeholderRes.affected.createdPersonId;
        if (!placeholderParentId) {
          throw new Error("Missing created placeholder parent ID.");
        }

        const siblingRes = await client.createPerson(
          toPersonCreatePayload(params.sibling),
        );
        createdPersonCount = 2;
        const newSiblingId = siblingRes.affected.createdPersonId;
        if (!newSiblingId) {
          throw new Error("Missing created sibling ID.");
        }

        const unionRes = await client.createUnion({
          partnerIds: [placeholderParentId],
          childIds: [params.anchorPersonId, newSiblingId],
          birthOrderKnown: false,
          unionType: "unknown",
          unionStatus: "unknown",
        });
        applyPersonalResponse(unionRes);
      } catch (error) {
        if (createdPersonCount > 0) {
          await rollbackCreatedPeople(createdPersonCount);
        }
        setErrorMessage(formatApiErrorMessage(error, "Could not add sibling."));
      } finally {
        setIsMutating(false);
      }
    },
    [
      isDemoMode,
      personalData.graph.unions,
      client,
      applyPersonalResponse,
      rollbackCreatedPeople,
    ],
  );

  const openMergeModal = useCallback(
    (sourcePersonId: string) => {
      if (isDemoMode) {
        return;
      }
      setMergeSourcePersonId(sourcePersonId);
      setMergeError(null);
    },
    [isDemoMode],
  );

  const closeMergeModal = useCallback(() => {
    setMergeSourcePersonId(null);
    setMergeError(null);
  }, []);

  const confirmMerge = useCallback(
    async (request: MergePeopleRequest) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setMergeError(null);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.mergePeople(request);
        applyPersonalResponse(response);
        setSelectedPersonId(request.targetId);
        setSelectedUnionId(null);
        setIsCreatingPerson(false);
        setMergeSourcePersonId(null);
        setMergeError(null);
      } catch (error) {
        setMergeError(
          formatApiErrorMessage(error, "Could not merge selected profiles."),
        );
      } finally {
        setIsMutating(false);
      }
    },
    [isDemoMode, client, applyPersonalResponse],
  );

  const requestDeletePerson = useCallback(
    async (personId: string) => {
      if (isDemoMode) {
        return;
      }
      const person = findPersonInGraph(personalData.graph, personId);
      if (!person) {
        return;
      }
      const requestSeq = deleteImpactSeqRef.current + 1;
      deleteImpactSeqRef.current = requestSeq;

      setDeleteTarget({
        kind: "person",
        person,
        impact: null,
        loading: true,
        error: null,
      });

      try {
        const impact = await client.getPersonDeleteImpact(personId);
        if (deleteImpactSeqRef.current !== requestSeq) {
          return;
        }
        setDeleteTarget({
          kind: "person",
          person,
          impact,
          loading: false,
          error: null,
        });
      } catch (error) {
        if (deleteImpactSeqRef.current !== requestSeq) {
          return;
        }
        setDeleteTarget({
          kind: "person",
          person,
          impact: null,
          loading: false,
          error: formatApiErrorMessage(
            error,
            "Could not calculate delete impact.",
          ),
        });
      }
    },
    [isDemoMode, personalData.graph, client],
  );

  const requestDeleteUnion = useCallback(
    async (unionId: string) => {
      if (isDemoMode) {
        return;
      }
      const union = findUnionInGraph(personalData.graph, unionId);
      if (!union) {
        return;
      }
      const requestSeq = deleteImpactSeqRef.current + 1;
      deleteImpactSeqRef.current = requestSeq;

      setDeleteTarget({
        kind: "union",
        union,
        impact: null,
        loading: true,
        error: null,
      });

      try {
        const impact = await client.getUnionDeleteImpact(unionId);
        if (deleteImpactSeqRef.current !== requestSeq) {
          return;
        }
        setDeleteTarget({
          kind: "union",
          union,
          impact,
          loading: false,
          error: null,
        });
      } catch (error) {
        if (deleteImpactSeqRef.current !== requestSeq) {
          return;
        }
        setDeleteTarget({
          kind: "union",
          union,
          impact: null,
          loading: false,
          error: formatApiErrorMessage(
            error,
            "Could not calculate delete impact.",
          ),
        });
      }
    },
    [isDemoMode, personalData.graph, client],
  );

  const cancelDelete = useCallback(() => {
    deleteImpactSeqRef.current += 1;
    setDeleteTarget(null);
  }, []);

  const confirmDelete = useCallback(async () => {
    if (
      isDemoMode ||
      !deleteTarget ||
      deleteTarget.loading ||
      deleteTarget.error !== null ||
      deleteTarget.impact === null
    ) {
      return;
    }
    setIsMutating(true);
    setErrorMessage(null);
    setNoticeMessage(null);
    try {
      const response =
        deleteTarget.kind === "person"
          ? await client.deletePerson(deleteTarget.person.id)
          : await client.deleteUnion(deleteTarget.union.id);
      applyPersonalResponse(response);
      reconcileSelectionWithGraph(response.graph);
      deleteImpactSeqRef.current += 1;
      setDeleteTarget(null);
    } catch (error) {
      setDeleteTarget((prev) =>
        prev
          ? {
              ...prev,
              error: formatApiErrorMessage(
                error,
                "Could not delete the selected item.",
              ),
            }
          : null,
      );
    } finally {
      setIsMutating(false);
    }
  }, [
    isDemoMode,
    deleteTarget,
    client,
    applyPersonalResponse,
    reconcileSelectionWithGraph,
  ]);

  const undoGraph = useCallback(async () => {
    if (isDemoMode) {
      return;
    }
    setIsMutating(true);
    setErrorMessage(null);
    setNoticeMessage(null);
    try {
      const response = await client.undoGraph();
      applyPersonalResponse(response);
      reconcileSelectionWithGraph(response.graph);
      closeAllModals();
    } catch (error) {
      setErrorMessage(formatApiErrorMessage(error, "Nothing to undo."));
    } finally {
      setIsMutating(false);
    }
  }, [
    isDemoMode,
    client,
    applyPersonalResponse,
    reconcileSelectionWithGraph,
    closeAllModals,
  ]);

  const exportPersonalJson = useCallback(async () => {
    if (isDemoMode) {
      return;
    }
    setIsMutating(true);
    setErrorMessage(null);
    setNoticeMessage(null);
    try {
      const exported = await client.exportGraph();
      triggerJsonDownload("family-tree-export.json", exported);
      setNoticeMessage("Exported personal tree to family-tree-export.json.");
    } catch (error) {
      setErrorMessage(
        formatApiErrorMessage(error, "Could not export personal tree."),
      );
    } finally {
      setIsMutating(false);
    }
  }, [isDemoMode, client]);

  const openImportModal = useCallback(() => {
    if (isDemoMode) {
      return;
    }
    setImportError(null);
    setImportErrorDetails([]);
    setIsImportOpen(true);
  }, [isDemoMode]);

  const closeImportModal = useCallback(() => {
    setIsImportOpen(false);
    setImportError(null);
    setImportErrorDetails([]);
  }, []);

  const importPersonalJson = useCallback(
    async (rawGraph: unknown) => {
      if (isDemoMode) {
        return;
      }
      setIsMutating(true);
      setImportError(null);
      setImportErrorDetails([]);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.importGraph(rawGraph as FamilyGraph);
        applyPersonalResponse(response);
        reconcileSelectionWithGraph(response.graph, true);
        closeAllModals();
        setNoticeMessage(
          "Imported JSON backup into your Personal Tree. You can revert with 1-click Undo.",
        );
      } catch (error) {
        setImportError(
          formatApiErrorMessage(error, "Could not import backup JSON."),
        );
        setImportErrorDetails(extractApiErrorDetails(error));
      } finally {
        setIsMutating(false);
      }
    },
    [
      isDemoMode,
      client,
      applyPersonalResponse,
      reconcileSelectionWithGraph,
      closeAllModals,
    ],
  );

  const enterDemoMode = useCallback(
    (presetId?: DemoPresetId) => {
      if (presetId) {
        setDemoPresetId(presetId);
      }
      setMode("demo");
      setSelectedPersonId(null);
      setSelectedUnionId(null);
      setIsCreatingPerson(false);
      setFocusRequest(null);
      setErrorMessage(null);
      setNoticeMessage(null);
      closeAllModals();
    },
    [closeAllModals],
  );

  const exitDemoMode = useCallback(() => {
    setMode("personal");
    setSelectedPersonId(null);
    setSelectedUnionId(null);
    setIsCreatingPerson(false);
    setFocusRequest(null);
    setErrorMessage(null);
    setNoticeMessage(null);
    closeAllModals();
    if (personalData.snapshotId === null) {
      void refreshPersonalGraph();
    }
  }, [closeAllModals, personalData.snapshotId, refreshPersonalGraph]);

  const toggleDemoMode = useCallback(() => {
    if (isDemoMode) {
      exitDemoMode();
    } else {
      enterDemoMode();
    }
  }, [isDemoMode, exitDemoMode, enterDemoMode]);

  const selectDemoPreset = useCallback(
    (presetId: DemoPresetId) => {
      setDemoPresetId(presetId);
      setSelectedPersonId(null);
      setSelectedUnionId(null);
      setIsCreatingPerson(false);
      setFocusRequest(null);
      setErrorMessage(null);
      setNoticeMessage(null);
      closeAllModals();
    },
    [closeAllModals],
  );

  const downloadDemoSampleJson = useCallback(() => {
    const activePreset = DEMO_PRESETS[demoPresetId];
    const filename = `family-tree-demo-${demoPresetId}.json`;
    triggerJsonDownload(filename, activePreset.graph);
    setNoticeMessage(`Downloaded sample tree: ${filename}.`);
  }, [demoPresetId]);

  const mergeSourcePerson = useMemo(
    () =>
      isDemoMode
        ? null
        : findPersonInGraph(personalData.graph, mergeSourcePersonId),
    [isDemoMode, personalData.graph, mergeSourcePersonId],
  );

  const isMergeModalOpen = !isDemoMode && mergeSourcePerson !== null;

  return {
    mode,
    isDemoMode,
    demoPresetId,
    snapshotId,
    canUndo,
    graph: activeGraph,
    warnings,
    highlightedEntityIds,
    isLoading,
    isMutating,
    errorMessage,
    noticeMessage,
    selectedPersonId,
    selectedUnionId,
    isCreatingPerson,
    focusRequest,
    mergeSourcePerson,
    isMergeModalOpen,
    mergeError,
    deleteTarget,
    isImportOpen,
    importError,
    importErrorDetails,
    refreshPersonalGraph,
    dismissError,
    dismissNotice,
    selectPerson,
    selectUnion,
    clearSelection,
    startCreatePerson,
    cancelCreatePerson,
    focusEntity,
    createPerson,
    updatePerson,
    updateUnion,
    addSpouse,
    addChild,
    addParents,
    addSibling,
    openMergeModal,
    closeMergeModal,
    confirmMerge,
    requestDeletePerson,
    requestDeleteUnion,
    cancelDelete,
    confirmDelete,
    undoGraph,
    exportPersonalJson,
    openImportModal,
    closeImportModal,
    importPersonalJson,
    enterDemoMode,
    exitDemoMode,
    toggleDemoMode,
    selectDemoPreset,
    downloadDemoSampleJson,
  };
}
