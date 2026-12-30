import { useEffect, useMemo, useRef, useState } from "react";
import type {
  FamilyGraph,
  PartialDate,
  Person,
  PersonCreate,
  PersonUpdate,
  Union,
  UnionUpdate,
} from "../../api/client";
import { PartialDateInput } from "./PartialDateInput";
import {
  QuickActions,
  type AddChildParams,
  type AddParentsParams,
  type AddSiblingParams,
  type AddSpouseParams,
} from "./QuickActions";
import {
  normalizePartialDateDraft,
  validatePartialDateDraft,
} from "./dateValidation";
import {
  comparePeopleForPicker,
  formatPersonDisambiguator,
  matchesPersonQuery,
} from "../../utils/personDisplay";

export interface InspectorPanelProps {
  graph: FamilyGraph;
  selectedPersonId: string | null;
  selectedUnionId: string | null;
  anchorPersonId?: string | null;
  isCreatingPerson?: boolean;
  isDemoMode: boolean;
  isMutating: boolean;
  errorMessage: string | null;
  onDismissError: () => void;
  onCancelCreatePerson?: () => void;
  onCollapse?: () => void;
  onSetAnchorPerson?: (personId: string | null) => void;
  onSelectPerson: (personId: string) => void;
  onSelectUnion: (unionId: string) => void;
  onCreatePerson: (payload: PersonCreate) => Promise<void>;
  onUpdatePerson: (personId: string, payload: PersonUpdate) => Promise<void>;
  onUpdateUnion: (unionId: string, payload: UnionUpdate) => Promise<void>;
  onAddSpouse: (params: AddSpouseParams) => Promise<void>;
  onAddChild: (params: AddChildParams) => Promise<void>;
  onAddParents: (params: AddParentsParams) => Promise<void>;
  onAddSibling: (params: AddSiblingParams) => Promise<void>;
  onOpenMergeModal: (sourcePersonId: string) => void;
  onRequestDeletePerson: (personId: string) => void;
  onRequestDeleteUnion: (unionId: string) => void;
  onExitDemoMode?: () => void;
}

const MAX_ALIASES = 20;
const MAX_NAME_LEN = 120;
const MAX_NOTES_LEN = 4000;

const DEFAULT_PLACEHOLDER_NAMES = new Set([
  "Unknown Father",
  "Unknown Mother",
  "Unknown Parent",
]);

function formatBirthYearHint(person: Person | undefined): string | null {
  const bd = person?.birthDate;
  if (!bd || bd.year == null) {
    return null;
  }
  return bd.circa ? `c. ${bd.year}` : `b. ${bd.year}`;
}

function formatUnionSummary(
  union: Union,
  peopleById: Map<string, Person>,
  currentPersonId?: string,
): string {
  const partnerNames = union.partnerIds
    .filter((pid) => pid !== currentPersonId)
    .map((pid) => peopleById.get(pid)?.displayName ?? "Unknown");
  const label =
    partnerNames.length > 0
      ? `With ${partnerNames.join(" & ")}`
      : union.partnerIds
          .map((pid) => peopleById.get(pid)?.displayName ?? "Unknown")
          .join(" & ");
  return `${label || "Union"} (${union.unionType}, ${union.unionStatus})`;
}

interface UnionEditorProps {
  union: Union;
  allPeople: Person[];
  unions: Union[];
  peopleById: Map<string, Person>;
  isDemoMode: boolean;
  isMutating: boolean;
  onSelectPerson: (personId: string) => void;
  onUpdateUnion: (unionId: string, payload: UnionUpdate) => Promise<void>;
  onRequestDeleteUnion: (unionId: string) => void;
}

function formatParentNames(
  parentUnion: Union,
  peopleById: Map<string, Person>,
): string {
  const names = parentUnion.partnerIds.map(
    (pid) => peopleById.get(pid)?.displayName ?? "Unknown parent",
  );
  if (names.length === 1) {
    return names[0];
  }
  return names.join(" & ");
}

function UnionEditor({
  union,
  allPeople,
  unions,
  peopleById,
  isDemoMode,
  isMutating,
  onSelectPerson,
  onUpdateUnion,
  onRequestDeleteUnion,
}: UnionEditorProps) {
  const [unionType, setUnionType] = useState<Union["unionType"]>(union.unionType);
  const [unionStatus, setUnionStatus] = useState<Union["unionStatus"]>(
    union.unionStatus,
  );
  const [startDate, setStartDate] = useState<PartialDate | null>(
    union.startDate ?? null,
  );
  const [endDate, setEndDate] = useState<PartialDate | null>(
    union.endDate ?? null,
  );
  const [notes, setNotes] = useState<string>(union.notes ?? "");
  const [birthOrderKnown, setBirthOrderKnown] = useState<boolean>(
    union.birthOrderKnown,
  );
  const [childIds, setChildIds] = useState<string[]>(() => [
    ...(union.childIds ?? []),
  ]);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [linkQuery, setLinkQuery] = useState<string>("");
  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(
    null,
  );
  const [linkError, setLinkError] = useState<string | null>(null);

  useEffect(() => {
    setUnionType(union.unionType);
    setUnionStatus(union.unionStatus);
    setStartDate(union.startDate ?? null);
    setEndDate(union.endDate ?? null);
    setNotes(union.notes ?? "");
    setBirthOrderKnown(union.birthOrderKnown);
    setChildIds([...(union.childIds ?? [])]);
    setValidationError(null);
    setLinkQuery("");
    setSelectedCandidateId(null);
    setLinkError(null);
  }, [union]);

  const controlsDisabled = isDemoMode || isMutating;

  const parentUnionByChildId = useMemo(() => {
    const map = new Map<string, Union>();
    for (const u of unions) {
      if (u.id === union.id) continue;
      for (const cid of u.childIds ?? []) {
        if (!map.has(cid)) {
          map.set(cid, u);
        }
      }
    }
    return map;
  }, [unions, union.id]);

  const linkCandidates = useMemo(() => {
    const excluded = new Set<string>([
      ...union.partnerIds,
      ...childIds,
      ...(union.childIds ?? []),
    ]);
    return [...allPeople]
      .filter((p) => !excluded.has(p.id) && matchesPersonQuery(p, linkQuery))
      .sort(comparePeopleForPicker);
  }, [allPeople, union.partnerIds, union.childIds, childIds, linkQuery]);

  const selectedCandidate = useMemo(
    () =>
      selectedCandidateId
        ? peopleById.get(selectedCandidateId) ?? null
        : null,
    [peopleById, selectedCandidateId],
  );

  const selectedCandidateParentUnion = selectedCandidate
    ? parentUnionByChildId.get(selectedCandidate.id) ?? null
    : null;

  const moveChild = (index: number, delta: -1 | 1) => {
    const nextIndex = index + delta;
    if (nextIndex < 0 || nextIndex >= childIds.length) {
      return;
    }
    setChildIds((prev) => {
      const next = [...prev];
      const moved = next[index];
      next[index] = next[nextIndex];
      next[nextIndex] = moved;
      return next;
    });
  };

  const removeChild = (index: number) => {
    setChildIds((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleLinkChild = async (moveExisting: boolean) => {
    if (!selectedCandidate) {
      return;
    }
    setLinkError(null);
    const nextChildIds = [...(union.childIds ?? []), selectedCandidate.id];
    const payload: UnionUpdate = moveExisting
      ? { childIds: nextChildIds, moveExistingChildren: true }
      : { childIds: nextChildIds };
    try {
      await onUpdateUnion(union.id, payload);
      setLinkQuery("");
      setSelectedCandidateId(null);
    } catch (err) {
      setLinkError(
        err instanceof Error ? err.message : "Could not link existing child.",
      );
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setValidationError(null);

    const startErr = validatePartialDateDraft(startDate);
    if (startErr) {
      setValidationError(`Start date: ${startErr}`);
      return;
    }
    const endErr = validatePartialDateDraft(endDate);
    if (endErr) {
      setValidationError(`End date: ${endErr}`);
      return;
    }

    const trimmedNotes = notes.trim();
    if (trimmedNotes.length > MAX_NOTES_LEN) {
      setValidationError(`Notes must be at most ${MAX_NOTES_LEN} characters.`);
      return;
    }

    const payload: UnionUpdate = {
      unionType,
      unionStatus,
      startDate: normalizePartialDateDraft(startDate),
      endDate: normalizePartialDateDraft(endDate),
      notes: trimmedNotes.length > 0 ? trimmedNotes : null,
      birthOrderKnown,
      childIds: [...childIds],
    };

    try {
      await onUpdateUnion(union.id, payload);
    } catch (err) {
      setValidationError(
        err instanceof Error ? err.message : "Could not save union changes.",
      );
    }
  };

  return (
    <form className="ft-union-editor" onSubmit={handleSubmit} aria-label="Union Editor">
      <div className="ft-union-partners">
        <span className="ft-section-label">Partners:</span>
        <div className="ft-chip-list">
          {union.partnerIds.map((pid) => {
            const partner = peopleById.get(pid);
            return (
              <button
                key={pid}
                type="button"
                className="ft-link-chip"
                onClick={() => onSelectPerson(pid)}
              >
                {partner?.displayName ?? "Unknown partner"}
              </button>
            );
          })}
        </div>
      </div>

      <div className="ft-field">
        <label htmlFor={`union-${union.id}-type`}>Union Type</label>
        <select
          id={`union-${union.id}-type`}
          value={unionType}
          disabled={controlsDisabled}
          onChange={(event) =>
            setUnionType(event.target.value as Union["unionType"])
          }
        >
          <option value="marriage">Marriage</option>
          <option value="partnership">Partnership</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>

      <div className="ft-field">
        <label htmlFor={`union-${union.id}-status`}>Union Status</label>
        <select
          id={`union-${union.id}-status`}
          value={unionStatus}
          disabled={controlsDisabled}
          onChange={(event) =>
            setUnionStatus(event.target.value as Union["unionStatus"])
          }
        >
          <option value="active">Active</option>
          <option value="divorced">Divorced</option>
          <option value="widowed">Widowed</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>

      <PartialDateInput
        idPrefix={`union-${union.id}-start`}
        label="Start Date"
        value={startDate}
        disabled={controlsDisabled}
        onChange={setStartDate}
      />

      <PartialDateInput
        idPrefix={`union-${union.id}-end`}
        label="End Date"
        value={endDate}
        disabled={controlsDisabled}
        onChange={setEndDate}
      />

      <label
        className="ft-checkbox-label"
        htmlFor={`union-${union.id}-birth-order`}
      >
        <input
          id={`union-${union.id}-birth-order`}
          type="checkbox"
          checked={birthOrderKnown}
          disabled={controlsDisabled}
          onChange={(event) => setBirthOrderKnown(event.target.checked)}
        />
        <span>Birth order known (left-to-right)</span>
      </label>

      <div className="ft-children-order">
        <span className="ft-section-label">Children ({childIds.length})</span>
        {childIds.length === 0 ? (
          <p className="ft-helper-text">No children linked to this union.</p>
        ) : (
          <ol className="ft-children-list">
            {childIds.map((cid, index) => {
              const child = peopleById.get(cid);
              const birthYear = formatBirthYearHint(child);
              const childName = child?.displayName ?? "Unknown child";
              return (
                <li key={cid} className="ft-child-order-row">
                  <button
                    type="button"
                    className="ft-link-button"
                    onClick={() => onSelectPerson(cid)}
                  >
                    {childName}
                  </button>
                  {birthYear ? (
                    <span className="ft-birth-year-hint">({birthYear})</span>
                  ) : null}
                  <div className="ft-order-buttons">
                    <button
                      type="button"
                      aria-label={`Move ${childName} up`}
                      disabled={controlsDisabled || index === 0}
                      onClick={() => moveChild(index, -1)}
                    >
                      Move Up
                    </button>
                    <button
                      type="button"
                      aria-label={`Move ${childName} down`}
                      disabled={controlsDisabled || index === childIds.length - 1}
                      onClick={() => moveChild(index, 1)}
                    >
                      Move Down
                    </button>
                    <button
                      type="button"
                      aria-label={`Remove ${childName}`}
                      disabled={controlsDisabled}
                      onClick={() => removeChild(index)}
                    >
                      Remove
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
        {union.partnerIds.length === 1 && childIds.length === 0 ? (
          <p className="ft-inline-notice" role="status">
            Saving with 0 children will automatically remove this single-parent
            union.
          </p>
        ) : null}

        {!isDemoMode ? (
          <div className="ft-link-child-section">
            <div className="ft-field">
              <label htmlFor={`union-${union.id}-link-child-search`}>
                Link Existing Child
              </label>
              <input
                id={`union-${union.id}-link-child-search`}
                type="text"
                aria-label="Search existing child to link"
                placeholder="Filter people by name, alias, or place..."
                value={linkQuery}
                disabled={isMutating}
                onChange={(event) => {
                  setLinkQuery(event.target.value);
                  setLinkError(null);
                }}
              />
            </div>

            {linkCandidates.length === 0 ? (
              <p className="ft-helper-text">No matching people to link.</p>
            ) : (
              <ul
                className="ft-link-child-list"
                aria-label="Existing child candidates"
              >
                {linkCandidates.map((candidate) => {
                  const disambiguator = formatPersonDisambiguator(candidate);
                  const existingParentUnion = parentUnionByChildId.get(
                    candidate.id,
                  );
                  const isPicked = selectedCandidateId === candidate.id;
                  const parentTag = existingParentUnion
                    ? existingParentUnion.partnerIds.length === 1
                      ? `Solo parent: ${formatParentNames(existingParentUnion, peopleById)}`
                      : `Current parents: ${formatParentNames(existingParentUnion, peopleById)}`
                    : null;

                  return (
                    <li key={candidate.id}>
                      <button
                        type="button"
                        className={`ft-link-child-option${isPicked ? " is-selected" : ""}`}
                        disabled={isMutating}
                        onClick={() => {
                          setSelectedCandidateId(candidate.id);
                          setLinkError(null);
                        }}
                      >
                        <span>
                          <strong>{candidate.displayName}</strong>
                          {candidate.isPlaceholder ? (
                            <span className="ft-candidate-meta">
                              {" "}
                              (Placeholder)
                            </span>
                          ) : null}
                        </span>
                        {disambiguator ? (
                          <span className="ft-candidate-meta">
                            {disambiguator}
                          </span>
                        ) : null}
                        {parentTag ? (
                          <span className="ft-badge ft-badge-warning">
                            {parentTag}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}

            {selectedCandidate ? (
              selectedCandidateParentUnion ? (
                <div
                  className="ft-link-child-confirm ft-link-child-confirm-warn"
                  role="region"
                  aria-label="Move child confirmation"
                >
                  <p>
                    {selectedCandidate.displayName} is currently a child of{" "}
                    {formatParentNames(
                      selectedCandidateParentUnion,
                      peopleById,
                    )}
                    . Moving them here will detach them from that union
                    {selectedCandidateParentUnion.partnerIds.length === 1 &&
                    (selectedCandidateParentUnion.childIds ?? []).length === 1
                      ? " and remove that solo union because it has no other children."
                      : "."}
                  </p>
                  <div className="ft-link-child-actions">
                    <button
                      type="button"
                      className="ft-primary-btn"
                      disabled={isMutating}
                      onClick={() => void handleLinkChild(true)}
                    >
                      Move Child Here
                    </button>
                    <button
                      type="button"
                      disabled={isMutating}
                      onClick={() => {
                        setSelectedCandidateId(null);
                        setLinkError(null);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="ft-link-child-confirm">
                  <p>
                    Link <strong>{selectedCandidate.displayName}</strong> to
                    this union?
                  </p>
                  <div className="ft-link-child-actions">
                    <button
                      type="button"
                      className="ft-primary-btn"
                      disabled={isMutating}
                      onClick={() => void handleLinkChild(false)}
                    >
                      Link Child
                    </button>
                    <button
                      type="button"
                      disabled={isMutating}
                      onClick={() => {
                        setSelectedCandidateId(null);
                        setLinkError(null);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )
            ) : null}

            {linkError ? (
              <p className="ft-inline-error" role="alert">
                {linkError}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>

      <div className="ft-field">
        <label htmlFor={`union-${union.id}-notes`}>Union Notes</label>
        <textarea
          id={`union-${union.id}-notes`}
          rows={3}
          maxLength={MAX_NOTES_LEN}
          value={notes}
          disabled={controlsDisabled}
          onChange={(event) => setNotes(event.target.value)}
        />
      </div>

      {validationError ? (
        <p className="ft-inline-error" role="alert">
          {validationError}
        </p>
      ) : null}

      <div className="ft-form-actions">
        <button type="submit" disabled={controlsDisabled}>
          Save Union
        </button>
        <button
          type="button"
          className="ft-danger-button"
          disabled={controlsDisabled}
          onClick={() => onRequestDeleteUnion(union.id)}
        >
          Delete Union
        </button>
      </div>
    </form>
  );
}

export function InspectorPanel({
  graph,
  selectedPersonId,
  selectedUnionId,
  anchorPersonId = null,
  isCreatingPerson = false,
  isDemoMode,
  isMutating,
  errorMessage,
  onDismissError,
  onCancelCreatePerson,
  onCollapse,
  onSetAnchorPerson,
  onSelectPerson,
  onSelectUnion,
  onCreatePerson,
  onUpdatePerson,
  onUpdateUnion,
  onAddSpouse,
  onAddChild,
  onAddParents,
  onAddSibling,
  onOpenMergeModal,
  onRequestDeletePerson,
  onRequestDeleteUnion,
  onExitDemoMode,
}: InspectorPanelProps) {
  const people = useMemo(() => graph.people ?? [], [graph.people]);
  const unions = useMemo(() => graph.unions ?? [], [graph.unions]);

  const peopleById = useMemo(() => {
    const map = new Map<string, Person>();
    for (const p of people) {
      map.set(p.id, p);
    }
    return map;
  }, [people]);

  const selectedPerson = useMemo(
    () => (selectedPersonId ? peopleById.get(selectedPersonId) ?? null : null),
    [peopleById, selectedPersonId],
  );

  const selectedUnion = useMemo(
    () =>
      selectedUnionId
        ? unions.find((u) => u.id === selectedUnionId) ?? null
        : null,
    [unions, selectedUnionId],
  );

  const partnerUnions = useMemo(
    () =>
      selectedPerson
        ? unions.filter((u) => u.partnerIds.includes(selectedPerson.id))
        : [],
    [unions, selectedPerson],
  );

  // Person form state (shared cleanly between Create Mode and Edit Mode)
  const displayNameInputRef = useRef<HTMLInputElement | null>(null);
  const [displayName, setDisplayName] = useState<string>("");
  const [isPlaceholder, setIsPlaceholder] = useState<boolean>(false);
  const [gender, setGender] = useState<Person["gender"]>("unknown");
  const [aliases, setAliases] = useState<string[]>([]);
  const [aliasInput, setAliasInput] = useState<string>("");
  const [aliasError, setAliasError] = useState<string | null>(null);
  const [isLiving, setIsLiving] = useState<boolean | null>(null);
  const [birthDate, setBirthDate] = useState<PartialDate | null>(null);
  const [deathDate, setDeathDate] = useState<PartialDate | null>(null);
  const [livenessNotice, setLivenessNotice] = useState<string | null>(null);
  const [nativePlace, setNativePlace] = useState<string>("");
  const [notes, setNotes] = useState<string>("");
  const [formValidationError, setFormValidationError] = useState<string | null>(
    null,
  );
  const [activeSwitcherUnionId, setActiveSwitcherUnionId] = useState<
    string | null
  >(null);

  useEffect(() => {
    if (isCreatingPerson) {
      setDisplayName("");
      setIsPlaceholder(false);
      setGender("unknown");
      setAliases([]);
      setAliasInput("");
      setAliasError(null);
      setIsLiving(null);
      setBirthDate(null);
      setDeathDate(null);
      setLivenessNotice(null);
      setNativePlace("");
      setNotes("");
      setFormValidationError(null);
      return;
    }

    if (selectedPerson) {
      setDisplayName(selectedPerson.displayName);
      setIsPlaceholder(selectedPerson.isPlaceholder);
      setGender(selectedPerson.gender);
      setAliases([...(selectedPerson.aliases ?? [])]);
      setAliasInput("");
      setAliasError(null);
      setIsLiving(selectedPerson.isLiving ?? null);
      setBirthDate(selectedPerson.birthDate ?? null);
      setDeathDate(selectedPerson.deathDate ?? null);
      setLivenessNotice(null);
      setNativePlace(selectedPerson.nativePlace ?? "");
      setNotes(selectedPerson.notes ?? "");
      setFormValidationError(null);
    }
  }, [isCreatingPerson, selectedPerson]);

  useEffect(() => {
    if (isCreatingPerson || !selectedPerson?.id) {
      setActiveSwitcherUnionId(null);
      return;
    }

    setActiveSwitcherUnionId((prev) =>
      prev !== null && partnerUnions.some((u) => u.id === prev)
        ? prev
        : (partnerUnions[0]?.id ?? null),
    );
  }, [isCreatingPerson, selectedPerson?.id, partnerUnions]);

  const activeSwitcherUnion = useMemo(() => {
    if (partnerUnions.length === 0) {
      return null;
    }
    return (
      partnerUnions.find((u) => u.id === activeSwitcherUnionId) ??
      partnerUnions[0]
    );
  }, [partnerUnions, activeSwitcherUnionId]);

  const controlsDisabled = isDemoMode || isMutating;

  const handleSetLiveness = (nextStatus: boolean | null) => {
    if (nextStatus === true) {
      if (deathDate !== null) {
        setDeathDate(null);
        setLivenessNotice("Death date cleared because status was set to Living.");
      } else {
        setLivenessNotice(null);
      }
      setIsLiving(true);
      return;
    }

    if (nextStatus === null) {
      if (deathDate !== null) {
        setDeathDate(null);
        setLivenessNotice(
          "Death date cleared because status was set to Unknown.",
        );
      } else {
        setLivenessNotice(null);
      }
      setIsLiving(null);
      return;
    }

    setLivenessNotice(null);
    setIsLiving(false);
  };

  const handleDeathDateChange = (nextDate: PartialDate | null) => {
    setDeathDate(nextDate);
    if (nextDate !== null && isLiving === null) {
      setIsLiving(false);
      setLivenessNotice(null);
    }
  };

  const handleAddAlias = () => {
    setAliasError(null);
    const trimmed = aliasInput.trim();
    if (!trimmed) {
      return;
    }
    if (trimmed.length > MAX_NAME_LEN) {
      setAliasError(`Alias must be at most ${MAX_NAME_LEN} characters.`);
      return;
    }
    if (aliases.length >= MAX_ALIASES) {
      setAliasError(`At most ${MAX_ALIASES} aliases are allowed.`);
      return;
    }
    const lower = trimmed.toLowerCase();
    if (lower === displayName.trim().toLowerCase()) {
      setAliasError("Alias cannot match the person's display name.");
      return;
    }
    if (aliases.some((existing) => existing.toLowerCase() === lower)) {
      setAliasError("This alias is already listed.");
      return;
    }
    setAliases((prev) => [...prev, trimmed]);
    setAliasInput("");
  };

  const handleRemoveAlias = (indexToRemove: number) => {
    setAliasError(null);
    setAliases((prev) => prev.filter((_, idx) => idx !== indexToRemove));
  };

  const handlePromotePlaceholder = () => {
    setIsPlaceholder(false);
    setFormValidationError(null);
    if (DEFAULT_PLACEHOLDER_NAMES.has(displayName.trim())) {
      setDisplayName("");
    }
    displayNameInputRef.current?.focus();
  };

  const validateAndNormalizePersonForm = (): {
    error: string | null;
    trimmedName: string;
    normalizedBirth: PartialDate | null;
    normalizedDeath: PartialDate | null;
    trimmedPlace: string | null;
    trimmedNotes: string | null;
  } => {
    const trimmedName = displayName.trim();
    if (!isPlaceholder && !trimmedName) {
      return {
        error: "Display name is required for non-placeholder profiles.",
        trimmedName,
        normalizedBirth: null,
        normalizedDeath: null,
        trimmedPlace: null,
        trimmedNotes: null,
      };
    }
    if (trimmedName.length > MAX_NAME_LEN) {
      return {
        error: `Display name must be at most ${MAX_NAME_LEN} characters.`,
        trimmedName,
        normalizedBirth: null,
        normalizedDeath: null,
        trimmedPlace: null,
        trimmedNotes: null,
      };
    }

    const birthErr = validatePartialDateDraft(birthDate);
    if (birthErr) {
      return {
        error: `Birth date: ${birthErr}`,
        trimmedName,
        normalizedBirth: null,
        normalizedDeath: null,
        trimmedPlace: null,
        trimmedNotes: null,
      };
    }

    const effectiveDeath = isLiving === true ? null : deathDate;
    const deathErr = validatePartialDateDraft(effectiveDeath);
    if (deathErr) {
      return {
        error: `Death date: ${deathErr}`,
        trimmedName,
        normalizedBirth: null,
        normalizedDeath: null,
        trimmedPlace: null,
        trimmedNotes: null,
      };
    }

    const rawPlace = nativePlace.trim();
    if (rawPlace.length > MAX_NAME_LEN) {
      return {
        error: `Native Place (Ooru) must be at most ${MAX_NAME_LEN} characters.`,
        trimmedName,
        normalizedBirth: null,
        normalizedDeath: null,
        trimmedPlace: null,
        trimmedNotes: null,
      };
    }

    const rawNotes = notes.trim();
    if (rawNotes.length > MAX_NOTES_LEN) {
      return {
        error: `Notes must be at most ${MAX_NOTES_LEN} characters.`,
        trimmedName,
        normalizedBirth: null,
        normalizedDeath: null,
        trimmedPlace: null,
        trimmedNotes: null,
      };
    }

    return {
      error: null,
      trimmedName,
      normalizedBirth: normalizePartialDateDraft(birthDate),
      normalizedDeath:
        isLiving === true ? null : normalizePartialDateDraft(effectiveDeath),
      trimmedPlace: rawPlace.length > 0 ? rawPlace : null,
      trimmedNotes: rawNotes.length > 0 ? rawNotes : null,
    };
  };

  const handleSubmitPerson = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormValidationError(null);

    const validated = validateAndNormalizePersonForm();
    if (validated.error) {
      setFormValidationError(validated.error);
      return;
    }

    const effectiveLiving =
      validated.normalizedDeath !== null ? false : isLiving;

    if (isCreatingPerson) {
      const createPayload: PersonCreate = {
        displayName:
          validated.trimmedName.length > 0 ? validated.trimmedName : null,
        aliases: [...aliases],
        isPlaceholder,
        gender,
        birthDate: validated.normalizedBirth,
        deathDate: isLiving === true ? null : validated.normalizedDeath,
        isLiving: effectiveLiving,
        nativePlace: validated.trimmedPlace,
        notes: validated.trimmedNotes,
      };
      try {
        await onCreatePerson(createPayload);
      } catch (err) {
        setFormValidationError(
          err instanceof Error ? err.message : "Could not create person.",
        );
      }
      return;
    }

    if (!selectedPerson) {
      return;
    }

    // PersonUpdate nullability contract:
    // ONLY birthDate, deathDate, isLiving, nativePlace, notes may be null.
    // Never send null for isPlaceholder, gender, aliases, or non-placeholder displayName.
    const updatePayload: PersonUpdate = {
      aliases: [...aliases],
      isPlaceholder,
      gender,
      birthDate: validated.normalizedBirth,
      deathDate: isLiving === true ? null : validated.normalizedDeath,
      isLiving: effectiveLiving,
      nativePlace: validated.trimmedPlace,
      notes: validated.trimmedNotes,
    };

    if (validated.trimmedName.length > 0) {
      updatePayload.displayName = validated.trimmedName;
    }

    try {
      await onUpdatePerson(selectedPerson.id, updatePayload);
    } catch (err) {
      setFormValidationError(
        err instanceof Error ? err.message : "Could not save changes.",
      );
    }
  };

  return (
    <aside className="ft-inspector-panel" aria-label="Inspector Panel">
      <div className="ft-inspector-header">
        <span className="ft-inspector-title">Inspector</span>
        {onCollapse ? (
          <button
            type="button"
            className="ft-inspector-collapse-btn"
            aria-label="Hide Inspector"
            aria-expanded="true"
            data-testid="inspector-collapse-btn"
            onClick={onCollapse}
          >
            Hide Inspector
          </button>
        ) : null}
      </div>
      {isDemoMode ? (
        <div className="ft-demo-readonly-notice" role="status">
          <span>Demo Mode is read-only. Changes are disabled.</span>
          {onExitDemoMode ? (
            <button type="button" onClick={onExitDemoMode}>
              Exit Demo to Edit
            </button>
          ) : null}
        </div>
      ) : null}

      {errorMessage ? (
        <div className="ft-error-banner" role="alert">
          <span>{errorMessage}</span>
          <button
            type="button"
            aria-label="Dismiss error"
            onClick={onDismissError}
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {!isCreatingPerson && !selectedPerson && !selectedUnion ? (
        <div className="ft-inspector-empty">
          <p>
            Select a person or union on the tree to view or edit details, or
            click + Add Person.
          </p>
        </div>
      ) : null}

      {!isCreatingPerson && selectedUnion ? (
        <section className="ft-inspector-section">
          <h2>Union Inspector</h2>
          <UnionEditor
            union={selectedUnion}
            allPeople={people}
            unions={unions}
            peopleById={peopleById}
            isDemoMode={isDemoMode}
            isMutating={isMutating}
            onSelectPerson={onSelectPerson}
            onUpdateUnion={onUpdateUnion}
            onRequestDeleteUnion={onRequestDeleteUnion}
          />
        </section>
      ) : null}

      {(isCreatingPerson || selectedPerson) ? (
        <section className="ft-inspector-section">
          <h2>{isCreatingPerson ? "Add Person" : "Person Inspector"}</h2>

          {!isCreatingPerson &&
          selectedPerson?.isPlaceholder === true &&
          !isDemoMode ? (
            <div className="ft-placeholder-banner" role="region" aria-label="Placeholder profile notice">
              <p>Unknown / Placeholder profile</p>
              <div className="ft-banner-actions">
                <button
                  type="button"
                  disabled={isMutating}
                  onClick={handlePromotePlaceholder}
                >
                  Promote to Named Profile
                </button>
                <button
                  type="button"
                  disabled={isMutating}
                  onClick={() => onOpenMergeModal(selectedPerson.id)}
                >
                  Merge with Existing
                </button>
              </div>
            </div>
          ) : null}

          <form onSubmit={handleSubmitPerson}>
            <div className="ft-field">
              <label htmlFor="person-display-name">Display Name</label>
              <input
                ref={displayNameInputRef}
                id="person-display-name"
                type="text"
                maxLength={MAX_NAME_LEN}
                value={displayName}
                disabled={controlsDisabled}
                placeholder={
                  isPlaceholder
                    ? "Optional placeholder label"
                    : "e.g. R. Senthil"
                }
                onChange={(event) => setDisplayName(event.target.value)}
              />
            </div>

            <label className="ft-checkbox-label" htmlFor="person-is-placeholder">
              <input
                id="person-is-placeholder"
                type="checkbox"
                checked={isPlaceholder}
                disabled={controlsDisabled}
                onChange={(event) => setIsPlaceholder(event.target.checked)}
              />
              <span>Unknown / Placeholder profile</span>
            </label>

            <div className="ft-field">
              <label htmlFor="person-gender">Gender</label>
              <select
                id="person-gender"
                value={gender}
                disabled={controlsDisabled}
                onChange={(event) =>
                  setGender(event.target.value as Person["gender"])
                }
              >
                <option value="unknown">Unknown</option>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="non_binary">Non-binary</option>
              </select>
            </div>

            <div className="ft-field">
              <label htmlFor="person-alias-input">Aliases / Pet Names</label>
              <div className="ft-alias-input-row">
                <input
                  id="person-alias-input"
                  type="text"
                  maxLength={MAX_NAME_LEN}
                  value={aliasInput}
                  disabled={controlsDisabled}
                  placeholder="e.g. Kutty, Ammu"
                  onChange={(event) => {
                    setAliasInput(event.target.value);
                    setAliasError(null);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      handleAddAlias();
                    }
                  }}
                />
                <button
                  type="button"
                  disabled={controlsDisabled}
                  onClick={handleAddAlias}
                >
                  Add Alias
                </button>
              </div>
              {aliasError ? (
                <p className="ft-inline-error" role="alert">
                  {aliasError}
                </p>
              ) : null}
              {aliases.length > 0 ? (
                <ul className="ft-alias-chips" aria-label="Aliases">
                  {aliases.map((alias, index) => (
                    <li key={alias} className="ft-chip">
                      <span>{alias}</span>
                      <button
                        type="button"
                        aria-label={`Remove alias ${alias}`}
                        disabled={controlsDisabled}
                        onClick={() => handleRemoveAlias(index)}
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>

            <fieldset className="ft-liveness-fieldset">
              <legend>Life Status</legend>
              <div
                className="ft-liveness-group"
                role="group"
                aria-label="Life Status"
              >
                <button
                  type="button"
                  aria-pressed={isLiving === true}
                  disabled={controlsDisabled}
                  onClick={() => handleSetLiveness(true)}
                >
                  Living
                </button>
                <button
                  type="button"
                  aria-pressed={isLiving === false}
                  disabled={controlsDisabled}
                  onClick={() => handleSetLiveness(false)}
                >
                  Deceased
                </button>
                <button
                  type="button"
                  aria-pressed={isLiving === null}
                  disabled={controlsDisabled}
                  onClick={() => handleSetLiveness(null)}
                >
                  Unknown
                </button>
              </div>
              {livenessNotice ? (
                <p className="ft-inline-notice" role="status">
                  {livenessNotice}
                </p>
              ) : null}
            </fieldset>

            <PartialDateInput
              idPrefix="person-birth"
              label="Birth Date"
              value={birthDate}
              disabled={controlsDisabled}
              onChange={setBirthDate}
            />

            <PartialDateInput
              idPrefix="person-death"
              label="Death Date"
              value={deathDate}
              disabled={controlsDisabled || isLiving === true}
              helperText={
                isLiving === true
                  ? "Disabled while status is set to Living."
                  : undefined
              }
              onChange={handleDeathDateChange}
            />

            <div className="ft-field">
              <label htmlFor="person-native-place">Native Place (Ooru)</label>
              <input
                id="person-native-place"
                type="text"
                maxLength={MAX_NAME_LEN}
                value={nativePlace}
                disabled={controlsDisabled}
                placeholder="e.g. Marudham"
                onChange={(event) => setNativePlace(event.target.value)}
              />
            </div>

            <div className="ft-field">
              <label htmlFor="person-notes">Notes</label>
              <textarea
                id="person-notes"
                rows={3}
                maxLength={MAX_NOTES_LEN}
                value={notes}
                disabled={controlsDisabled}
                onChange={(event) => setNotes(event.target.value)}
              />
            </div>

            {formValidationError ? (
              <p className="ft-inline-error" role="alert">
                {formValidationError}
              </p>
            ) : null}

            <div className="ft-form-actions">
              <button type="submit" disabled={controlsDisabled}>
                {isCreatingPerson ? "Create Person" : "Save Changes"}
              </button>
              {isCreatingPerson && onCancelCreatePerson ? (
                <button type="button" onClick={onCancelCreatePerson}>
                  Cancel
                </button>
              ) : null}
            </div>
          </form>

          {!isCreatingPerson && selectedPerson ? (
            <>
              <div className="ft-secondary-actions">
                <button
                  type="button"
                  disabled={false}
                  aria-pressed={anchorPersonId === selectedPerson.id}
                  onClick={() =>
                    onSetAnchorPerson?.(
                      anchorPersonId === selectedPerson.id
                        ? null
                        : selectedPerson.id,
                    )
                  }
                >
                  {anchorPersonId === selectedPerson.id
                    ? "Clear Anchor"
                    : "Set as Anchor"}
                </button>
                <button
                  type="button"
                  disabled={controlsDisabled}
                  onClick={() => onOpenMergeModal(selectedPerson.id)}
                >
                  Merge Duplicate
                </button>
                <button
                  type="button"
                  className="ft-danger-button"
                  disabled={controlsDisabled}
                  onClick={() => onRequestDeletePerson(selectedPerson.id)}
                >
                  Delete Person
                </button>
              </div>

              <QuickActions
                anchorPersonId={selectedPerson.id}
                graph={graph}
                isDemoMode={isDemoMode}
                isMutating={isMutating}
                onAddSpouse={onAddSpouse}
                onAddChild={onAddChild}
                onAddParents={onAddParents}
                onAddSibling={onAddSibling}
              />

              {partnerUnions.length > 0 && activeSwitcherUnion ? (
                <section
                  className="ft-person-unions"
                  aria-label="Partner Unions"
                >
                  <h3>Partner Unions ({partnerUnions.length})</h3>
                  <div className="ft-union-switcher">
                    <label htmlFor="person-union-switcher">Select Union</label>
                    <select
                      id="person-union-switcher"
                      value={activeSwitcherUnion.id}
                      onChange={(event) => {
                        const nextId = event.target.value;
                        setActiveSwitcherUnionId(nextId);
                      }}
                    >
                      {partnerUnions.map((union) => (
                        <option key={union.id} value={union.id}>
                          {formatUnionSummary(
                            union,
                            peopleById,
                            selectedPerson.id,
                          )}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => onSelectUnion(activeSwitcherUnion.id)}
                    >
                      Focus Union
                    </button>
                  </div>
                  <UnionEditor
                    union={activeSwitcherUnion}
                    allPeople={people}
                    unions={unions}
                    peopleById={peopleById}
                    isDemoMode={isDemoMode}
                    isMutating={isMutating}
                    onSelectPerson={onSelectPerson}
                    onUpdateUnion={onUpdateUnion}
                    onRequestDeleteUnion={onRequestDeleteUnion}
                  />
                </section>
              ) : null}
            </>
          ) : null}
        </section>
      ) : null}
    </aside>
  );
}
