import type {
  AmbiguityItem,
  ExtractedPerson,
  FieldOverwriteItem,
  FuzzyMatchCandidate,
  Gender,
  Person,
  PersonInlineOverride,
  ProposalResponse,
  UnionInlineOverride,
  UnionStatus,
  UnionType,
  UserResolutions,
} from "../../api/client";
import {
  formatPersonDisambiguator,
  formatPersonOptionText,
} from "../../utils/personDisplay";
import {
  computeSelectionState,
  formatExtractedPersonHint,
  getPrimaryActionLabel,
} from "./selectionHelpers";

export interface DiffPreviewPanelProps {
  proposal: ProposalResponse;
  existingPeople: Person[];
  resolutions: UserResolutions;
  isRecompiling: boolean;
  isApplying: boolean;
  onSelectAmbiguity: (claimId: string, selection: string) => void;
  onTogglePerson: (tempId: string, included: boolean) => void;
  onToggleClaim: (claimId: string, included: boolean) => void;
  onChangeEntityLink: (tempId: string, existingPersonId: string | null) => void;
  onChangePersonOverride: (tempId: string, patch: PersonInlineOverride) => void;
  onChangeUnionOverride: (unionKey: string, patch: UnionInlineOverride) => void;
  onApproveAll: () => void;
  onRejectAll: () => void;
}

const SKIP_CLAIM_VALUE = "__SKIP__";

const FIELD_LABELS: Record<FieldOverwriteItem["field"], string> = {
  displayName: "Display Name",
  gender: "Gender",
  birthDate: "Birth Date",
  deathDate: "Death Date",
  isLiving: "Living Status",
  nativePlace: "Native Place",
  notes: "Notes",
};

const PERSON_ACTION_LABELS: Record<
  ProposalResponse["diff"]["people"][number]["action"],
  string
> = {
  create: "New",
  update: "Update",
  reuse_placeholder: "Fill placeholder",
  anchor: "Anchor",
};

const GENDER_LABELS: Record<Gender, string> = {
  male: "Male",
  female: "Female",
  non_binary: "Non-binary",
  unknown: "Unknown",
};

const LIVING_LABELS: Record<"living" | "deceased" | "unknown", string> = {
  living: "Living",
  deceased: "Deceased",
  unknown: "Unknown",
};

function livingValueFromBool(
  isLiving?: boolean | null,
): "living" | "deceased" | "unknown" {
  if (isLiving === true) {
    return "living";
  }
  if (isLiving === false) {
    return "deceased";
  }
  return "unknown";
}

function ambiguitySelectValue(item: AmbiguityItem): string {
  if (item.isSkipped) {
    return SKIP_CLAIM_VALUE;
  }
  return item.selectedPatternKey ?? "";
}

interface FormattedMemberList {
  labels: string[];
  hasExistingVsNewCollision: boolean;
}

function formatProposedExtraHint(
  personId: string,
  proposedPersonById: Map<string, ProposalResponse["diff"]["people"][number]>,
  extractedByTempId: Map<string, ExtractedPerson>,
): string {
  const proposed = proposedPersonById.get(personId);
  if (!proposed) {
    return "";
  }
  if (proposed.tempId) {
    const ext = extractedByTempId.get(proposed.tempId);
    if (ext) {
      const hint = formatExtractedPersonHint(ext);
      if (hint) {
        return hint;
      }
    }
  }
  const parts: string[] = [];
  if (proposed.gender !== "unknown") {
    parts.push(proposed.gender);
  }
  if (proposed.isLiving === true) {
    parts.push("Living");
  } else if (proposed.isLiving === false) {
    parts.push("Deceased");
  }
  return parts.join(" · ");
}

function formatUnionMemberList(
  ids: readonly string[],
  names: readonly string[],
  existingById: Map<string, Person>,
  proposedPersonById: Map<string, ProposalResponse["diff"]["people"][number]>,
  extractedByTempId: Map<string, ExtractedPerson>,
): FormattedMemberList {
  const countsByName = new Map<
    string,
    { total: number; existing: number; created: number }
  >();

  for (let i = 0; i < names.length; i++) {
    const norm = names[i].trim().toLowerCase();
    const id = ids[i] ?? "";
    const isExisting = existingById.has(id);
    const entry = countsByName.get(norm) ?? {
      total: 0,
      existing: 0,
      created: 0,
    };
    entry.total += 1;
    if (isExisting) {
      entry.existing += 1;
    } else {
      entry.created += 1;
    }
    countsByName.set(norm, entry);
  }

  let hasExistingVsNewCollision = false;
  for (const entry of countsByName.values()) {
    if (entry.existing > 0 && entry.created > 0) {
      hasExistingVsNewCollision = true;
      break;
    }
  }

  const labels = names.map((rawName, i) => {
    const norm = rawName.trim().toLowerCase();
    const entry = countsByName.get(norm);
    if (!entry || entry.total <= 1) {
      return rawName;
    }
    const id = ids[i] ?? "";
    const existingPerson = existingById.get(id);
    if (existingPerson) {
      const extra =
        entry.existing > 1 ? formatPersonDisambiguator(existingPerson) : "";
      return extra ? `${rawName} (existing; ${extra})` : `${rawName} (existing)`;
    }
    const extra =
      entry.created > 1
        ? formatProposedExtraHint(id, proposedPersonById, extractedByTempId)
        : "";
    return extra ? `${rawName} (new; ${extra})` : `${rawName} (new)`;
  });

  return { labels, hasExistingVsNewCollision };
}

export function DiffPreviewPanel({
  proposal,
  existingPeople,
  resolutions,
  isRecompiling,
  isApplying,
  onSelectAmbiguity,
  onTogglePerson,
  onToggleClaim,
  onChangeEntityLink,
  onChangePersonOverride,
  onChangeUnionOverride,
  onApproveAll,
  onRejectAll,
}: DiffPreviewPanelProps) {
  const selectionState = computeSelectionState(
    proposal,
    resolutions,
    existingPeople,
  );
  const extractedPeople = (proposal.extraction.people ?? []).filter(
    (person) => !person.isPlaceholderHint,
  );
  const contextPeople = proposal.diff.people.filter(
    (person) => person.action === "anchor" || person.isPlaceholder,
  );
  const linkableExistingPeople = existingPeople.filter(
    (person) => !person.isPlaceholder,
  );
  const existingById = new Map<string, Person>();
  for (const person of existingPeople) {
    existingById.set(person.id, person);
  }
  const existingNameCounts = new Map<string, number>();
  for (const person of linkableExistingPeople) {
    const norm = person.displayName.trim().toLowerCase();
    existingNameCounts.set(norm, (existingNameCounts.get(norm) ?? 0) + 1);
  }
  const proposedPersonById = new Map<
    string,
    ProposalResponse["diff"]["people"][number]
  >();
  for (const p of proposal.diff.people) {
    proposedPersonById.set(p.personId, p);
  }
  const extractedByTempId = new Map<string, ExtractedPerson>();
  for (const ext of proposal.extraction.people ?? []) {
    extractedByTempId.set(ext.tempId, ext);
  }

  const fuzzyByTempId = new Map<string, FuzzyMatchCandidate[]>();
  for (const match of proposal.fuzzyMatches) {
    const existing = fuzzyByTempId.get(match.tempId) ?? [];
    existing.push(match);
    fuzzyByTempId.set(match.tempId, existing);
  }
  for (const list of fuzzyByTempId.values()) {
    list.sort((a, b) => b.similarity - a.similarity);
  }

  const showEmptyApplyHint =
    !selectionState.hasSelectedChanges &&
    proposal.unresolvedAmbiguityCount === 0;
  const approveDisabled =
    proposal.unresolvedAmbiguityCount > 0 ||
    !selectionState.hasSelectedChanges ||
    isRecompiling ||
    isApplying;
  const primaryActionLabel = getPrimaryActionLabel(
    isApplying,
    selectionState.hasPartialExclusion,
  );

  return (
    <div className="ft-diff-preview" data-testid="diff-preview-panel">
      <div className="ft-diff-summary-row">
        <h3>Review Proposed Changes</h3>
        <div className="ft-diff-counts">
          <span className="ft-badge">
            +{proposal.diff.newPeopleCount} new{" "}
            {proposal.diff.newPeopleCount === 1 ? "person" : "people"}
          </span>
          {proposal.diff.updatedPeopleCount > 0 ? (
            <span className="ft-badge">
              {proposal.diff.updatedPeopleCount} updated
            </span>
          ) : null}
          {proposal.diff.reusedPlaceholderCount > 0 ? (
            <span className="ft-badge">
              {proposal.diff.reusedPlaceholderCount} placeholder filled
            </span>
          ) : null}
          <span className="ft-badge">
            +{proposal.diff.newUnionsCount} new{" "}
            {proposal.diff.newUnionsCount === 1 ? "union" : "unions"}
          </span>
          {proposal.diff.updatedUnionsCount > 0 ? (
            <span className="ft-badge">
              {proposal.diff.updatedUnionsCount} updated{" "}
              {proposal.diff.updatedUnionsCount === 1 ? "union" : "unions"}
            </span>
          ) : null}
        </div>
      </div>

      {isRecompiling ? (
        <p className="ft-loading-text" role="status">
          Updating preview...
        </p>
      ) : null}

      {proposal.ambiguities.length > 0 ? (
        <section
          className="ft-ingestion-section"
          data-testid="ambiguities-section"
          aria-label="Kinship Terms to Confirm"
        >
          <div className="ft-ingestion-section-header">
            <h4>Kinship Terms to Confirm</h4>
            {proposal.unresolvedAmbiguityCount > 0 ? (
              <span className="ft-badge ft-badge-warning">
                {proposal.unresolvedAmbiguityCount} unresolved
              </span>
            ) : (
              <span className="ft-badge ft-badge-consanguineal">All resolved</span>
            )}
          </div>
          <p className="ft-helper-text">
            Pick the exact family branch for each term (or skip it) before
            approving.
          </p>
          <ul className="ft-ingestion-list">
            {proposal.ambiguities.map((item) => {
              const selectId = `ambiguity-select-${item.claimId}`;
              const sourceQuote =
                selectionState.sourceQuoteByClaimId.get(item.claimId) ?? null;
              const dependentReason =
                selectionState.dependentSkippedReasons.get(item.claimId) ??
                null;
              const isCardSkipped = Boolean(dependentReason) || item.isSkipped;
              return (
                <li
                  key={item.claimId}
                  className={`ft-ambiguity-card${isCardSkipped ? " is-skipped" : ""}`}
                >
                  <div className="ft-ambiguity-prompt">
                    <strong>{item.subjectName}</strong> as{" "}
                    <em>&ldquo;{item.relationTerm}&rdquo;</em> of{" "}
                    <strong>{item.objectName}</strong>
                    {dependentReason ? (
                      <span className="ft-badge">Skipped</span>
                    ) : null}
                  </div>
                  {sourceQuote ? (
                    <blockquote className="ft-source-quote">
                      &ldquo;{sourceQuote}&rdquo;
                    </blockquote>
                  ) : null}
                  <div className="ft-field">
                    <label htmlFor={selectId}>
                      Meaning for {item.relationTerm} ({item.subjectName} &rarr;{" "}
                      {item.objectName})
                    </label>
                    <select
                      id={selectId}
                      value={
                        dependentReason
                          ? SKIP_CLAIM_VALUE
                          : ambiguitySelectValue(item)
                      }
                      disabled={
                        isRecompiling || isApplying || dependentReason !== null
                      }
                      onChange={(event) =>
                        onSelectAmbiguity(item.claimId, event.target.value)
                      }
                    >
                      <option value="">Select exact branch or skip...</option>
                      {item.candidates.map((candidate) => (
                        <option
                          key={candidate.patternKey}
                          value={candidate.patternKey}
                        >
                          {candidate.englishLabel} ({candidate.taLabel})
                        </option>
                      ))}
                      <option value={SKIP_CLAIM_VALUE}>Skip this claim</option>
                    </select>
                  </div>
                  {dependentReason ? (
                    <p className="ft-skip-reason">{dependentReason}</p>
                  ) : null}
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {proposal.initialConflicts.length > 0 ? (
        <section
          className="ft-ingestion-section ft-conflict-callout"
          data-testid="initial-conflicts-section"
          aria-label="Patronymic Initial Conflicts"
        >
          <h4>Different Initials Detected</h4>
          <p className="ft-helper-text">
            These names look similar, but their initials differ. They will not
            be combined automatically.
          </p>
          <ul className="ft-ingestion-list">
            {proposal.initialConflicts.map((conflict) => (
              <li
                key={`${conflict.tempId}-${conflict.existingPersonId}`}
                className="ft-conflict-card"
              >
                <strong>{conflict.extractedName}</strong> vs existing{" "}
                <strong>{conflict.existingDisplayName}</strong>:{" "}
                {conflict.reason}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {extractedPeople.length > 0 && linkableExistingPeople.length > 0 ? (
        <section
          className="ft-ingestion-section"
          data-testid="entity-links-section"
          aria-label="Link to Existing Person"
        >
          <h4>Link to Existing Person (Optional)</h4>
          <p className="ft-helper-text">
            Connect an extracted name to someone already in your tree instead of
            creating a duplicate.
          </p>
          <ul className="ft-ingestion-list">
            {extractedPeople.map((extPerson) => {
              const suggestions = fuzzyByTempId.get(extPerson.tempId) ?? [];
              const suggestionById = new Map<string, FuzzyMatchCandidate>();
              for (const s of suggestions) {
                suggestionById.set(s.candidatePersonId, s);
              }
              const orderedOptions = [
                ...suggestions
                  .map((s) =>
                    linkableExistingPeople.find(
                      (p) => p.id === s.candidatePersonId,
                    ),
                  )
                  .filter((p): p is Person => p !== undefined),
                ...linkableExistingPeople.filter(
                  (p) => !suggestionById.has(p.id),
                ),
              ];
              const currentLink =
                resolutions.entityLinks?.[extPerson.tempId] ?? "";
              const selectId = `entity-link-${extPerson.tempId}`;
              const hint = formatExtractedPersonHint(extPerson);
              const topSuggestion = suggestions[0];
              const isPersonSkipped = selectionState.skippedPersonSet.has(
                extPerson.tempId,
              );

              return (
                <li
                  key={extPerson.tempId}
                  className={`ft-entity-link-row${isPersonSkipped ? " is-skipped" : ""}`}
                >
                  <div className="ft-entity-link-info">
                    <strong>{extPerson.displayName}</strong>
                    {hint ? (
                      <span className="ft-candidate-meta"> ({hint})</span>
                    ) : null}
                    {isPersonSkipped ? (
                      <span className="ft-badge">Skipped</span>
                    ) : topSuggestion ? (
                      <span className="ft-badge ft-badge-warning">
                        Possible match: {topSuggestion.candidateDisplayName} (
                        {Math.round(topSuggestion.similarity * 100)}%)
                      </span>
                    ) : null}
                  </div>
                  <div className="ft-field">
                    <label htmlFor={selectId}>
                      Link to Existing Person for {extPerson.displayName}
                    </label>
                    <select
                      id={selectId}
                      value={currentLink}
                      disabled={isRecompiling || isApplying || isPersonSkipped}
                      onChange={(event) =>
                        onChangeEntityLink(
                          extPerson.tempId,
                          event.target.value || null,
                        )
                      }
                    >
                      <option value="">Create as new person</option>
                      {orderedOptions.map((existing) => {
                        const match = suggestionById.get(existing.id);
                        const matchSuffix = match
                          ? ` — Suggested match (${Math.round(match.similarity * 100)}%)`
                          : "";
                        const dupCount = existingNameCounts.get(
                          existing.displayName.trim().toLowerCase(),
                        );
                        return (
                          <option key={existing.id} value={existing.id}>
                            {formatPersonOptionText(existing, dupCount)}
                            {matchSuffix}
                          </option>
                        );
                      })}
                    </select>
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {proposal.fieldOverwrites.length > 0 ? (
        <section
          className="ft-ingestion-section ft-overwrite-callout"
          data-testid="field-overwrites-section"
          aria-label="Field Overwrites"
        >
          <h4>Existing Details That Will Change</h4>
          <table className="ft-diff-table">
            <thead>
              <tr>
                <th>Person</th>
                <th>Field</th>
                <th>Current</th>
                <th>From Note</th>
              </tr>
            </thead>
            <tbody>
              {proposal.fieldOverwrites.map((item, idx) => (
                <tr key={`${item.personId}-${item.field}-${idx}`}>
                  <td>{item.personDisplayName}</td>
                  <td>{FIELD_LABELS[item.field] ?? item.field}</td>
                  <td>{item.existingValue}</td>
                  <td>
                    <strong>{item.proposedValue}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      {proposal.quarantinedClaims.length > 0 ? (
        <section
          className="ft-ingestion-section ft-quarantine-callout"
          data-testid="quarantined-claims-section"
          aria-label="Quarantined Claims"
        >
          <h4>Skipped Claims (Safety Check)</h4>
          <ul className="ft-ingestion-list">
            {proposal.quarantinedClaims.map((claim) => {
              const sourceQuote =
                selectionState.sourceQuoteByClaimId.get(claim.claimId) ?? null;
              return (
                <li key={claim.claimId} className="ft-quarantine-card">
                  <div>
                    <span className="ft-badge ft-badge-warning">
                      {claim.warningCode === "WARN_UNMAPPED_KINSHIP_TERM"
                        ? "Unrecognized term"
                        : "Safety check"}
                    </span>{" "}
                    <span>{claim.reason}</span>
                  </div>
                  {sourceQuote ? (
                    <blockquote className="ft-source-quote">
                      &ldquo;{sourceQuote}&rdquo;
                    </blockquote>
                  ) : null}
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      {(proposal.extraction.ambiguityNotes ?? []).length > 0 ? (
        <section className="ft-ingestion-section" aria-label="AI Notes">
          <h4>Notes from Extraction</h4>
          <ul className="ft-ingestion-list">
            {(proposal.extraction.ambiguityNotes ?? []).map((note, idx) => (
              <li key={idx} className="ft-helper-text">
                {note}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section
        className="ft-ingestion-section"
        data-testid="proposed-people-section"
        aria-label="Proposed People"
      >
        <h4>Proposed People</h4>
        {selectionState.personRows.length === 0 && contextPeople.length === 0 ? (
          <p className="ft-helper-text">No people proposed in this note.</p>
        ) : (
          <ul className="ft-ingestion-list">
            {selectionState.personRows.map((row) => {
              const summary = row.materializedSummary;
              const livingVal = livingValueFromBool(summary?.isLiving);
              const editable =
                row.isChecked &&
                summary !== null &&
                !summary.isPlaceholder &&
                summary.action !== "anchor";
              const badgeLabel = !row.isChecked
                ? "Skipped"
                : summary !== null
                  ? PERSON_ACTION_LABELS[summary.action]
                  : row.excludedReason
                    ? "Not added"
                    : null;

              return (
                <li
                  key={row.tempId}
                  className={`ft-diff-person-row ft-proposal-check-row${!row.isChecked || (summary === null && row.excludedReason) ? " is-skipped" : ""}`}
                >
                  <div className="ft-diff-row-summary">
                    <input
                      type="checkbox"
                      aria-label={`Include person ${row.displayName}`}
                      checked={row.isChecked}
                      disabled={isRecompiling || isApplying}
                      onChange={(event) =>
                        onTogglePerson(row.tempId, event.target.checked)
                      }
                    />
                    {badgeLabel ? (
                      <span className="ft-badge">{badgeLabel}</span>
                    ) : null}
                    <strong>{row.displayName}</strong>
                    {summary !== null ? (
                      <span className="ft-candidate-meta">
                        {" "}
                        · {GENDER_LABELS[summary.gender]} ·{" "}
                        {LIVING_LABELS[livingVal]}
                      </span>
                    ) : row.hint ? (
                      <span className="ft-candidate-meta"> · {row.hint}</span>
                    ) : null}
                  </div>
                  {row.isChecked && row.excludedReason ? (
                    <p className="ft-skip-reason">{row.excludedReason}</p>
                  ) : null}
                  {editable ? (
                    <div className="ft-inline-controls">
                      <label className="ft-inline-control-label">
                        <span>Gender</span>
                        <select
                          aria-label={`Gender for ${summary.displayName}`}
                          value={
                            resolutions.personOverrides?.[row.tempId]?.gender ??
                            summary.gender
                          }
                          disabled={isRecompiling || isApplying}
                          onChange={(event) => {
                            onChangePersonOverride(row.tempId, {
                              gender: event.target.value as Gender,
                            });
                          }}
                        >
                          <option value="unknown">Unknown</option>
                          <option value="female">Female</option>
                          <option value="male">Male</option>
                          <option value="non_binary">Non-binary</option>
                        </select>
                      </label>
                      <label className="ft-inline-control-label">
                        <span>Status</span>
                        <select
                          aria-label={`Living status for ${summary.displayName}`}
                          value={
                            resolutions.personOverrides?.[row.tempId]
                              ?.isLiving ?? livingVal
                          }
                          disabled={isRecompiling || isApplying}
                          onChange={(event) => {
                            onChangePersonOverride(row.tempId, {
                              isLiving: event.target.value as
                                | "living"
                                | "deceased"
                                | "unknown",
                            });
                          }}
                        >
                          <option value="unknown">Unknown</option>
                          <option value="living">Living</option>
                          <option value="deceased">Deceased</option>
                        </select>
                      </label>
                    </div>
                  ) : null}
                </li>
              );
            })}
            {contextPeople.map((p) => {
              const livingVal = livingValueFromBool(p.isLiving);
              return (
                <li
                  key={`${p.personId}-${p.action}`}
                  className="ft-diff-person-row"
                >
                  <div className="ft-diff-row-summary">
                    <span className="ft-badge">
                      {PERSON_ACTION_LABELS[p.action]}
                    </span>{" "}
                    <strong>{p.displayName}</strong>
                    {p.isPlaceholder ? (
                      <span className="ft-candidate-meta"> (placeholder)</span>
                    ) : null}
                    <span className="ft-candidate-meta">
                      {" "}
                      · {GENDER_LABELS[p.gender]} · {LIVING_LABELS[livingVal]}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section
        className="ft-ingestion-section"
        data-testid="proposed-relationships-section"
        aria-label="Proposed Relationships"
      >
        <h4>Proposed Relationships</h4>
        {selectionState.claimRows.length === 0 ? (
          <p className="ft-helper-text">
            No relationships extracted from this note.
          </p>
        ) : (
          <ul className="ft-ingestion-list">
            {selectionState.claimRows.map((row) => (
              <li
                key={row.claimId}
                className={`ft-diff-person-row ft-proposal-check-row${!row.isChecked ? " is-skipped" : ""}`}
              >
                <div className="ft-diff-row-summary">
                  <input
                    type="checkbox"
                    aria-label={`Include relationship: ${row.label}`}
                    checked={row.isChecked}
                    disabled={isRecompiling || isApplying || row.isDisabled}
                    onChange={(event) =>
                      onToggleClaim(row.claimId, event.target.checked)
                    }
                  />
                  <span>{row.label}</span>
                  {row.isQuarantined ? (
                    <span className="ft-badge ft-badge-warning">
                      Safety check
                    </span>
                  ) : row.isAmbiguousUnresolved ? (
                    <span className="ft-badge ft-badge-warning">
                      Needs review
                    </span>
                  ) : row.isManuallySkipped && !row.disabledReason ? (
                    <span className="ft-badge">Skipped</span>
                  ) : null}
                </div>
                {row.sourceQuote ? (
                  <blockquote className="ft-source-quote">
                    &ldquo;{row.sourceQuote}&rdquo;
                  </blockquote>
                ) : null}
                {row.disabledReason ? (
                  <p className="ft-skip-reason">{row.disabledReason}</p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section
        className="ft-ingestion-section"
        data-testid="resulting-unions-section"
        aria-label="Resulting Unions"
      >
        <h4>Resulting Unions</h4>
        {proposal.diff.unions.length === 0 ? (
          <p className="ft-helper-text">
            No unions will be created or updated from the selected changes.
          </p>
        ) : (
          <ul className="ft-ingestion-list">
            {proposal.diff.unions.map((u) => {
              const partnersFormatted = formatUnionMemberList(
                u.partnerIds,
                u.partnerNames,
                existingById,
                proposedPersonById,
                extractedByTempId,
              );
              const childrenFormatted = formatUnionMemberList(
                u.childIds,
                u.childNames,
                existingById,
                proposedPersonById,
                extractedByTempId,
              );
              const isSingleParent = u.partnerIds.length === 1;
              const hasExistingVsNewCollision =
                partnersFormatted.hasExistingVsNewCollision ||
                childrenFormatted.hasExistingVsNewCollision;
              const unionLabel = isSingleParent
                ? `${partnersFormatted.labels[0] || "Parent"} (parent)${
                    childrenFormatted.labels.length > 0
                      ? ` → ${childrenFormatted.labels.join(", ")}`
                      : ""
                  }`
                : `${partnersFormatted.labels.join(" + ") || "Partners"}${
                    childrenFormatted.labels.length > 0
                      ? ` → ${childrenFormatted.labels.join(", ")}`
                      : ""
                  }`;
              const unionBadgeLabel = isSingleParent
                ? u.action === "create"
                  ? "Single-parent link"
                  : "Update parent link"
                : u.action === "create"
                  ? "New union"
                  : "Update union";
              const currentType =
                resolutions.unionOverrides?.[u.unionKey]?.unionType ??
                u.unionType;
              const currentStatus =
                resolutions.unionOverrides?.[u.unionKey]?.unionStatus ??
                u.unionStatus;
              const showShortcut =
                currentType === "unknown" || currentStatus === "unknown";

              return (
                <li
                  key={u.unionKey || `${u.unionId}-${u.action}`}
                  className="ft-diff-union-row"
                >
                  <div className="ft-diff-row-summary">
                    <span className="ft-badge">{unionBadgeLabel}</span>{" "}
                    <span>{unionLabel}</span>
                    {u.birthOrderKnown && u.childNames.length > 1 ? (
                      <span className="ft-badge ft-badge-consanguineal">
                        Ordered
                      </span>
                    ) : null}
                  </div>
                  {hasExistingVsNewCollision ? (
                    <p className="ft-diff-collision-hint" role="note">
                      Same name appears as both existing and new — link matching
                      people in &apos;Link to Existing Person&apos; above to
                      avoid duplicates.
                    </p>
                  ) : null}
                  {!isSingleParent ? (
                    <div className="ft-inline-controls">
                      <label className="ft-inline-control-label">
                        <span>Type</span>
                        <select
                          aria-label={`Union type for ${unionLabel}`}
                          value={currentType}
                          disabled={isRecompiling || isApplying}
                          onChange={(event) =>
                            onChangeUnionOverride(u.unionKey, {
                              unionType: event.target.value as UnionType,
                            })
                          }
                        >
                          <option value="unknown">Unknown</option>
                          <option value="marriage">Marriage</option>
                          <option value="partnership">Partnership</option>
                        </select>
                      </label>
                      <label className="ft-inline-control-label">
                        <span>Status</span>
                        <select
                          aria-label={`Union status for ${unionLabel}`}
                          value={currentStatus}
                          disabled={isRecompiling || isApplying}
                          onChange={(event) =>
                            onChangeUnionOverride(u.unionKey, {
                              unionStatus: event.target.value as UnionStatus,
                            })
                          }
                        >
                          <option value="unknown">Unknown</option>
                          <option value="active">Active</option>
                          <option value="divorced">Divorced</option>
                          <option value="widowed">Widowed</option>
                          <option value="separated">Separated</option>
                        </select>
                      </label>
                      {showShortcut ? (
                        <button
                          type="button"
                          className="ft-quick-action-btn"
                          disabled={isRecompiling || isApplying}
                          onClick={() =>
                            onChangeUnionOverride(u.unionKey, {
                              unionType: "marriage",
                              unionStatus: "active",
                            })
                          }
                        >
                          Set Married · Active
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {showEmptyApplyHint ? (
        <p className="ft-empty-apply-hint" role="status">
          Select at least one person or relationship to apply, or click Reject
          All.
        </p>
      ) : null}

      <div className="ft-modal-actions">
        <button type="button" disabled={isApplying} onClick={onRejectAll}>
          Reject All
        </button>
        <button type="button" disabled={approveDisabled} onClick={onApproveAll}>
          {primaryActionLabel}
        </button>
      </div>
    </div>
  );
}
