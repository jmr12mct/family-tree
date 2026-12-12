import type {
  AmbiguityItem,
  ExtractedPerson,
  FieldOverwriteItem,
  FuzzyMatchCandidate,
  Person,
  ProposalResponse,
  UserResolutions,
} from "../../api/client";

export interface DiffPreviewPanelProps {
  proposal: ProposalResponse;
  existingPeople: Person[];
  resolutions: UserResolutions;
  isRecompiling: boolean;
  isApplying: boolean;
  onSelectAmbiguity: (claimId: string, selection: string) => void;
  onChangeEntityLink: (tempId: string, existingPersonId: string | null) => void;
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

function ambiguitySelectValue(item: AmbiguityItem): string {
  if (item.isSkipped) {
    return SKIP_CLAIM_VALUE;
  }
  return item.selectedPatternKey ?? "";
}

function formatExtractedHint(person: ExtractedPerson): string {
  const parts: string[] = [];
  if (person.gender !== "unknown") {
    parts.push(person.gender);
  }
  if (person.birthYear != null) {
    parts.push(`b. ${person.birthYear}`);
  }
  if (person.nativePlace) {
    parts.push(person.nativePlace);
  }
  return parts.join(" · ");
}

export function DiffPreviewPanel({
  proposal,
  existingPeople,
  resolutions,
  isRecompiling,
  isApplying,
  onSelectAmbiguity,
  onChangeEntityLink,
  onApproveAll,
  onRejectAll,
}: DiffPreviewPanelProps) {
  const extractedPeople = (proposal.extraction.people ?? []).filter(
    (person) => !person.isPlaceholderHint,
  );
  const linkableExistingPeople = existingPeople.filter(
    (person) => !person.isPlaceholder,
  );

  const fuzzyByTempId = new Map<string, FuzzyMatchCandidate[]>();
  for (const match of proposal.fuzzyMatches) {
    const existing = fuzzyByTempId.get(match.tempId) ?? [];
    existing.push(match);
    fuzzyByTempId.set(match.tempId, existing);
  }
  for (const list of fuzzyByTempId.values()) {
    list.sort((a, b) => b.similarity - a.similarity);
  }

  const approveDisabled =
    proposal.unresolvedAmbiguityCount > 0 || isRecompiling || isApplying;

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
              {proposal.diff.reusedPlaceholderCount} placeholder{" "}
              {proposal.diff.reusedPlaceholderCount === 1 ? "filled" : "filled"}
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
              return (
                <li key={item.claimId} className="ft-ambiguity-card">
                  <div className="ft-ambiguity-prompt">
                    <strong>{item.subjectName}</strong> as{" "}
                    <em>&ldquo;{item.relationTerm}&rdquo;</em> of{" "}
                    <strong>{item.objectName}</strong>
                  </div>
                  <div className="ft-field">
                    <label htmlFor={selectId}>
                      Meaning for {item.relationTerm} ({item.subjectName} &rarr;{" "}
                      {item.objectName})
                    </label>
                    <select
                      id={selectId}
                      value={ambiguitySelectValue(item)}
                      disabled={isRecompiling || isApplying}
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
              const hint = formatExtractedHint(extPerson);
              const topSuggestion = suggestions[0];

              return (
                <li key={extPerson.tempId} className="ft-entity-link-row">
                  <div className="ft-entity-link-info">
                    <strong>{extPerson.displayName}</strong>
                    {hint ? (
                      <span className="ft-candidate-meta"> ({hint})</span>
                    ) : null}
                    {topSuggestion ? (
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
                      disabled={isRecompiling || isApplying}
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
                        return (
                          <option key={existing.id} value={existing.id}>
                            {existing.displayName}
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
            {proposal.quarantinedClaims.map((claim) => (
              <li key={claim.claimId} className="ft-quarantine-card">
                <span className="ft-badge ft-badge-warning">
                  {claim.warningCode === "WARN_UNMAPPED_KINSHIP_TERM"
                    ? "Unrecognized term"
                    : "Safety check"}
                </span>{" "}
                <span>{claim.reason}</span>
              </li>
            ))}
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
        aria-label="Proposed People and Unions"
      >
        <h4>People &amp; Unions in This Proposal</h4>
        {proposal.diff.people.length === 0 && proposal.diff.unions.length === 0 ? (
          <p className="ft-helper-text">
            No changes will be written to your tree from the remaining claims.
          </p>
        ) : (
          <div className="ft-diff-entities-grid">
            {proposal.diff.people.length > 0 ? (
              <ul className="ft-ingestion-list">
                {proposal.diff.people.map((p) => (
                  <li key={`${p.personId}-${p.action}`}>
                    <span className="ft-badge">
                      {PERSON_ACTION_LABELS[p.action]}
                    </span>{" "}
                    <span>{p.displayName}</span>
                    {p.isPlaceholder ? (
                      <span className="ft-candidate-meta"> (placeholder)</span>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
            {proposal.diff.unions.length > 0 ? (
              <ul className="ft-ingestion-list">
                {proposal.diff.unions.map((u) => (
                  <li key={`${u.unionId}-${u.action}`}>
                    <span className="ft-badge">
                      {u.action === "create" ? "New union" : "Update union"}
                    </span>{" "}
                    <span>
                      {u.partnerNames.join(" + ") || "Partners"}
                      {u.childNames.length > 0
                        ? ` → ${u.childNames.join(", ")}`
                        : ""}
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        )}
      </section>

      <div className="ft-modal-actions">
        <button
          type="button"
          disabled={isApplying}
          onClick={onRejectAll}
        >
          Reject All
        </button>
        <button
          type="button"
          disabled={approveDisabled}
          onClick={onApproveAll}
        >
          {isApplying ? "Applying..." : "Approve All"}
        </button>
      </div>
    </div>
  );
}
