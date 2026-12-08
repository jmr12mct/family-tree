import { useEffect, useMemo, useState } from "react";
import type {
  FamilyGraph,
  MergeFieldOverrides,
  MergePeopleRequest,
  PartialDate,
  Person,
} from "../../api/client";

export interface MergeDuplicateModalProps {
  isOpen: boolean;
  sourcePerson: Person | null;
  graph: FamilyGraph;
  isSubmitting: boolean;
  errorMessage: string | null;
  onClose: () => void;
  onConfirmMerge: (request: MergePeopleRequest) => Promise<void>;
}

type BasicOverrideChoice = "auto" | "source" | "target";
type NullableOverrideChoice = "auto" | "source" | "target" | "clear";
type LivingOverrideChoice =
  | "auto"
  | "source"
  | "target"
  | "living"
  | "deceased"
  | "unknown";

function formatPartialDate(date: PartialDate | null | undefined): string {
  if (!date) {
    return "—";
  }
  const parts: string[] = [];
  if (date.circa) {
    parts.push("c.");
  }
  const numeric = [
    date.year != null ? String(date.year).padStart(4, "0") : null,
    date.month != null ? String(date.month).padStart(2, "0") : null,
    date.day != null ? String(date.day).padStart(2, "0") : null,
  ].filter((part): part is string => part !== null);
  if (numeric.length > 0) {
    parts.push(numeric.join("-"));
  }
  if (date.dateNote) {
    parts.push(`(${date.dateNote})`);
  }
  return parts.length > 0 ? parts.join(" ") : "—";
}

function formatLivingStatus(value: boolean | null | undefined): string {
  if (value === true) {
    return "Living";
  }
  if (value === false) {
    return "Deceased";
  }
  return "Unknown";
}

export function MergeDuplicateModal({
  isOpen,
  sourcePerson,
  graph,
  isSubmitting,
  errorMessage,
  onClose,
  onConfirmMerge,
}: MergeDuplicateModalProps) {
  const people = useMemo(() => graph.people ?? [], [graph.people]);
  const unions = useMemo(() => graph.unions ?? [], [graph.unions]);

  const [searchQuery, setSearchQuery] = useState<string>("");
  const [targetId, setTargetId] = useState<string>("");
  const [displayNameChoice, setDisplayNameChoice] =
    useState<BasicOverrideChoice>("auto");
  const [genderChoice, setGenderChoice] = useState<BasicOverrideChoice>("auto");
  const [birthDateChoice, setBirthDateChoice] =
    useState<NullableOverrideChoice>("auto");
  const [deathDateChoice, setDeathDateChoice] =
    useState<NullableOverrideChoice>("auto");
  const [isLivingChoice, setIsLivingChoice] =
    useState<LivingOverrideChoice>("auto");
  const [nativePlaceChoice, setNativePlaceChoice] =
    useState<NullableOverrideChoice>("auto");
  const [notesChoice, setNotesChoice] =
    useState<NullableOverrideChoice>("auto");

  useEffect(() => {
    if (isOpen) {
      setSearchQuery("");
      setTargetId("");
      setDisplayNameChoice("auto");
      setGenderChoice("auto");
      setBirthDateChoice("auto");
      setDeathDateChoice("auto");
      setIsLivingChoice("auto");
      setNativePlaceChoice("auto");
      setNotesChoice("auto");
    }
  }, [isOpen, sourcePerson?.id]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !isSubmitting) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  const coPartnerIds = useMemo(() => {
    const ids = new Set<string>();
    if (!sourcePerson) {
      return ids;
    }
    for (const union of unions) {
      if (union.partnerIds.includes(sourcePerson.id)) {
        for (const pid of union.partnerIds) {
          if (pid !== sourcePerson.id) {
            ids.add(pid);
          }
        }
      }
    }
    return ids;
  }, [unions, sourcePerson]);

  const candidates = useMemo(() => {
    if (!sourcePerson) {
      return [];
    }
    const q = searchQuery.trim().toLowerCase();
    return people
      .filter((p) => p.id !== sourcePerson.id)
      .filter((p) => {
        if (!q) {
          return true;
        }
        if (p.displayName.toLowerCase().includes(q)) {
          return true;
        }
        return (p.aliases ?? []).some((alias) =>
          alias.toLowerCase().includes(q),
        );
      });
  }, [people, sourcePerson, searchQuery]);

  const targetPerson = useMemo(
    () =>
      targetId && !coPartnerIds.has(targetId)
        ? people.find((p) => p.id === targetId) ?? null
        : null,
    [people, targetId, coPartnerIds],
  );

  if (!isOpen || !sourcePerson) {
    return null;
  }

  const effectiveDeathDate: PartialDate | null = targetPerson
    ? deathDateChoice === "source"
      ? (sourcePerson.deathDate ?? null)
      : deathDateChoice === "target"
        ? (targetPerson.deathDate ?? null)
        : deathDateChoice === "clear"
          ? null
          : (targetPerson.deathDate ?? sourcePerson.deathDate ?? null)
    : null;

  const effectiveIsLiving: boolean | null = targetPerson
    ? isLivingChoice === "source"
      ? (sourcePerson.isLiving ?? null)
      : isLivingChoice === "target"
        ? (targetPerson.isLiving ?? null)
        : isLivingChoice === "living"
          ? true
          : isLivingChoice === "deceased"
            ? false
            : isLivingChoice === "unknown"
              ? null
              : (targetPerson.isLiving ?? sourcePerson.isLiving ?? null)
    : null;

  const hasLivingDeathConflict =
    targetPerson !== null &&
    effectiveIsLiving === true &&
    effectiveDeathDate !== null;

  const handleConfirm = async () => {
    if (!targetPerson || hasLivingDeathConflict || isSubmitting) {
      return;
    }

    const fieldOverrides: MergeFieldOverrides = {};

    if (displayNameChoice === "source") {
      fieldOverrides.displayName = sourcePerson.displayName;
    } else if (displayNameChoice === "target") {
      fieldOverrides.displayName = targetPerson.displayName;
    }

    if (genderChoice === "source") {
      fieldOverrides.gender = sourcePerson.gender;
    } else if (genderChoice === "target") {
      fieldOverrides.gender = targetPerson.gender;
    }

    if (birthDateChoice === "source") {
      fieldOverrides.birthDate = sourcePerson.birthDate ?? null;
    } else if (birthDateChoice === "target") {
      fieldOverrides.birthDate = targetPerson.birthDate ?? null;
    } else if (birthDateChoice === "clear") {
      fieldOverrides.birthDate = null;
    }

    if (deathDateChoice === "source") {
      fieldOverrides.deathDate = sourcePerson.deathDate ?? null;
    } else if (deathDateChoice === "target") {
      fieldOverrides.deathDate = targetPerson.deathDate ?? null;
    } else if (deathDateChoice === "clear") {
      fieldOverrides.deathDate = null;
    }

    if (isLivingChoice === "source") {
      fieldOverrides.isLiving = sourcePerson.isLiving ?? null;
    } else if (isLivingChoice === "target") {
      fieldOverrides.isLiving = targetPerson.isLiving ?? null;
    } else if (isLivingChoice === "living") {
      fieldOverrides.isLiving = true;
    } else if (isLivingChoice === "deceased") {
      fieldOverrides.isLiving = false;
    } else if (isLivingChoice === "unknown") {
      fieldOverrides.isLiving = null;
    }

    if (nativePlaceChoice === "source") {
      fieldOverrides.nativePlace = sourcePerson.nativePlace ?? null;
    } else if (nativePlaceChoice === "target") {
      fieldOverrides.nativePlace = targetPerson.nativePlace ?? null;
    } else if (nativePlaceChoice === "clear") {
      fieldOverrides.nativePlace = null;
    }

    if (notesChoice === "source") {
      fieldOverrides.notes = sourcePerson.notes ?? null;
    } else if (notesChoice === "target") {
      fieldOverrides.notes = targetPerson.notes ?? null;
    } else if (notesChoice === "clear") {
      fieldOverrides.notes = null;
    }

    const request: MergePeopleRequest =
      Object.keys(fieldOverrides).length > 0
        ? {
            sourceId: sourcePerson.id,
            targetId: targetPerson.id,
            fieldOverrides,
          }
        : {
            sourceId: sourcePerson.id,
            targetId: targetPerson.id,
          };

    await onConfirmMerge(request);
  };

  return (
    <div className="ft-modal-backdrop">
      <div
        className="ft-modal ft-merge-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="merge-modal-title"
      >
        <h2 id="merge-modal-title">
          Merge Duplicate into Another Person
        </h2>
        <p className="ft-modal-subtitle">
          Source (will be merged and removed):{" "}
          <strong>{sourcePerson.displayName}</strong>
        </p>

        <div className="ft-field">
          <label htmlFor="merge-target-search">Search Target Person</label>
          <input
            id="merge-target-search"
            type="text"
            placeholder="Filter by name or alias..."
            value={searchQuery}
            disabled={isSubmitting}
            onChange={(event) => setSearchQuery(event.target.value)}
          />
        </div>

        <div
          className="ft-merge-target-list"
          role="radiogroup"
          aria-label="Target person picker"
        >
          {candidates.length === 0 ? (
            <p className="ft-helper-text">No matching people found.</p>
          ) : (
            candidates.map((person) => {
              const isCoPartner = coPartnerIds.has(person.id);
              const isSelected = targetId === person.id;
              return (
                <label
                  key={person.id}
                  className={`ft-merge-candidate ${isCoPartner ? "is-disabled" : ""}`}
                >
                  <input
                    type="radio"
                    name="merge-target"
                    value={person.id}
                    checked={isSelected}
                    disabled={isCoPartner || isSubmitting}
                    onChange={() => setTargetId(person.id)}
                  />
                  <span>{person.displayName}</span>
                  {person.nativePlace ? (
                    <span className="ft-candidate-meta">
                      ({person.nativePlace})
                    </span>
                  ) : null}
                  {person.isPlaceholder ? (
                    <span className="ft-badge">Placeholder</span>
                  ) : null}
                  {isCoPartner ? (
                    <span className="ft-badge ft-badge-warning">
                      Co-partner
                    </span>
                  ) : null}
                </label>
              );
            })
          )}
        </div>

        {targetPerson ? (
          <div className="ft-merge-diff">
            <h3>Side-by-Side Comparison &amp; Field Overrides</h3>
            <table className="ft-diff-table">
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Source ({sourcePerson.displayName})</th>
                  <th>Target ({targetPerson.displayName})</th>
                  <th>Override</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Display Name</td>
                  <td>{sourcePerson.displayName}</td>
                  <td>{targetPerson.displayName}</td>
                  <td>
                    <select
                      aria-label="Override Display Name"
                      value={displayNameChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setDisplayNameChoice(
                          event.target.value as BasicOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                    </select>
                  </td>
                </tr>
                <tr>
                  <td>Gender</td>
                  <td>{sourcePerson.gender}</td>
                  <td>{targetPerson.gender}</td>
                  <td>
                    <select
                      aria-label="Override Gender"
                      value={genderChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setGenderChoice(
                          event.target.value as BasicOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                    </select>
                  </td>
                </tr>
                <tr>
                  <td>Life Status</td>
                  <td>{formatLivingStatus(sourcePerson.isLiving)}</td>
                  <td>{formatLivingStatus(targetPerson.isLiving)}</td>
                  <td>
                    <select
                      aria-label="Override Life Status"
                      value={isLivingChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setIsLivingChoice(
                          event.target.value as LivingOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                      <option value="living">Set Living</option>
                      <option value="deceased">Set Deceased</option>
                      <option value="unknown">Set Unknown</option>
                    </select>
                  </td>
                </tr>
                <tr>
                  <td>Birth Date</td>
                  <td>{formatPartialDate(sourcePerson.birthDate)}</td>
                  <td>{formatPartialDate(targetPerson.birthDate)}</td>
                  <td>
                    <select
                      aria-label="Override Birth Date"
                      value={birthDateChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setBirthDateChoice(
                          event.target.value as NullableOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                      <option value="clear">Clear</option>
                    </select>
                  </td>
                </tr>
                <tr>
                  <td>Death Date</td>
                  <td>{formatPartialDate(sourcePerson.deathDate)}</td>
                  <td>{formatPartialDate(targetPerson.deathDate)}</td>
                  <td>
                    <select
                      aria-label="Override Death Date"
                      value={deathDateChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setDeathDateChoice(
                          event.target.value as NullableOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                      <option value="clear">Clear</option>
                    </select>
                  </td>
                </tr>
                <tr>
                  <td>Native Place (Ooru)</td>
                  <td>{sourcePerson.nativePlace ?? "—"}</td>
                  <td>{targetPerson.nativePlace ?? "—"}</td>
                  <td>
                    <select
                      aria-label="Override Native Place"
                      value={nativePlaceChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setNativePlaceChoice(
                          event.target.value as NullableOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                      <option value="clear">Clear</option>
                    </select>
                  </td>
                </tr>
                <tr>
                  <td>Notes</td>
                  <td>{sourcePerson.notes ?? "—"}</td>
                  <td>{targetPerson.notes ?? "—"}</td>
                  <td>
                    <select
                      aria-label="Override Notes"
                      value={notesChoice}
                      disabled={isSubmitting}
                      onChange={(event) =>
                        setNotesChoice(
                          event.target.value as NullableOverrideChoice,
                        )
                      }
                    >
                      <option value="auto">Auto (combine)</option>
                      <option value="target">Use Target</option>
                      <option value="source">Use Source</option>
                      <option value="clear">Clear</option>
                    </select>
                  </td>
                </tr>
              </tbody>
            </table>

            {hasLivingDeathConflict ? (
              <div className="ft-inline-error" role="alert">
                <p>
                  Conflict: merged profile would be marked Living while also
                  having a death date. Please set Life Status to Deceased or
                  clear the death date before merging.
                </p>
                <div className="ft-banner-actions">
                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={() => setIsLivingChoice("deceased")}
                  >
                    Set Deceased
                  </button>
                  <button
                    type="button"
                    disabled={isSubmitting}
                    onClick={() => setDeathDateChoice("clear")}
                  >
                    Clear Death Date
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {errorMessage ? (
          <p className="ft-inline-error" role="alert">
            {errorMessage}
          </p>
        ) : null}

        <div className="ft-modal-actions">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={
              isSubmitting || !targetPerson || hasLivingDeathConflict
            }
            onClick={handleConfirm}
          >
            {isSubmitting ? "Merging..." : "Confirm Merge"}
          </button>
        </div>
      </div>
    </div>
  );
}
