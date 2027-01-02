import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiClientError,
  type ApiClient,
  type FamilyGraph,
  type IngestionApplyRequest,
  type IngestionStatusResponse,
  type Person,
  type PersonInlineOverride,
  type ProposalResponse,
  type UnionInlineOverride,
  type UserResolutions,
} from "../../api/client";
import { formatApiErrorMessage } from "../../state/workspaceHelpers";
import { DiffPreviewPanel } from "./DiffPreviewPanel";
import { hasMaterialDiffChanges } from "./selectionHelpers";

export interface NoteImportModalProps {
  isOpen: boolean;
  isDemoMode: boolean;
  graph: FamilyGraph;
  defaultAnchorPersonId?: string | null;
  isApplying: boolean;
  client: Pick<
    ApiClient,
    | "getIngestionStatus"
    | "extractFromNotes"
    | "recompileIngestion"
    | "rejectIngestion"
  >;
  onApplyProposal: (payload: IngestionApplyRequest) => Promise<void>;
  onClose: () => void;
}

const MAX_NOTE_BYTES = 8000;
const SKIP_CLAIM_VALUE = "__SKIP__";
const WARM_UP_POLL_INTERVAL_MS = 1500;

function emptyResolutions(anchorPersonId: string | null = null): UserResolutions {
  return {
    anchorPersonId,
    termChoices: {},
    entityLinks: {},
    skippedClaimIds: [],
    skippedPersonTempIds: [],
    personOverrides: {},
    unionOverrides: {},
  };
}

function getUtf8ByteLength(text: string): number {
  return new TextEncoder().encode(text).length;
}

function formatPersonOptionLabel(person: Person): string {
  const aliases = person.aliases ?? [];
  if (aliases.length === 0) {
    return person.displayName;
  }
  return `${person.displayName} (aka ${aliases.join(", ")})`;
}

function formatExtractError(error: unknown): string {
  if (error instanceof ApiClientError) {
    if (error.code === "ERR_INGESTION_BUSY") {
      return "Another note import is already running. Wait a moment and try again, or add people manually.";
    }
    if (error.code === "ERR_LLM_SCHEMA_FAILED") {
      return "The local AI could not turn this note into structured family details. Try shorter sentences, or add people manually.";
    }
    if (
      error.code === "ERR_OLLAMA_UNAVAILABLE" ||
      error.code === "ERR_NETWORK"
    ) {
      return "Local Ollama is unavailable or timed out. Start Ollama and click Retry, or add people manually.";
    }
  }
  return formatApiErrorMessage(
    error,
    "Could not extract relatives from this note. You can add people manually instead.",
  );
}

export function NoteImportModal({
  isOpen,
  isDemoMode,
  graph,
  defaultAnchorPersonId = null,
  isApplying,
  client,
  onApplyProposal,
  onClose,
}: NoteImportModalProps) {
  const people = useMemo(() => graph.people ?? [], [graph.people]);
  const nonPlaceholderPeople = useMemo(
    () => people.filter((person) => !person.isPlaceholder),
    [people],
  );

  const [noteText, setNoteText] = useState<string>("");
  const [selectedAnchorId, setSelectedAnchorId] = useState<string>("");
  const [status, setStatus] = useState<IngestionStatusResponse | null>(null);
  const [statusLoading, setStatusLoading] = useState<boolean>(false);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [proposal, setProposal] = useState<ProposalResponse | null>(null);
  const [resolutions, setResolutions] = useState<UserResolutions>(
    emptyResolutions(null),
  );
  const [isExtracting, setIsExtracting] = useState<boolean>(false);
  const [isRecompiling, setIsRecompiling] = useState<boolean>(false);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [recompileError, setRecompileError] = useState<string | null>(null);
  const [applyError, setApplyError] = useState<string | null>(null);

  const statusSeqRef = useRef<number>(0);
  const requestSeqRef = useRef<number>(0);
  const wasActiveOpenRef = useRef<boolean>(false);

  const probeStatus = useCallback(async () => {
    const seq = statusSeqRef.current + 1;
    statusSeqRef.current = seq;
    setStatusLoading(true);
    setStatusError(null);
    try {
      const nextStatus = await client.getIngestionStatus();
      if (statusSeqRef.current !== seq) {
        return;
      }
      setStatus(nextStatus);
      setStatusError(null);
    } catch (error) {
      if (statusSeqRef.current !== seq) {
        return;
      }
      setStatus(null);
      setStatusError(
        formatApiErrorMessage(
          error,
          "Could not check local Ollama status. Make sure the local server is running.",
        ),
      );
    } finally {
      if (statusSeqRef.current === seq) {
        setStatusLoading(false);
      }
    }
  }, [client]);

  useEffect(() => {
    const activeOpen = isOpen && !isDemoMode;
    if (!activeOpen) {
      wasActiveOpenRef.current = false;
      statusSeqRef.current += 1;
      requestSeqRef.current += 1;
      setNoteText("");
      setSelectedAnchorId("");
      setStatus(null);
      setStatusLoading(false);
      setStatusError(null);
      setProposal(null);
      setResolutions(emptyResolutions(null));
      setIsExtracting(false);
      setIsRecompiling(false);
      setExtractError(null);
      setRecompileError(null);
      setApplyError(null);
      return;
    }

    if (!wasActiveOpenRef.current) {
      wasActiveOpenRef.current = true;
      const validDefaultAnchor =
        defaultAnchorPersonId &&
        people.some((person) => person.id === defaultAnchorPersonId)
          ? defaultAnchorPersonId
          : "";
      setNoteText("");
      setSelectedAnchorId(validDefaultAnchor);
      setProposal(null);
      setResolutions(emptyResolutions(validDefaultAnchor || null));
      setExtractError(null);
      setRecompileError(null);
      setApplyError(null);
      void probeStatus();
    }
  }, [isOpen, isDemoMode, defaultAnchorPersonId, people, probeStatus]);

  const handleRejectAll = useCallback(async () => {
    if (proposal) {
      try {
        await client.rejectIngestion({
          claimedCount: proposal.extraction.claims?.length ?? 0,
          ambiguityCount: proposal.ambiguities.length,
          quarantinedCount: proposal.quarantinedClaims.length,
          requestId: proposal.metrics?.requestId ?? null,
          promptVersion: proposal.metrics?.promptVersion ?? null,
        });
      } catch {
        // Best-effort telemetry: never trap the user in the modal on reject error.
      }
    }
    onClose();
  }, [client, proposal, onClose]);

  useEffect(() => {
    if (!isOpen || isDemoMode) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !isApplying && !isExtracting) {
        if (proposal) {
          void handleRejectAll();
        } else {
          onClose();
        }
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    isOpen,
    isDemoMode,
    isApplying,
    isExtracting,
    proposal,
    handleRejectAll,
    onClose,
  ]);

  const isOllamaReady = Boolean(
    status && status.ollamaReachable && status.modelAvailable,
  );
  const isWarmingUp = Boolean(isOllamaReady && status?.warmingUp === true);

  useEffect(() => {
    if (!isOpen || isDemoMode || !isWarmingUp) {
      return;
    }

    let cancelled = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;

    const tick = () => {
      if (cancelled) {
        return;
      }
      const seq = statusSeqRef.current + 1;
      statusSeqRef.current = seq;
      let statusPromise: Promise<IngestionStatusResponse>;
      try {
        statusPromise = client.getIngestionStatus();
      } catch (error) {
        timerId = null;
        setStatus(null);
        setStatusError(
          formatApiErrorMessage(
            error,
            "Could not check local Ollama status. Make sure the local server is running.",
          ),
        );
        return;
      }

      statusPromise
        .then((nextStatus) => {
          if (cancelled || statusSeqRef.current !== seq) {
            return;
          }
          setStatus(nextStatus);
          setStatusError(null);
          const stillWarming = Boolean(
            nextStatus &&
              nextStatus.ollamaReachable &&
              nextStatus.modelAvailable &&
              nextStatus.warmingUp === true,
          );
          if (stillWarming) {
            timerId = setTimeout(tick, WARM_UP_POLL_INTERVAL_MS);
          } else {
            timerId = null;
          }
        })
        .catch((error: unknown) => {
          if (cancelled || statusSeqRef.current !== seq) {
            return;
          }
          timerId = null;
          setStatus(null);
          setStatusError(
            formatApiErrorMessage(
              error,
              "Could not check local Ollama status. Make sure the local server is running.",
            ),
          );
        });
    };

    timerId = setTimeout(tick, WARM_UP_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      if (timerId !== null) {
        clearTimeout(timerId);
      }
    };
  }, [isOpen, isDemoMode, isWarmingUp, client]);

  if (!isOpen || isDemoMode) {
    return null;
  }

  const trimmedBytes = getUtf8ByteLength(noteText.trim());
  const noteTooLong = trimmedBytes > MAX_NOTE_BYTES;
  const noteEmpty = trimmedBytes === 0;
  const vramWarning = status?.warnings?.find(
    (item) => item.code === "WARN_VRAM_OFFLOAD",
  );
  const showVramOffloadNotice =
    isOllamaReady &&
    (status?.vramFullyResident === false || vramWarning !== undefined);

  const handleExtract = async () => {
    if (noteEmpty || noteTooLong || isExtracting || isApplying) {
      return;
    }
    const seq = requestSeqRef.current + 1;
    requestSeqRef.current = seq;
    setIsExtracting(true);
    setExtractError(null);
    setRecompileError(null);
    setApplyError(null);

    try {
      const nextProposal = await client.extractFromNotes({
        noteText,
        anchorPersonId: selectedAnchorId || null,
      });
      if (requestSeqRef.current !== seq) {
        return;
      }
      const resolvedAnchorId = nextProposal.anchorPersonId ?? null;
      setProposal(nextProposal);
      setResolutions(emptyResolutions(resolvedAnchorId));
    } catch (error) {
      if (requestSeqRef.current !== seq) {
        return;
      }
      setExtractError(formatExtractError(error));
    } finally {
      if (requestSeqRef.current === seq) {
        setIsExtracting(false);
      }
    }
  };

  const runRecompile = async (nextResolutions: UserResolutions) => {
    if (!proposal || isApplying) {
      return;
    }
    const safeResolutions: UserResolutions = {
      ...nextResolutions,
      anchorPersonId:
        proposal.anchorPersonId ?? nextResolutions.anchorPersonId ?? null,
    };
    setResolutions(safeResolutions);

    const seq = requestSeqRef.current + 1;
    requestSeqRef.current = seq;
    setIsRecompiling(true);
    setRecompileError(null);
    setApplyError(null);

    try {
      const updatedProposal = await client.recompileIngestion({
        baseSnapshotId: proposal.baseSnapshotId,
        extraction: proposal.extraction,
        resolutions: safeResolutions,
      });
      if (requestSeqRef.current !== seq) {
        return;
      }
      setProposal((prev) => ({
        ...updatedProposal,
        metrics: updatedProposal.metrics ?? prev?.metrics ?? null,
      }));
    } catch (error) {
      if (requestSeqRef.current !== seq) {
        return;
      }
      setRecompileError(
        formatApiErrorMessage(
          error,
          "Could not update preview. Try again or re-extract your note.",
        ),
      );
    } finally {
      if (requestSeqRef.current === seq) {
        setIsRecompiling(false);
      }
    }
  };

  const handleSelectAmbiguity = (claimId: string, selection: string) => {
    const nextTermChoices = { ...(resolutions.termChoices ?? {}) };
    const nextSkipped = (resolutions.skippedClaimIds ?? []).filter(
      (id) => id !== claimId,
    );

    if (selection === SKIP_CLAIM_VALUE) {
      delete nextTermChoices[claimId];
      nextSkipped.push(claimId);
    } else if (selection === "") {
      delete nextTermChoices[claimId];
    } else {
      nextTermChoices[claimId] = selection;
    }

    void runRecompile({
      ...resolutions,
      termChoices: nextTermChoices,
      skippedClaimIds: nextSkipped,
    });
  };

  const handleChangeEntityLink = (
    tempId: string,
    existingPersonId: string | null,
  ) => {
    const nextEntityLinks = { ...(resolutions.entityLinks ?? {}) };
    if (existingPersonId) {
      nextEntityLinks[tempId] = existingPersonId;
    } else {
      delete nextEntityLinks[tempId];
    }

    void runRecompile({
      ...resolutions,
      entityLinks: nextEntityLinks,
    });
  };

  const handleChangePersonOverride = (
    tempId: string,
    patch: PersonInlineOverride,
  ) => {
    const nextPersonOverrides = { ...(resolutions.personOverrides ?? {}) };
    const merged: PersonInlineOverride = {
      ...(nextPersonOverrides[tempId] ?? {}),
      ...patch,
    };
    if (merged.gender == null && merged.isLiving == null) {
      delete nextPersonOverrides[tempId];
    } else {
      nextPersonOverrides[tempId] = merged;
    }

    void runRecompile({
      ...resolutions,
      personOverrides: nextPersonOverrides,
    });
  };

  const handleChangeUnionOverride = (
    unionKey: string,
    patch: UnionInlineOverride,
  ) => {
    const nextUnionOverrides = { ...(resolutions.unionOverrides ?? {}) };
    const merged: UnionInlineOverride = {
      ...(nextUnionOverrides[unionKey] ?? {}),
      ...patch,
    };
    if (merged.unionType == null && merged.unionStatus == null) {
      delete nextUnionOverrides[unionKey];
    } else {
      nextUnionOverrides[unionKey] = merged;
    }

    void runRecompile({
      ...resolutions,
      unionOverrides: nextUnionOverrides,
    });
  };

  const handleTogglePerson = (tempId: string, included: boolean) => {
    const current = resolutions.skippedPersonTempIds ?? [];
    const nextSkippedPeople = included
      ? current.filter((id) => id !== tempId)
      : current.includes(tempId)
        ? current
        : [...current, tempId];

    void runRecompile({
      ...resolutions,
      skippedPersonTempIds: nextSkippedPeople,
    });
  };

  const handleToggleClaim = (claimId: string, included: boolean) => {
    const current = resolutions.skippedClaimIds ?? [];
    const nextSkippedClaims = included
      ? current.filter((id) => id !== claimId)
      : current.includes(claimId)
        ? current
        : [...current, claimId];

    void runRecompile({
      ...resolutions,
      skippedClaimIds: nextSkippedClaims,
    });
  };

  const handleApproveAll = async () => {
    if (
      !proposal ||
      proposal.unresolvedAmbiguityCount > 0 ||
      !hasMaterialDiffChanges(proposal.diff) ||
      isRecompiling ||
      isApplying ||
      isExtracting
    ) {
      return;
    }
    setApplyError(null);
    const safeResolutions: UserResolutions = {
      ...resolutions,
      anchorPersonId:
        proposal.anchorPersonId ?? resolutions.anchorPersonId ?? null,
    };
    try {
      await onApplyProposal({
        baseSnapshotId: proposal.baseSnapshotId,
        extraction: proposal.extraction,
        resolutions: safeResolutions,
        requestId: proposal.metrics?.requestId ?? null,
        promptVersion: proposal.metrics?.promptVersion ?? null,
      });
    } catch (error) {
      setApplyError(
        formatApiErrorMessage(
          error,
          "Could not save these relatives to your family tree.",
        ),
      );
    }
  };

  return (
    <div className="ft-modal-backdrop">
      <div
        className="ft-modal ft-note-import-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="note-import-modal-title"
      >
        <div className="ft-note-import-header">
          <h2 id="note-import-modal-title">Import from Notes (AI)</h2>
          <div className="ft-status-row" data-testid="ollama-status-banner">
            {statusLoading ? (
              <span className="ft-status-pill is-checking">
                Checking local AI...
              </span>
            ) : statusError ? (
              <span className="ft-status-pill is-error">AI check failed</span>
            ) : !status?.ollamaReachable ? (
              <span className="ft-status-pill is-error">Ollama off</span>
            ) : !status.modelAvailable ? (
              <span className="ft-status-pill is-warning">Model missing</span>
            ) : isWarmingUp ? (
              <span className="ft-status-pill is-warming">Warming up...</span>
            ) : (
              <span className="ft-status-pill is-ready">
                Ready ({status.modelConfigured})
              </span>
            )}
          </div>
        </div>

        <p className="ft-modal-subtitle">
          Paste notes in English or Tanglish. Local AI suggests relatives and
          you review every change before saving.
        </p>

        {!statusLoading && statusError ? (
          <div className="ft-inline-error" role="alert">
            <p>{statusError}</p>
            <button type="button" onClick={() => void probeStatus()}>
              Retry
            </button>
          </div>
        ) : null}

        {!statusLoading && !statusError && status && !status.ollamaReachable ? (
          <div className="ft-warning-callout" role="status">
            <p>
              {status.guidance ||
                "Local Ollama is not running. Start Ollama and click Retry, or add people manually."}
            </p>
            <button type="button" onClick={() => void probeStatus()}>
              Retry
            </button>
          </div>
        ) : null}

        {!statusLoading &&
        !statusError &&
        status &&
        status.ollamaReachable &&
        !status.modelAvailable ? (
          <div className="ft-warning-callout" role="status">
            <p>
              {status.guidance ||
                `Model not found locally. Run: ollama pull ${status.modelConfigured}`}
            </p>
            <button type="button" onClick={() => void probeStatus()}>
              Retry
            </button>
          </div>
        ) : null}

        {!statusLoading && !statusError && isWarmingUp ? (
          <div
            className="ft-info-callout"
            data-testid="ollama-warming-notice"
            role="status"
          >
            {status?.guidance ||
              "Warming up local AI model in the background. You can start typing your note now."}
          </div>
        ) : null}

        {showVramOffloadNotice ? (
          <div
            className="ft-warning-callout"
            data-testid="vram-offload-notice"
            role="status"
          >
            {vramWarning?.message ??
              "Part of the model is using system RAM instead of GPU memory, so extraction may take longer."}
          </div>
        ) : null}

        <div className="ft-note-import-inputs">
          <div className="ft-field">
            <label htmlFor="note-import-anchor">
              Who is speaking in this note? (Optional Anchor)
            </label>
            <select
              id="note-import-anchor"
              value={selectedAnchorId}
              disabled={isExtracting || isApplying}
              onChange={(event) => setSelectedAnchorId(event.target.value)}
            >
              <option value="">No anchor (Speaker / Self)</option>
              {nonPlaceholderPeople.map((person) => (
                <option key={person.id} value={person.id}>
                  {formatPersonOptionLabel(person)}
                </option>
              ))}
            </select>
          </div>

          <div className="ft-field">
            <label htmlFor="note-import-textarea">Family Notes</label>
            <textarea
              id="note-import-textarea"
              rows={5}
              placeholder="Example: My periyappa Muthu lives in Madurai. En chithi Kavitha has two kids."
              value={noteText}
              disabled={isExtracting || isApplying}
              onChange={(event) => setNoteText(event.target.value)}
            />
            <span className="ft-helper-text">
              {trimmedBytes} / {MAX_NOTE_BYTES} bytes
              {noteTooLong ? " — Please shorten your note to 8000 bytes or less." : ""}
            </span>
          </div>

          <div className="ft-note-import-extract-row">
            <button
              type="button"
              disabled={
                !isOllamaReady ||
                isWarmingUp ||
                statusLoading ||
                noteEmpty ||
                noteTooLong ||
                isExtracting ||
                isRecompiling ||
                isApplying
              }
              onClick={() => void handleExtract()}
            >
              {isExtracting ? "Extracting..." : "Extract Proposal"}
            </button>
          </div>
        </div>

        {extractError ? (
          <div className="ft-inline-error" role="alert">
            {extractError}
          </div>
        ) : null}

        {recompileError ? (
          <div className="ft-inline-error" role="alert">
            {recompileError}
          </div>
        ) : null}

        {applyError ? (
          <div className="ft-inline-error" role="alert">
            {applyError}
          </div>
        ) : null}

        {proposal ? (
          <DiffPreviewPanel
            proposal={proposal}
            existingPeople={people}
            resolutions={resolutions}
            isRecompiling={isRecompiling}
            isApplying={isApplying}
            onSelectAmbiguity={handleSelectAmbiguity}
            onTogglePerson={handleTogglePerson}
            onToggleClaim={handleToggleClaim}
            onChangeEntityLink={handleChangeEntityLink}
            onChangePersonOverride={handleChangePersonOverride}
            onChangeUnionOverride={handleChangeUnionOverride}
            onApproveAll={() => void handleApproveAll()}
            onRejectAll={() => void handleRejectAll()}
          />
        ) : (
          <div className="ft-modal-actions">
            <button
              type="button"
              disabled={isExtracting || isApplying}
              onClick={onClose}
            >
              Close
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
