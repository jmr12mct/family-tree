import { useEffect, useMemo, useState } from "react";
import type {
  FamilyGraph,
  PartialDate,
  Person,
  PersonCreate,
  Union,
  UnionCreate,
} from "../../api/client";
import { PartialDateInput } from "./PartialDateInput";
import { normalizePartialDateDraft, validatePartialDateDraft } from "./dateValidation";

export interface QuickAddPersonInput {
  displayName?: string | null;
  gender: PersonCreate["gender"];
  isPlaceholder: boolean;
  nativePlace?: string | null;
  birthDate?: PartialDate | null;
  isLiving?: boolean | null;
}

export interface AddSpouseParams {
  anchorPersonId: string;
  partner: QuickAddPersonInput;
  unionType: UnionCreate["unionType"];
  unionStatus: UnionCreate["unionStatus"];
  existingPartnerId?: string;
}

export interface AddChildParams {
  anchorPersonId: string;
  targetUnionId?: string;
  child: QuickAddPersonInput;
}

export interface AddParentsParams {
  childPersonId: string;
  usePlaceholders: boolean;
  parentOne: QuickAddPersonInput;
  parentTwo?: QuickAddPersonInput | null;
}

export interface AddSiblingParams {
  anchorPersonId: string;
  sibling: QuickAddPersonInput;
}

export interface QuickActionsProps {
  anchorPersonId: string;
  graph: FamilyGraph;
  isDemoMode: boolean;
  isMutating: boolean;
  onAddSpouse: (params: AddSpouseParams) => Promise<void>;
  onAddChild: (params: AddChildParams) => Promise<void>;
  onAddParents: (params: AddParentsParams) => Promise<void>;
  onAddSibling: (params: AddSiblingParams) => Promise<void>;
}

type ActionKind = "spouse" | "child" | "parents" | "sibling" | null;

interface PersonDraftState {
  displayName: string;
  gender: PersonCreate["gender"];
  isPlaceholder: boolean;
  nativePlace: string;
  birthDate: PartialDate | null;
  isLiving: boolean | null;
}

function emptyPersonDraft(
  overrides: Partial<PersonDraftState> = {},
): PersonDraftState {
  return {
    displayName: "",
    gender: "unknown",
    isPlaceholder: false,
    nativePlace: "",
    birthDate: null,
    isLiving: null,
    ...overrides,
  };
}

function toQuickAddInput(draft: PersonDraftState): QuickAddPersonInput {
  const trimmedName = draft.displayName.trim();
  const trimmedPlace = draft.nativePlace.trim();
  return {
    displayName: trimmedName.length > 0 ? trimmedName : null,
    gender: draft.gender,
    isPlaceholder: draft.isPlaceholder,
    nativePlace: trimmedPlace.length > 0 ? trimmedPlace : null,
    birthDate: normalizePartialDateDraft(draft.birthDate),
    isLiving: draft.isLiving,
  };
}

function filterPartnerCandidates(candidates: Person[], filterText: string): Person[] {
  const query = filterText.trim().toLowerCase();
  if (!query) {
    return candidates;
  }
  return candidates.filter((p) => {
    if (p.displayName.toLowerCase().includes(query)) {
      return true;
    }
    return (p.aliases ?? []).some((alias) => alias.toLowerCase().includes(query));
  });
}

function formatUnionOptionLabel(
  union: Union,
  anchorPersonId: string,
  peopleById: Map<string, Person>,
): string {
  const otherPartnerIds = union.partnerIds.filter((pid) => pid !== anchorPersonId);
  if (otherPartnerIds.length === 0) {
    return `Solo union (${union.unionType}, ${union.unionStatus})`;
  }
  const partnerNames = otherPartnerIds.map(
    (pid) => peopleById.get(pid)?.displayName ?? "Unknown partner",
  );
  return `With ${partnerNames.join(" & ")} (${union.unionType}, ${union.unionStatus})`;
}

export function QuickActions({
  anchorPersonId,
  graph,
  isDemoMode,
  isMutating,
  onAddSpouse,
  onAddChild,
  onAddParents,
  onAddSibling,
}: QuickActionsProps) {
  const people = useMemo(() => graph.people ?? [], [graph.people]);
  const unions = useMemo(() => graph.unions ?? [], [graph.unions]);

  const peopleById = useMemo(() => {
    const map = new Map<string, Person>();
    for (const p of people) {
      map.set(p.id, p);
    }
    return map;
  }, [people]);

  const hasParentUnion = useMemo(
    () => unions.some((u) => (u.childIds ?? []).includes(anchorPersonId)),
    [unions, anchorPersonId],
  );

  const partnerUnions = useMemo(
    () => unions.filter((u) => u.partnerIds.includes(anchorPersonId)),
    [unions, anchorPersonId],
  );

  // Exclude ONLY anchorPersonId (self); rely on backend validation for sibling/ancestor checks.
  const existingPartnerCandidates = useMemo(
    () => people.filter((p) => p.id !== anchorPersonId),
    [people, anchorPersonId],
  );

  const [activeAction, setActiveAction] = useState<ActionKind>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Spouse state
  const [spouseMode, setSpouseMode] = useState<"new" | "existing">("new");
  const [spouseDraft, setSpouseDraft] = useState<PersonDraftState>(() => emptyPersonDraft());
  const [existingPartnerId, setExistingPartnerId] = useState<string>("");
  const [partnerFilter, setPartnerFilter] = useState<string>("");
  const [unionType, setUnionType] = useState<UnionCreate["unionType"]>("marriage");
  const [unionStatus, setUnionStatus] = useState<UnionCreate["unionStatus"]>("active");

  // Child state
  const [targetUnionId, setTargetUnionId] = useState<string>("");
  const [childDraft, setChildDraft] = useState<PersonDraftState>(() => emptyPersonDraft());

  // Parents state
  const [usePlaceholders, setUsePlaceholders] = useState<boolean>(false);
  const [includeSecondParent, setIncludeSecondParent] = useState<boolean>(true);
  const [parentOneDraft, setParentOneDraft] = useState<PersonDraftState>(() =>
    emptyPersonDraft({ gender: "male" }),
  );
  const [parentTwoDraft, setParentTwoDraft] = useState<PersonDraftState>(() =>
    emptyPersonDraft({ gender: "female" }),
  );

  // Sibling state
  const [siblingDraft, setSiblingDraft] = useState<PersonDraftState>(() => emptyPersonDraft());

  useEffect(() => {
    setActiveAction(null);
    setFormError(null);
  }, [anchorPersonId]);

  const filteredExistingPartners = useMemo(
    () => filterPartnerCandidates(existingPartnerCandidates, partnerFilter),
    [existingPartnerCandidates, partnerFilter],
  );

  const effectiveExistingPartnerId = useMemo(
    () =>
      filteredExistingPartners.some((p) => p.id === existingPartnerId)
        ? existingPartnerId
        : (filteredExistingPartners[0]?.id ?? ""),
    [filteredExistingPartners, existingPartnerId],
  );

  const openAction = (kind: Exclude<ActionKind, null>) => {
    setFormError(null);
    setActiveAction(kind);
    if (kind === "spouse") {
      setSpouseMode("new");
      setSpouseDraft(emptyPersonDraft());
      setPartnerFilter("");
      setExistingPartnerId(existingPartnerCandidates[0]?.id ?? "");
      setUnionType("marriage");
      setUnionStatus("active");
    } else if (kind === "child") {
      setChildDraft(emptyPersonDraft());
      setTargetUnionId(partnerUnions[0]?.id ?? "");
    } else if (kind === "parents") {
      setUsePlaceholders(false);
      setIncludeSecondParent(true);
      setParentOneDraft(emptyPersonDraft({ gender: "male" }));
      setParentTwoDraft(emptyPersonDraft({ gender: "female" }));
    } else if (kind === "sibling") {
      setSiblingDraft(emptyPersonDraft());
    }
  };

  const handleTogglePlaceholders = (checked: boolean) => {
    setUsePlaceholders(checked);
    setFormError(null);
    if (checked) {
      setParentOneDraft((prev) => ({
        ...prev,
        isPlaceholder: true,
        gender: "male",
        displayName: prev.displayName.trim() || "Unknown Father",
      }));
      setParentTwoDraft((prev) => ({
        ...prev,
        isPlaceholder: true,
        gender: "female",
        displayName: prev.displayName.trim() || "Unknown Mother",
      }));
    } else {
      setParentOneDraft((prev) => ({
        ...prev,
        isPlaceholder: false,
        displayName: prev.displayName === "Unknown Father" ? "" : prev.displayName,
      }));
      setParentTwoDraft((prev) => ({
        ...prev,
        isPlaceholder: false,
        displayName: prev.displayName === "Unknown Mother" ? "" : prev.displayName,
      }));
    }
  };

  const validatePersonDraft = (
    draft: PersonDraftState,
    roleLabel: string,
  ): string | null => {
    if (!draft.isPlaceholder && !draft.displayName.trim()) {
      return `${roleLabel} name is required unless marked as placeholder.`;
    }
    const dateErr = validatePartialDateDraft(draft.birthDate);
    if (dateErr) {
      return `${roleLabel} birth date: ${dateErr}`;
    }
    return null;
  };

  const handleSubmitSpouse = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);

    if (spouseMode === "existing") {
      const selected = filteredExistingPartners.find(
        (p) => p.id === effectiveExistingPartnerId,
      );
      if (!selected) {
        setFormError("Please select an existing person.");
        return;
      }
      try {
        await onAddSpouse({
          anchorPersonId,
          existingPartnerId: selected.id,
          partner: {
            displayName: selected.displayName,
            gender: selected.gender,
            isPlaceholder: selected.isPlaceholder,
            nativePlace: selected.nativePlace ?? null,
            birthDate: selected.birthDate ?? null,
            isLiving: selected.isLiving ?? null,
          },
          unionType,
          unionStatus,
        });
        setActiveAction(null);
      } catch (err) {
        setFormError(err instanceof Error ? err.message : "Could not add spouse or partner.");
      }
      return;
    }

    const err = validatePersonDraft(spouseDraft, "Partner");
    if (err) {
      setFormError(err);
      return;
    }
    try {
      await onAddSpouse({
        anchorPersonId,
        partner: toQuickAddInput(spouseDraft),
        unionType,
        unionStatus,
      });
      setActiveAction(null);
    } catch (submitErr) {
      setFormError(
        submitErr instanceof Error ? submitErr.message : "Could not add spouse or partner.",
      );
    }
  };

  const handleSubmitChild = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);

    const err = validatePersonDraft(childDraft, "Child");
    if (err) {
      setFormError(err);
      return;
    }

    try {
      await onAddChild({
        anchorPersonId,
        targetUnionId: targetUnionId || undefined,
        child: toQuickAddInput(childDraft),
      });
      setActiveAction(null);
    } catch (submitErr) {
      setFormError(
        submitErr instanceof Error ? submitErr.message : "Could not add child.",
      );
    }
  };

  const handleSubmitParents = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);

    const p1Err = validatePersonDraft(parentOneDraft, "First parent");
    if (p1Err) {
      setFormError(p1Err);
      return;
    }
    if (includeSecondParent) {
      const p2Err = validatePersonDraft(parentTwoDraft, "Second parent");
      if (p2Err) {
        setFormError(p2Err);
        return;
      }
    }

    try {
      await onAddParents({
        childPersonId: anchorPersonId,
        usePlaceholders,
        parentOne: toQuickAddInput(parentOneDraft),
        parentTwo: includeSecondParent ? toQuickAddInput(parentTwoDraft) : null,
      });
      setActiveAction(null);
    } catch (submitErr) {
      setFormError(
        submitErr instanceof Error ? submitErr.message : "Could not add parents.",
      );
    }
  };

  const handleSubmitSibling = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);

    const err = validatePersonDraft(siblingDraft, "Sibling");
    if (err) {
      setFormError(err);
      return;
    }

    try {
      await onAddSibling({
        anchorPersonId,
        sibling: toQuickAddInput(siblingDraft),
      });
      setActiveAction(null);
    } catch (submitErr) {
      setFormError(
        submitErr instanceof Error ? submitErr.message : "Could not add sibling.",
      );
    }
  };

  const renderPersonMiniFields = (
    prefix: string,
    draft: PersonDraftState,
    setDraft: (next: PersonDraftState) => void,
    hidePlaceholderToggle = false,
  ) => (
    <div className="ft-quick-person-fields">
      <div className="ft-field">
        <label htmlFor={`${prefix}-name`}>Name</label>
        <input
          id={`${prefix}-name`}
          type="text"
          maxLength={120}
          value={draft.displayName}
          disabled={isDemoMode || isMutating}
          placeholder={draft.isPlaceholder ? "Optional placeholder label" : "Full name"}
          onChange={(event) => setDraft({ ...draft, displayName: event.target.value })}
        />
      </div>

      {!hidePlaceholderToggle ? (
        <label className="ft-checkbox-label" htmlFor={`${prefix}-placeholder`}>
          <input
            id={`${prefix}-placeholder`}
            type="checkbox"
            checked={draft.isPlaceholder}
            disabled={isDemoMode || isMutating}
            onChange={(event) =>
              setDraft({ ...draft, isPlaceholder: event.target.checked })
            }
          />
          <span>Unknown / Placeholder person</span>
        </label>
      ) : null}

      <div className="ft-field">
        <label htmlFor={`${prefix}-gender`}>Gender</label>
        <select
          id={`${prefix}-gender`}
          value={draft.gender}
          disabled={isDemoMode || isMutating}
          onChange={(event) =>
            setDraft({
              ...draft,
              gender: event.target.value as PersonCreate["gender"],
            })
          }
        >
          <option value="unknown">Unknown</option>
          <option value="male">Male</option>
          <option value="female">Female</option>
          <option value="non_binary">Non-binary</option>
        </select>
      </div>

      <div className="ft-field">
        <label htmlFor={`${prefix}-place`}>Native Place (Ooru)</label>
        <input
          id={`${prefix}-place`}
          type="text"
          maxLength={120}
          value={draft.nativePlace}
          disabled={isDemoMode || isMutating}
          onChange={(event) => setDraft({ ...draft, nativePlace: event.target.value })}
        />
      </div>

      <PartialDateInput
        idPrefix={`${prefix}-birth`}
        label="Birth date"
        value={draft.birthDate}
        disabled={isDemoMode || isMutating}
        onChange={(nextDate) => setDraft({ ...draft, birthDate: nextDate })}
      />
    </div>
  );

  const controlsDisabled = isDemoMode || isMutating;

  return (
    <section className="ft-quick-actions" aria-label="Quick Actions">
      <h3>Quick Actions</h3>
      <div className="ft-quick-actions-grid">
        <button
          type="button"
          disabled={controlsDisabled}
          onClick={() => openAction("spouse")}
        >
          Add Spouse/Partner
        </button>
        <button
          type="button"
          disabled={controlsDisabled}
          onClick={() => openAction("child")}
        >
          Add Child
        </button>
        <button
          type="button"
          disabled={controlsDisabled || hasParentUnion}
          onClick={() => openAction("parents")}
        >
          Add Parents
        </button>
        <button
          type="button"
          disabled={controlsDisabled}
          onClick={() => openAction("sibling")}
        >
          Add Sibling
        </button>
      </div>

      {hasParentUnion ? (
        <p className="ft-helper-text">Parent union already exists</p>
      ) : null}

      {activeAction === "spouse" ? (
        <form className="ft-quick-form" onSubmit={handleSubmitSpouse}>
          <h4>Add Spouse/Partner</h4>
          <div className="ft-toggle-row" role="group" aria-label="Partner mode">
            <button
              type="button"
              aria-pressed={spouseMode === "new"}
              onClick={() => {
                setSpouseMode("new");
                setFormError(null);
              }}
            >
              New Person
            </button>
            <button
              type="button"
              aria-pressed={spouseMode === "existing"}
              disabled={existingPartnerCandidates.length === 0}
              onClick={() => {
                setSpouseMode("existing");
                setFormError(null);
              }}
            >
              Existing Person
            </button>
          </div>

          {spouseMode === "existing" ? (
            <div className="ft-field">
              <label htmlFor="qa-partner-filter">Filter existing people</label>
              <input
                id="qa-partner-filter"
                type="text"
                placeholder="Search by name or alias..."
                value={partnerFilter}
                disabled={controlsDisabled}
                onChange={(event) => {
                  const nextFilter = event.target.value;
                  setPartnerFilter(nextFilter);
                  const nextFiltered = filterPartnerCandidates(
                    existingPartnerCandidates,
                    nextFilter,
                  );
                  if (!nextFiltered.some((p) => p.id === existingPartnerId)) {
                    setExistingPartnerId(nextFiltered[0]?.id ?? "");
                  }
                }}
              />
              <label htmlFor="qa-existing-partner">Select existing person</label>
              <select
                id="qa-existing-partner"
                value={effectiveExistingPartnerId}
                disabled={controlsDisabled}
                onChange={(event) => setExistingPartnerId(event.target.value)}
              >
                {filteredExistingPartners.length === 0 ? (
                  <option value="">No matching people</option>
                ) : (
                  filteredExistingPartners.map((person) => (
                    <option key={person.id} value={person.id}>
                      {person.displayName}
                      {person.nativePlace ? ` (${person.nativePlace})` : ""}
                    </option>
                  ))
                )}
              </select>
            </div>
          ) : (
            renderPersonMiniFields("qa-spouse", spouseDraft, setSpouseDraft)
          )}

          <div className="ft-field">
            <label htmlFor="qa-union-type">Union Type</label>
            <select
              id="qa-union-type"
              value={unionType}
              disabled={controlsDisabled}
              onChange={(event) =>
                setUnionType(event.target.value as UnionCreate["unionType"])
              }
            >
              <option value="marriage">Marriage</option>
              <option value="partnership">Partnership</option>
              <option value="unknown">Unknown</option>
            </select>
          </div>

          <div className="ft-field">
            <label htmlFor="qa-union-status">Union Status</label>
            <select
              id="qa-union-status"
              value={unionStatus}
              disabled={controlsDisabled}
              onChange={(event) =>
                setUnionStatus(event.target.value as UnionCreate["unionStatus"])
              }
            >
              <option value="active">Active</option>
              <option value="divorced">Divorced</option>
              <option value="widowed">Widowed</option>
              <option value="unknown">Unknown</option>
            </select>
          </div>

          {formError ? (
            <p className="ft-inline-error" role="alert">
              {formError}
            </p>
          ) : null}

          <div className="ft-form-actions">
            <button
              type="submit"
              disabled={
                controlsDisabled ||
                (spouseMode === "existing" && filteredExistingPartners.length === 0)
              }
            >
              Confirm Add Spouse/Partner
            </button>
            <button type="button" onClick={() => setActiveAction(null)}>
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {activeAction === "child" ? (
        <form className="ft-quick-form" onSubmit={handleSubmitChild}>
          <h4>Add Child</h4>
          {partnerUnions.length > 0 ? (
            <div className="ft-field">
              <label htmlFor="qa-target-union">Parent Union</label>
              <select
                id="qa-target-union"
                value={targetUnionId}
                disabled={controlsDisabled}
                onChange={(event) => setTargetUnionId(event.target.value)}
              >
                {partnerUnions.map((union) => (
                  <option key={union.id} value={union.id}>
                    {formatUnionOptionLabel(union, anchorPersonId, peopleById)}
                  </option>
                ))}
                <option value="">New solo parent union</option>
              </select>
            </div>
          ) : null}

          {renderPersonMiniFields("qa-child", childDraft, setChildDraft)}

          {formError ? (
            <p className="ft-inline-error" role="alert">
              {formError}
            </p>
          ) : null}

          <div className="ft-form-actions">
            <button type="submit" disabled={controlsDisabled}>
              Confirm Add Child
            </button>
            <button type="button" onClick={() => setActiveAction(null)}>
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {activeAction === "parents" ? (
        <form className="ft-quick-form" onSubmit={handleSubmitParents}>
          <h4>Add Parents</h4>
          <label className="ft-checkbox-label" htmlFor="qa-use-placeholders">
            <input
              id="qa-use-placeholders"
              type="checkbox"
              checked={usePlaceholders}
              disabled={controlsDisabled}
              onChange={(event) => handleTogglePlaceholders(event.target.checked)}
            />
            <span>Use placeholder parents</span>
          </label>

          <fieldset className="ft-fieldset">
            <legend>Parent 1</legend>
            {renderPersonMiniFields(
              "qa-parent-one",
              parentOneDraft,
              setParentOneDraft,
              usePlaceholders,
            )}
          </fieldset>

          <label className="ft-checkbox-label" htmlFor="qa-include-second-parent">
            <input
              id="qa-include-second-parent"
              type="checkbox"
              checked={includeSecondParent}
              disabled={controlsDisabled}
              onChange={(event) => setIncludeSecondParent(event.target.checked)}
            />
            <span>Include second parent</span>
          </label>

          {includeSecondParent ? (
            <fieldset className="ft-fieldset">
              <legend>Parent 2</legend>
              {renderPersonMiniFields(
                "qa-parent-two",
                parentTwoDraft,
                setParentTwoDraft,
                usePlaceholders,
              )}
            </fieldset>
          ) : null}

          {formError ? (
            <p className="ft-inline-error" role="alert">
              {formError}
            </p>
          ) : null}

          <div className="ft-form-actions">
            <button type="submit" disabled={controlsDisabled}>
              Confirm Add Parents
            </button>
            <button type="button" onClick={() => setActiveAction(null)}>
              Cancel
            </button>
          </div>
        </form>
      ) : null}

      {activeAction === "sibling" ? (
        <form className="ft-quick-form" onSubmit={handleSubmitSibling}>
          <h4>Add Sibling</h4>
          {!hasParentUnion ? (
            <p className="ft-helper-text">
              No parent union exists yet; an unknown parent placeholder will be created to link
              both siblings.
            </p>
          ) : null}

          {renderPersonMiniFields("qa-sibling", siblingDraft, setSiblingDraft)}

          {formError ? (
            <p className="ft-inline-error" role="alert">
              {formError}
            </p>
          ) : null}

          <div className="ft-form-actions">
            <button type="submit" disabled={controlsDisabled}>
              Confirm Add Sibling
            </button>
            <button type="button" onClick={() => setActiveAction(null)}>
              Cancel
            </button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
