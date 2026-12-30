import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiClientError,
  apiClient,
  type ApiClient,
  type ErrorDetail,
  type FamilyGraph,
  type GraphMutationResponse,
  type GraphStateResponse,
  type IngestionApplyRequest,
  type KinshipAnchorLabel,
  type LanguagePack,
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
import {
  DEMO_PRESETS,
  getDemoKinshipFrom,
  type DemoPresetId,
} from "../demo";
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
  isInspectorCollapsed: boolean;
  focusRequest: FocusRequest | null;
  mergeSourcePerson: Person | null;
  isMergeModalOpen: boolean;
  mergeError: string | null;
  deleteTarget: DeleteTarget | null;
  isImportOpen: boolean;
  importError: string | null;
  importErrorDetails: ErrorDetail[];
  anchorPersonId: string | null;
  languagePack: LanguagePack;
  kinshipLabelsByPersonId: Record<string, KinshipAnchorLabel>;
  isKinshipLoading: boolean;
  isRelationshipFinderOpen: boolean;
  isNoteImportOpen: boolean;
  isAiWarmingUp: boolean;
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
  collapseInspector: () => void;
  expandInspector: () => void;
  toggleInspector: () => void;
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
  setAnchorPerson: (personId: string | null) => void;
  clearAnchor: () => void;
  setLanguagePack: (pack: LanguagePack) => void;
  toggleLanguagePack: () => void;
  openRelationshipFinder: () => void;
  closeRelationshipFinder: () => void;
  openNoteImportModal: () => void;
  closeNoteImportModal: () => void;
  applyIngestion: (payload: IngestionApplyRequest) => Promise<void>;
}

export type UseWorkspaceReturn = WorkspaceState & WorkspaceActions;

const EMPTY_KINSHIP_LABELS: Record<string, KinshipAnchorLabel> = {};
const WARM_UP_POLL_INTERVAL_MS = 1500;

export function useWorkspace(client: ApiClient = apiClient): UseWorkspaceReturn {
  const [mode, setMode] = useState<WorkspaceMode>("personal");
  const modeRef = useRef<WorkspaceMode>("personal");
  const modeEpochRef = useRef<number>(0);
  const [demoPresetId, setDemoPresetId] = useState<DemoPresetId>("tamil");
  const demoPresetIdRef = useRef<DemoPresetId>("tamil");
  const [personalData, setPersonalData] = useState<PersonalWorkspaceData>({
    snapshotId: null,
    canUndo: false,
    graph: EMPTY_GRAPH,
    warnings: [],
  });

  const [isLoading, setIsLoading] = useState<boolean>(true);
  const loadSeqRef = useRef<number>(0);
  const [isMutating, setIsMutating] = useState<boolean>(false);
  const isMutatingRef = useRef<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [noticeMessage, setNoticeMessage] = useState<string | null>(null);

  const [selectedPersonId, setSelectedPersonId] = useState<string | null>(null);
  const [selectedUnionId, setSelectedUnionId] = useState<string | null>(null);
  const [isCreatingPerson, setIsCreatingPerson] = useState<boolean>(false);
  const [isInspectorCollapsed, setIsInspectorCollapsed] =
    useState<boolean>(false);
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

  const [anchorPersonId, setAnchorPersonId] = useState<string | null>(null);
  const anchorPersonIdRef = useRef<string | null>(null);
  const [languagePack, setLanguagePackState] =
    useState<LanguagePack>("en-generic");
  const [kinshipLabelsByPersonId, setKinshipLabelsByPersonId] = useState<
    Record<string, KinshipAnchorLabel>
  >({});
  const [isKinshipLoading, setIsKinshipLoading] = useState<boolean>(false);
  const [isRelationshipFinderOpen, setIsRelationshipFinderOpen] =
    useState<boolean>(false);
  const [isNoteImportOpen, setIsNoteImportOpen] = useState<boolean>(false);
  const [isAiWarmingUp, setIsAiWarmingUp] = useState<boolean>(false);
  const warmUpTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const warmUpSeqRef = useRef<number>(0);
  const kinshipSeqRef = useRef<number>(0);

  const clearWarmUpPolling = useCallback(() => {
    warmUpSeqRef.current += 1;
    if (warmUpTimerRef.current !== null) {
      clearTimeout(warmUpTimerRef.current);
      warmUpTimerRef.current = null;
    }
    setIsAiWarmingUp(false);
  }, []);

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

  const resetAnchorState = useCallback(() => {
    kinshipSeqRef.current += 1;
    anchorPersonIdRef.current = null;
    setAnchorPersonId(null);
    setKinshipLabelsByPersonId((prev) =>
      Object.keys(prev).length === 0 ? prev : {},
    );
    setIsKinshipLoading(false);
  }, []);

  const reconcileAnchorWithGraph = useCallback(
    (nextGraph: FamilyGraph) => {
      if (
        anchorPersonIdRef.current !== null &&
        !findPersonInGraph(nextGraph, anchorPersonIdRef.current)
      ) {
        resetAnchorState();
      }
    },
    [resetAnchorState],
  );

  const applyPersonalResponse = useCallback(
    (response: GraphStateResponse | GraphMutationResponse) => {
      setPersonalData({
        snapshotId: response.snapshotId,
        canUndo: response.canUndo,
        graph: response.graph,
        warnings: response.warnings ?? [],
      });
      reconcileAnchorWithGraph(response.graph);
    },
    [reconcileAnchorWithGraph],
  );

  const reconcileSelectionWithGraph = useCallback(
    (nextGraph: FamilyGraph, clearAll = false) => {
      setIsCreatingPerson(false);
      reconcileAnchorWithGraph(nextGraph);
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
    [reconcileAnchorWithGraph],
  );

  const closeAllModals = useCallback(() => {
    deleteImpactSeqRef.current += 1;
    setMergeSourcePersonId(null);
    setMergeError(null);
    setDeleteTarget(null);
    setIsImportOpen(false);
    setImportError(null);
    setImportErrorDetails([]);
    setIsRelationshipFinderOpen(false);
    setIsNoteImportOpen(false);
  }, []);

  const refreshPersonalGraph = useCallback(async () => {
    const requestEpoch = modeEpochRef.current;
    const loadSeq = loadSeqRef.current + 1;
    loadSeqRef.current = loadSeq;
    setIsLoading(true);
    if (modeRef.current === "personal") {
      setErrorMessage(null);
    }
    try {
      const response = await client.getGraph();
      applyPersonalResponse(response);
    } catch (error) {
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
        setErrorMessage(
          formatApiErrorMessage(
            error,
            "Could not load your personal family tree.",
          ),
        );
      }
    } finally {
      if (loadSeqRef.current === loadSeq) {
        setIsLoading(false);
      }
    }
  }, [client, applyPersonalResponse]);

  useEffect(() => {
    let cancelled = false;
    const requestEpoch = modeEpochRef.current;
    const loadSeq = loadSeqRef.current + 1;
    loadSeqRef.current = loadSeq;
    setIsLoading(true);
    client
      .getGraph()
      .then((response) => {
        if (!cancelled) {
          applyPersonalResponse(response);
        }
      })
      .catch((error: unknown) => {
        if (
          !cancelled &&
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(
            formatApiErrorMessage(
              error,
              "Could not load your personal family tree.",
            ),
          );
        }
      })
      .finally(() => {
        if (!cancelled && loadSeqRef.current === loadSeq) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [client, applyPersonalResponse]);

  useEffect(() => {
    if (mode !== "personal") {
      clearWarmUpPolling();
      return;
    }

    let cancelled = false;
    const requestEpoch = modeEpochRef.current;

    const pollStatus = () => {
      if (
        cancelled ||
        modeEpochRef.current !== requestEpoch ||
        modeRef.current !== "personal"
      ) {
        return;
      }

      const seq = warmUpSeqRef.current + 1;
      warmUpSeqRef.current = seq;

      let statusPromise: Promise<Awaited<ReturnType<ApiClient["getIngestionStatus"]>>>;
      try {
        statusPromise = client.getIngestionStatus();
      } catch {
        warmUpTimerRef.current = null;
        setIsAiWarmingUp(false);
        return;
      }

      statusPromise
        .then((status) => {
          if (
            cancelled ||
            warmUpSeqRef.current !== seq ||
            modeEpochRef.current !== requestEpoch ||
            modeRef.current !== "personal"
          ) {
            return;
          }
          const warming = Boolean(
            status &&
              status.ollamaReachable &&
              status.modelAvailable &&
              status.warmingUp === true,
          );
          if (warming) {
            setIsAiWarmingUp(true);
            warmUpTimerRef.current = setTimeout(
              pollStatus,
              WARM_UP_POLL_INTERVAL_MS,
            );
          } else {
            warmUpTimerRef.current = null;
            setIsAiWarmingUp(false);
          }
        })
        .catch(() => {
          if (
            cancelled ||
            warmUpSeqRef.current !== seq ||
            modeEpochRef.current !== requestEpoch ||
            modeRef.current !== "personal"
          ) {
            return;
          }
          // Swallow background probe failures silently; never set workspace.errorMessage.
          warmUpTimerRef.current = null;
          setIsAiWarmingUp(false);
        });
    };

    pollStatus();

    return () => {
      cancelled = true;
      clearWarmUpPolling();
    };
  }, [client, mode, clearWarmUpPolling]);

  const rollbackCreatedPeople = useCallback(
    async (createdCount: number, requestEpoch?: number) => {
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
          if (
            requestEpoch === undefined ||
            (modeEpochRef.current === requestEpoch &&
              modeRef.current === "personal")
          ) {
            reconcileSelectionWithGraph(latestUndoResponse.graph);
          }
        }
      } catch {
        try {
          const refreshed = await client.getGraph();
          applyPersonalResponse(refreshed);
          if (
            requestEpoch === undefined ||
            (modeEpochRef.current === requestEpoch &&
              modeRef.current === "personal")
          ) {
            reconcileSelectionWithGraph(refreshed.graph);
          }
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
    setIsInspectorCollapsed(false);
  }, []);

  const selectUnion = useCallback((unionId: string) => {
    setSelectedUnionId(unionId);
    setSelectedPersonId(null);
    setIsCreatingPerson(false);
    setIsInspectorCollapsed(false);
  }, []);

  const clearSelection = useCallback(() => {
    setSelectedPersonId(null);
    setSelectedUnionId(null);
    setIsCreatingPerson(false);
  }, []);

  const collapseInspector = useCallback(() => {
    setIsInspectorCollapsed(true);
  }, []);

  const expandInspector = useCallback(() => {
    setIsInspectorCollapsed(false);
  }, []);

  const toggleInspector = useCallback(() => {
    setIsInspectorCollapsed((prev) => !prev);
  }, []);

  const startCreatePerson = useCallback(() => {
    if (modeRef.current === "demo") {
      return;
    }
    setErrorMessage(null);
    setNoticeMessage(null);
    setIsCreatingPerson(true);
    setSelectedPersonId(null);
    setSelectedUnionId(null);
    setIsInspectorCollapsed(false);
  }, []);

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
        setIsInspectorCollapsed(false);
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
        setIsInspectorCollapsed(false);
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
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.createPerson(payload);
        applyPersonalResponse(response);
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setIsCreatingPerson(false);
          const createdId = response.affected.createdPersonId ?? null;
          if (createdId && findPersonInGraph(response.graph, createdId)) {
            setSelectedPersonId(createdId);
            setSelectedUnionId(null);
            focusNonceRef.current += 1;
            setFocusRequest({ entityId: createdId, nonce: focusNonceRef.current });
          }
        }
      } catch (error) {
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(
            formatApiErrorMessage(error, "Could not create person."),
          );
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse],
  );

  const updatePerson = useCallback(
    async (personId: string, payload: PersonUpdate) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.updatePerson(personId, payload);
        applyPersonalResponse(response);
      } catch (error) {
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(
            formatApiErrorMessage(error, "Could not save person changes."),
          );
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse],
  );

  const updateUnion = useCallback(
    async (unionId: string, payload: UnionUpdate) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.updateUnion(unionId, payload);
        applyPersonalResponse(response);
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          reconcileSelectionWithGraph(response.graph);
        }
      } catch (error) {
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(
            formatApiErrorMessage(error, "Could not save union changes."),
          );
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse, reconcileSelectionWithGraph],
  );

  const addSpouse = useCallback(
    async (params: AddSpouseParams) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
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
          await rollbackCreatedPeople(createdPersonCount, requestEpoch);
        }
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(
            formatApiErrorMessage(error, "Could not add spouse or partner."),
          );
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse, rollbackCreatedPeople],
  );

  const addChild = useCallback(
    async (params: AddChildParams) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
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
          await rollbackCreatedPeople(createdPersonCount, requestEpoch);
        }
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(formatApiErrorMessage(error, "Could not add child."));
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse, rollbackCreatedPeople],
  );

  const addParents = useCallback(
    async (params: AddParentsParams) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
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
          await rollbackCreatedPeople(createdPersonCount, requestEpoch);
        }
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(formatApiErrorMessage(error, "Could not add parents."));
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse, rollbackCreatedPeople],
  );

  const addSibling = useCallback(
    async (params: AddSiblingParams) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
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
          await rollbackCreatedPeople(createdPersonCount, requestEpoch);
        }
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setErrorMessage(formatApiErrorMessage(error, "Could not add sibling."));
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [
      personalData.graph.unions,
      client,
      applyPersonalResponse,
      rollbackCreatedPeople,
    ],
  );

  const openMergeModal = useCallback((sourcePersonId: string) => {
    if (modeRef.current === "demo") {
      return;
    }
    setMergeSourcePersonId(sourcePersonId);
    setMergeError(null);
  }, []);

  const closeMergeModal = useCallback(() => {
    setMergeSourcePersonId(null);
    setMergeError(null);
  }, []);

  const confirmMerge = useCallback(
    async (request: MergePeopleRequest) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
      setIsMutating(true);
      setMergeError(null);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.mergePeople(request);
        applyPersonalResponse(response);
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setSelectedPersonId(request.targetId);
          setSelectedUnionId(null);
          setIsCreatingPerson(false);
          setMergeSourcePersonId(null);
          setMergeError(null);
        }
      } catch (error) {
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setMergeError(
            formatApiErrorMessage(error, "Could not merge selected profiles."),
          );
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [client, applyPersonalResponse],
  );

  const requestDeletePerson = useCallback(
    async (personId: string) => {
      if (modeRef.current === "demo") {
        return;
      }
      const person = findPersonInGraph(personalData.graph, personId);
      if (!person) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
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
        if (
          deleteImpactSeqRef.current !== requestSeq ||
          modeEpochRef.current !== requestEpoch ||
          modeRef.current !== "personal"
        ) {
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
        if (
          deleteImpactSeqRef.current !== requestSeq ||
          modeEpochRef.current !== requestEpoch ||
          modeRef.current !== "personal"
        ) {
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
    [personalData.graph, client],
  );

  const requestDeleteUnion = useCallback(
    async (unionId: string) => {
      if (modeRef.current === "demo") {
        return;
      }
      const union = findUnionInGraph(personalData.graph, unionId);
      if (!union) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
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
        if (
          deleteImpactSeqRef.current !== requestSeq ||
          modeEpochRef.current !== requestEpoch ||
          modeRef.current !== "personal"
        ) {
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
        if (
          deleteImpactSeqRef.current !== requestSeq ||
          modeEpochRef.current !== requestEpoch ||
          modeRef.current !== "personal"
        ) {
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
    [personalData.graph, client],
  );

  const cancelDelete = useCallback(() => {
    deleteImpactSeqRef.current += 1;
    setDeleteTarget(null);
  }, []);

  const confirmDelete = useCallback(async () => {
    if (
      modeRef.current === "demo" ||
      isMutatingRef.current ||
      !deleteTarget ||
      deleteTarget.loading ||
      deleteTarget.error !== null ||
      deleteTarget.impact === null
    ) {
      return;
    }
    const requestEpoch = modeEpochRef.current;
    isMutatingRef.current = true;
    setIsMutating(true);
    setErrorMessage(null);
    setNoticeMessage(null);
    try {
      const response =
        deleteTarget.kind === "person"
          ? await client.deletePerson(deleteTarget.person.id)
          : await client.deleteUnion(deleteTarget.union.id);
      applyPersonalResponse(response);
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
        reconcileSelectionWithGraph(response.graph);
        deleteImpactSeqRef.current += 1;
        setDeleteTarget(null);
      }
    } catch (error) {
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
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
      }
    } finally {
      isMutatingRef.current = false;
      setIsMutating(false);
    }
  }, [
    deleteTarget,
    client,
    applyPersonalResponse,
    reconcileSelectionWithGraph,
  ]);

  const undoGraph = useCallback(async () => {
    if (modeRef.current === "demo" || isMutatingRef.current) {
      return;
    }
    const requestEpoch = modeEpochRef.current;
    isMutatingRef.current = true;
    setIsMutating(true);
    setErrorMessage(null);
    setNoticeMessage(null);
    try {
      const response = await client.undoGraph();
      applyPersonalResponse(response);
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
        reconcileSelectionWithGraph(response.graph);
        closeAllModals();
      }
    } catch (error) {
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
        setErrorMessage(formatApiErrorMessage(error, "Nothing to undo."));
      }
    } finally {
      isMutatingRef.current = false;
      setIsMutating(false);
    }
  }, [
    client,
    applyPersonalResponse,
    reconcileSelectionWithGraph,
    closeAllModals,
  ]);

  const exportPersonalJson = useCallback(async () => {
    if (modeRef.current === "demo" || isMutatingRef.current) {
      return;
    }
    const requestEpoch = modeEpochRef.current;
    isMutatingRef.current = true;
    setIsMutating(true);
    setErrorMessage(null);
    setNoticeMessage(null);
    try {
      const exported = await client.exportGraph();
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
        triggerJsonDownload("family-tree-export.json", exported);
        setNoticeMessage("Exported personal tree to family-tree-export.json.");
      }
    } catch (error) {
      if (
        modeEpochRef.current === requestEpoch &&
        modeRef.current === "personal"
      ) {
        setErrorMessage(
          formatApiErrorMessage(error, "Could not export personal tree."),
        );
      }
    } finally {
      isMutatingRef.current = false;
      setIsMutating(false);
    }
  }, [client]);

  const openImportModal = useCallback(() => {
    if (modeRef.current === "demo") {
      return;
    }
    setImportError(null);
    setImportErrorDetails([]);
    setIsImportOpen(true);
  }, []);

  const closeImportModal = useCallback(() => {
    setIsImportOpen(false);
    setImportError(null);
    setImportErrorDetails([]);
  }, []);

  const importPersonalJson = useCallback(
    async (rawGraph: unknown) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
      setIsMutating(true);
      setImportError(null);
      setImportErrorDetails([]);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.importGraph(rawGraph as FamilyGraph);
        applyPersonalResponse(response);
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          reconcileSelectionWithGraph(response.graph, true);
          closeAllModals();
          setNoticeMessage(
            "Imported JSON backup into your Personal Tree. You can revert with 1-click Undo.",
          );
        }
      } catch (error) {
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          setImportError(
            formatApiErrorMessage(error, "Could not import backup JSON."),
          );
          setImportErrorDetails(extractApiErrorDetails(error));
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [
      client,
      applyPersonalResponse,
      reconcileSelectionWithGraph,
      closeAllModals,
    ],
  );

  const enterDemoMode = useCallback(
    (presetId?: DemoPresetId) => {
      modeEpochRef.current += 1;
      modeRef.current = "demo";
      if (presetId) {
        demoPresetIdRef.current = presetId;
        setDemoPresetId(presetId);
      }
      setMode("demo");
      setSelectedPersonId(null);
      setSelectedUnionId(null);
      setIsCreatingPerson(false);
      setFocusRequest(null);
      setErrorMessage(null);
      setNoticeMessage(null);
      clearWarmUpPolling();
      resetAnchorState();
      closeAllModals();
    },
    [clearWarmUpPolling, closeAllModals, resetAnchorState],
  );

  const exitDemoMode = useCallback(() => {
    modeEpochRef.current += 1;
    modeRef.current = "personal";
    setMode("personal");
    setSelectedPersonId(null);
    setSelectedUnionId(null);
    setIsCreatingPerson(false);
    setFocusRequest(null);
    setErrorMessage(null);
    setNoticeMessage(null);
    resetAnchorState();
    closeAllModals();
    if (personalData.snapshotId === null) {
      void refreshPersonalGraph();
    }
  }, [
    closeAllModals,
    personalData.snapshotId,
    refreshPersonalGraph,
    resetAnchorState,
  ]);

  const toggleDemoMode = useCallback(() => {
    if (modeRef.current === "demo") {
      exitDemoMode();
    } else {
      enterDemoMode();
    }
  }, [exitDemoMode, enterDemoMode]);

  const selectDemoPreset = useCallback(
    (presetId: DemoPresetId) => {
      modeEpochRef.current += 1;
      demoPresetIdRef.current = presetId;
      setDemoPresetId(presetId);
      setSelectedPersonId(null);
      setSelectedUnionId(null);
      setIsCreatingPerson(false);
      setFocusRequest(null);
      setErrorMessage(null);
      setNoticeMessage(null);
      clearWarmUpPolling();
      resetAnchorState();
      closeAllModals();
    },
    [clearWarmUpPolling, closeAllModals, resetAnchorState],
  );

  const downloadDemoSampleJson = useCallback(() => {
    const activePreset = DEMO_PRESETS[demoPresetId];
    const filename = `family-tree-demo-${demoPresetId}.json`;
    triggerJsonDownload(filename, activePreset.graph);
    setNoticeMessage(`Downloaded sample tree: ${filename}.`);
  }, [demoPresetId]);

  const setAnchorPerson = useCallback(
    (personId: string | null) => {
      if (personId === null) {
        resetAnchorState();
        return;
      }
      if (
        modeRef.current === "demo" &&
        !findPersonInGraph(
          DEMO_PRESETS[demoPresetIdRef.current].graph,
          personId,
        )
      ) {
        resetAnchorState();
        return;
      }
      anchorPersonIdRef.current = personId;
      setAnchorPersonId(personId);
    },
    [resetAnchorState],
  );

  const clearAnchor = useCallback(() => {
    resetAnchorState();
  }, [resetAnchorState]);

  const setLanguagePack = useCallback((pack: LanguagePack) => {
    setLanguagePackState(pack);
  }, []);

  const toggleLanguagePack = useCallback(() => {
    setLanguagePackState((prev) =>
      prev === "en-generic" ? "ta-IN" : "en-generic",
    );
  }, []);

  const openRelationshipFinder = useCallback(() => {
    setIsRelationshipFinderOpen(true);
  }, []);

  const closeRelationshipFinder = useCallback(() => {
    setIsRelationshipFinderOpen(false);
  }, []);

  const openNoteImportModal = useCallback(() => {
    if (modeRef.current === "demo") {
      return;
    }
    setIsNoteImportOpen(true);
  }, []);

  const closeNoteImportModal = useCallback(() => {
    setIsNoteImportOpen(false);
  }, []);

  const applyIngestion = useCallback(
    async (payload: IngestionApplyRequest) => {
      if (modeRef.current === "demo" || isMutatingRef.current) {
        return;
      }
      const requestEpoch = modeEpochRef.current;
      isMutatingRef.current = true;
      setIsMutating(true);
      setErrorMessage(null);
      setNoticeMessage(null);
      try {
        const response = await client.applyIngestion(payload);
        applyPersonalResponse(response);
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          reconcileSelectionWithGraph(response.graph);
          const importedAnchorId = payload.resolutions?.anchorPersonId ?? null;
          if (
            anchorPersonIdRef.current === null &&
            importedAnchorId !== null &&
            findPersonInGraph(response.graph, importedAnchorId)
          ) {
            setAnchorPerson(importedAnchorId);
          }
          closeAllModals();
          setNoticeMessage(
            "Imported relatives from notes into your Personal Tree. You can revert with 1-click Undo.",
          );
        }
      } catch (error) {
        if (
          modeEpochRef.current === requestEpoch &&
          modeRef.current === "personal"
        ) {
          throw error;
        }
      } finally {
        isMutatingRef.current = false;
        setIsMutating(false);
      }
    },
    [
      client,
      applyPersonalResponse,
      reconcileSelectionWithGraph,
      setAnchorPerson,
      closeAllModals,
    ],
  );

  useEffect(() => {
    if (mode !== "personal" || anchorPersonId === null) {
      kinshipSeqRef.current += 1;
      setIsKinshipLoading(false);
      setKinshipLabelsByPersonId((prev) =>
        Object.keys(prev).length === 0 ? prev : {},
      );
      return;
    }

    if (!findPersonInGraph(personalData.graph, anchorPersonId)) {
      resetAnchorState();
      return;
    }

    let cancelled = false;
    const requestEpoch = modeEpochRef.current;
    const requestSeq = kinshipSeqRef.current + 1;
    kinshipSeqRef.current = requestSeq;
    setIsKinshipLoading(true);

    client
      .getKinshipFrom(anchorPersonId, languagePack)
      .then((response) => {
        if (
          cancelled ||
          kinshipSeqRef.current !== requestSeq ||
          modeEpochRef.current !== requestEpoch ||
          modeRef.current !== "personal"
        ) {
          return;
        }
        setKinshipLabelsByPersonId(response.labels ?? {});
        setIsKinshipLoading(false);
      })
      .catch((error: unknown) => {
        if (
          cancelled ||
          kinshipSeqRef.current !== requestSeq ||
          modeEpochRef.current !== requestEpoch ||
          modeRef.current !== "personal"
        ) {
          return;
        }
        if (
          error instanceof ApiClientError &&
          (error.status === 404 || error.code === "ERR_NOT_FOUND")
        ) {
          resetAnchorState();
        } else {
          setKinshipLabelsByPersonId({});
          setIsKinshipLoading(false);
          setErrorMessage(
            formatApiErrorMessage(error, "Could not compute kinship labels."),
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [
    anchorPersonId,
    languagePack,
    personalData.snapshotId,
    personalData.graph,
    mode,
    client,
    resetAnchorState,
  ]);

  const demoKinshipLabelsByPersonId = useMemo(() => {
    if (mode !== "demo" || anchorPersonId === null) {
      return EMPTY_KINSHIP_LABELS;
    }
    if (!findPersonInGraph(activeGraph, anchorPersonId)) {
      return EMPTY_KINSHIP_LABELS;
    }
    return (
      getDemoKinshipFrom(demoPresetId, anchorPersonId, languagePack).labels ??
      EMPTY_KINSHIP_LABELS
    );
  }, [mode, anchorPersonId, activeGraph, demoPresetId, languagePack]);

  const effectiveKinshipLabelsByPersonId = isDemoMode
    ? demoKinshipLabelsByPersonId
    : kinshipLabelsByPersonId;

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
    isInspectorCollapsed,
    focusRequest,
    mergeSourcePerson,
    isMergeModalOpen,
    mergeError,
    deleteTarget,
    isImportOpen,
    importError,
    importErrorDetails,
    anchorPersonId,
    languagePack,
    kinshipLabelsByPersonId: effectiveKinshipLabelsByPersonId,
    isKinshipLoading,
    isRelationshipFinderOpen,
    isNoteImportOpen,
    isAiWarmingUp,
    refreshPersonalGraph,
    dismissError,
    dismissNotice,
    selectPerson,
    selectUnion,
    clearSelection,
    startCreatePerson,
    cancelCreatePerson,
    collapseInspector,
    expandInspector,
    toggleInspector,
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
    setAnchorPerson,
    clearAnchor,
    setLanguagePack,
    toggleLanguagePack,
    openRelationshipFinder,
    closeRelationshipFinder,
    openNoteImportModal,
    closeNoteImportModal,
    applyIngestion,
  };
}
