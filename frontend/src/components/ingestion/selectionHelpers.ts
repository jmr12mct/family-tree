import type {
  AmbiguityItem,
  ExtractedClaim,
  ExtractedPerson,
  Person,
  ProposalDiffSummary,
  ProposalResponse,
  ProposedPersonSummary,
  QuarantinedClaimItem,
  UserResolutions,
} from "../../api/client";

export interface PersonSelectionRow {
  tempId: string;
  displayName: string;
  hint: string;
  isChecked: boolean;
  materializedSummary: ProposedPersonSummary | null;
  hasClaims: boolean;
  allClaimsSkipped: boolean;
  allClaimsQuarantined: boolean;
  excludedReason: string | null;
}

export interface ClaimSelectionRow {
  claimId: string;
  label: string;
  sourceQuote: string | null;
  isChecked: boolean;
  isDisabled: boolean;
  disabledReason: string | null;
  isManuallySkipped: boolean;
  isQuarantined: boolean;
  isAmbiguousUnresolved: boolean;
}

export interface SelectionState {
  skippedPersonSet: ReadonlySet<string>;
  manualSkippedClaimSet: ReadonlySet<string>;
  effectiveSkippedClaimSet: ReadonlySet<string>;
  dependentSkippedReasons: ReadonlyMap<string, string>;
  sourceQuoteByClaimId: ReadonlyMap<string, string | null>;
  personRows: PersonSelectionRow[];
  claimRows: ClaimSelectionRow[];
  hasPartialExclusion: boolean;
  hasSelectedChanges: boolean;
}

export function normalizeSourceQuote(quote?: string | null): string | null {
  if (typeof quote !== "string") {
    return null;
  }
  const trimmed = quote.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function hasMaterialDiffChanges(diff: ProposalDiffSummary): boolean {
  return (
    diff.newPeopleCount +
      diff.updatedPeopleCount +
      diff.reusedPlaceholderCount +
      diff.newUnionsCount +
      diff.updatedUnionsCount >
    0
  );
}

export function getPrimaryActionLabel(
  isApplying: boolean,
  hasPartialExclusion: boolean,
): string {
  if (isApplying) {
    return "Applying...";
  }
  return hasPartialExclusion ? "Apply Selected" : "Approve All";
}

export function formatExtractedPersonHint(person: ExtractedPerson): string {
  const parts: string[] = [];
  if (person.gender !== "unknown") {
    parts.push(person.gender);
  }
  if (person.isLiving === true) {
    parts.push("Living");
  } else if (person.isLiving === false) {
    parts.push("Deceased");
  }
  if (person.birthYear != null) {
    parts.push(`b. ${person.birthYear}`);
  }
  if (person.nativePlace) {
    parts.push(person.nativePlace);
  }
  if (person.notes) {
    const trimmed = person.notes.trim();
    if (trimmed) {
      parts.push(trimmed.length > 40 ? `${trimmed.slice(0, 37)}...` : trimmed);
    }
  }
  return parts.join(" · ");
}

function resolveRefName(
  ref: string,
  personNameByRef: ReadonlyMap<string, string>,
  anchorName: string,
): string {
  if (ref === "ANCHOR") {
    return anchorName.trim() || "Anchor";
  }
  return personNameByRef.get(ref) ?? ref;
}

export function formatClaimSummary(
  claim: ExtractedClaim,
  personNameByRef: ReadonlyMap<string, string>,
  anchorName: string,
): string {
  const subjectName = resolveRefName(
    claim.subjectRef,
    personNameByRef,
    anchorName,
  );
  const objectName = resolveRefName(
    claim.objectRef,
    personNameByRef,
    anchorName,
  );

  if (claim.claimKind === "kinship_term") {
    const term = (claim.relationTerm ?? "relative").trim() || "relative";
    const hints: string[] = [];
    if (claim.sideHint === "paternal" || claim.sideHint === "maternal") {
      hints.push(claim.sideHint);
    }
    if (claim.seniorityHint === "elder" || claim.seniorityHint === "younger") {
      hints.push(claim.seniorityHint);
    }
    const hintSuffix = hints.length > 0 ? ` (${hints.join(", ")})` : "";
    return `${subjectName} — ${term}${hintSuffix} of ${objectName}`;
  }

  switch (claim.directRelation) {
    case "spouse_of": {
      const statusSuffix =
        claim.unionStatus === "divorced" || claim.unionStatus === "widowed"
          ? ` (${claim.unionStatus})`
          : "";
      return `${subjectName} — Spouse${statusSuffix} of ${objectName}`;
    }
    case "parent_of": {
      const orderSuffix =
        claim.birthOrderIndex != null
          ? ` (child #${claim.birthOrderIndex})`
          : "";
      return `${subjectName} — Parent${orderSuffix} of ${objectName}`;
    }
    case "sibling_of": {
      if (claim.seniorityHint === "elder") {
        return `${subjectName} — Elder sibling of ${objectName}`;
      }
      if (claim.seniorityHint === "younger") {
        return `${subjectName} — Younger sibling of ${objectName}`;
      }
      return `${subjectName} — Sibling of ${objectName}`;
    }
    default:
      return `${subjectName} — Relative of ${objectName}`;
  }
}

function getAnchorDisplayName(
  proposal: ProposalResponse,
  existingPeople: readonly Person[],
): string {
  const anchorSummary = proposal.diff.people.find((p) => p.action === "anchor");
  if (anchorSummary?.displayName) {
    return anchorSummary.displayName;
  }
  if (proposal.anchorPersonId) {
    const found = existingPeople.find((p) => p.id === proposal.anchorPersonId);
    if (found?.displayName) {
      return found.displayName;
    }
  }
  for (const amb of proposal.ambiguities) {
    if (amb.objectRef === "ANCHOR" && amb.objectName) {
      return amb.objectName;
    }
    if (amb.subjectRef === "ANCHOR" && amb.subjectName) {
      return amb.subjectName;
    }
  }
  return "Anchor";
}

export function computeSelectionState(
  proposal: ProposalResponse,
  resolutions: UserResolutions,
  existingPeople: readonly Person[],
): SelectionState {
  const extractedPeople = proposal.extraction.people ?? [];
  const extractedClaims = proposal.extraction.claims ?? [];
  const entityLinks = resolutions.entityLinks ?? {};

  const extractedById = new Map<string, ExtractedPerson>();
  const personNameByRef = new Map<string, string>();
  for (const ext of extractedPeople) {
    extractedById.set(ext.tempId, ext);
    personNameByRef.set(ext.tempId, ext.displayName);
  }

  const anchorName = getAnchorDisplayName(proposal, existingPeople);

  const skippedPersonSet = new Set<string>();
  for (const tempId of resolutions.skippedPersonTempIds ?? []) {
    const trimmed = tempId.trim();
    if (trimmed && extractedById.has(trimmed)) {
      skippedPersonSet.add(trimmed);
    }
  }

  const manualSkippedClaimSet = new Set<string>(
    resolutions.skippedClaimIds ?? [],
  );

  const sourceQuoteByClaimId = new Map<string, string | null>();
  for (const claim of extractedClaims) {
    sourceQuoteByClaimId.set(
      claim.claimId,
      normalizeSourceQuote(claim.sourceQuote),
    );
  }

  const quarantinedByClaimId = new Map<string, QuarantinedClaimItem>();
  for (const item of proposal.quarantinedClaims) {
    quarantinedByClaimId.set(item.claimId, item);
  }

  const ambiguityByClaimId = new Map<string, AmbiguityItem>();
  for (const item of proposal.ambiguities) {
    ambiguityByClaimId.set(item.claimId, item);
  }

  const effectiveSkippedClaimSet = new Set<string>(manualSkippedClaimSet);
  const dependentSkippedReasons = new Map<string, string>();

  // Direct person-exclusion cascade
  for (const claim of extractedClaims) {
    const subjSkipped = skippedPersonSet.has(claim.subjectRef);
    const objSkipped = skippedPersonSet.has(claim.objectRef);
    if (!subjSkipped && !objSkipped) {
      continue;
    }
    effectiveSkippedClaimSet.add(claim.claimId);
    const subjName = resolveRefName(
      claim.subjectRef,
      personNameByRef,
      anchorName,
    );
    const objName = resolveRefName(
      claim.objectRef,
      personNameByRef,
      anchorName,
    );
    const reason =
      subjSkipped && objSkipped
        ? `Skipped because ${subjName} and ${objName} are unchecked`
        : subjSkipped
          ? `Skipped because ${subjName} is unchecked`
          : `Skipped because ${objName} is unchecked`;
    dependentSkippedReasons.set(claim.claimId, reason);
  }

  // Fixed-point loop for unlinked intermediate placeholder bridges
  const unlinkedPlaceholders = extractedPeople.filter(
    (ext) => ext.isPlaceholderHint && !entityLinks[ext.tempId],
  );
  // Track bridge-to-downstream skips so Case B doesn't ping-pong back into Case A
  const bridgeSkippedByPlaceholder = new Map<string, Set<string>>();

  let changed = true;
  while (changed) {
    changed = false;

    for (const ext of unlinkedPlaceholders) {
      if (skippedPersonSet.has(ext.tempId)) {
        continue;
      }

      const bridgeClaims = extractedClaims.filter(
        (c) => c.claimKind === "kinship_term" && c.subjectRef === ext.tempId,
      );
      const downstreamClaims = extractedClaims.filter(
        (c) =>
          (c.subjectRef === ext.tempId || c.objectRef === ext.tempId) &&
          !(c.claimKind === "kinship_term" && c.subjectRef === ext.tempId),
      );

      if (bridgeClaims.length === 0 || downstreamClaims.length === 0) {
        continue;
      }

      // Case A: All downstream claims skipped (not solely by skipping this placeholder's own bridge)
      // -> prune the bridge kinship_term claims.
      const allDownstreamSkippedForPrune = downstreamClaims.every((c) => {
        if (!effectiveSkippedClaimSet.has(c.claimId)) {
          return false;
        }
        const causedBySelfBridge = bridgeSkippedByPlaceholder
          .get(ext.tempId)
          ?.has(c.claimId);
        return !causedBySelfBridge;
      });

      if (allDownstreamSkippedForPrune) {
        const causingPersonRefs = new Set<string>();
        let allCausedBySkippedPerson = true;
        for (const d of downstreamClaims) {
          const refsForD: string[] = [];
          if (
            d.subjectRef !== ext.tempId &&
            skippedPersonSet.has(d.subjectRef)
          ) {
            refsForD.push(d.subjectRef);
          }
          if (d.objectRef !== ext.tempId && skippedPersonSet.has(d.objectRef)) {
            refsForD.push(d.objectRef);
          }
          if (refsForD.length === 0) {
            allCausedBySkippedPerson = false;
          } else {
            for (const ref of refsForD) {
              causingPersonRefs.add(ref);
            }
          }
        }

        const pruneReason =
          allCausedBySkippedPerson && causingPersonRefs.size === 1
            ? `Skipped because ${resolveRefName(
                Array.from(causingPersonRefs)[0],
                personNameByRef,
                anchorName,
              )} is unchecked`
            : `Skipped because no active links remain for ${ext.displayName}`;

        for (const bridge of bridgeClaims) {
          if (!effectiveSkippedClaimSet.has(bridge.claimId)) {
            effectiveSkippedClaimSet.add(bridge.claimId);
            changed = true;
          }
          if (!dependentSkippedReasons.has(bridge.claimId)) {
            dependentSkippedReasons.set(bridge.claimId, pruneReason);
            changed = true;
          }
        }
        continue;
      }

      // Case B: All bridge kinship_term claims are skipped (not because of Case A pruning)
      // -> mark dependent non-kinship claims referencing this placeholder as skipped.
      const allBridgeClaimsSkipped = bridgeClaims.every((b) =>
        effectiveSkippedClaimSet.has(b.claimId),
      );
      if (allBridgeClaimsSkipped) {
        const skipReason = `Skipped because ${ext.displayName} link is skipped`;
        let selfSet = bridgeSkippedByPlaceholder.get(ext.tempId);
        if (!selfSet) {
          selfSet = new Set<string>();
          bridgeSkippedByPlaceholder.set(ext.tempId, selfSet);
        }
        for (const d of downstreamClaims) {
          if (dependentSkippedReasons.has(d.claimId)) {
            continue;
          }
          selfSet.add(d.claimId);
          if (!effectiveSkippedClaimSet.has(d.claimId)) {
            effectiveSkippedClaimSet.add(d.claimId);
            changed = true;
          }
          if (!manualSkippedClaimSet.has(d.claimId)) {
            dependentSkippedReasons.set(d.claimId, skipReason);
            changed = true;
          }
        }
      }
    }
  }

  const materializedByTempId = new Map<string, ProposedPersonSummary>();
  for (const p of proposal.diff.people) {
    if (p.tempId != null) {
      materializedByTempId.set(p.tempId, p);
    }
  }

  const personRows: PersonSelectionRow[] = extractedPeople
    .filter((ext) => !ext.isPlaceholderHint)
    .map((ext) => {
      const personClaims = extractedClaims.filter(
        (c) => c.subjectRef === ext.tempId || c.objectRef === ext.tempId,
      );
      const hasClaims = personClaims.length > 0;
      const isChecked = !skippedPersonSet.has(ext.tempId);
      const materializedSummary = materializedByTempId.get(ext.tempId) ?? null;

      const allClaimsQuarantined =
        hasClaims &&
        personClaims.every(
          (c) =>
            quarantinedByClaimId.has(c.claimId) &&
            !effectiveSkippedClaimSet.has(c.claimId),
        );
      const allClaimsSkipped =
        hasClaims &&
        personClaims.every((c) => effectiveSkippedClaimSet.has(c.claimId));
      const allClaimsExcluded =
        hasClaims &&
        personClaims.every(
          (c) =>
            effectiveSkippedClaimSet.has(c.claimId) ||
            quarantinedByClaimId.has(c.claimId),
        );

      let excludedReason: string | null = null;
      if (!isChecked) {
        excludedReason = "Skipped";
      } else if (materializedSummary === null && hasClaims) {
        if (allClaimsQuarantined) {
          excludedReason = "Not added (relationship skipped by safety check)";
        } else if (allClaimsExcluded) {
          excludedReason = "Not added because all links are skipped";
        }
      }

      return {
        tempId: ext.tempId,
        displayName: ext.displayName,
        hint: formatExtractedPersonHint(ext),
        isChecked,
        materializedSummary,
        hasClaims,
        allClaimsSkipped,
        allClaimsQuarantined,
        excludedReason,
      };
    });

  const claimRows: ClaimSelectionRow[] = extractedClaims.map((claim) => {
    const dependentReason = dependentSkippedReasons.get(claim.claimId) ?? null;
    const isManuallySkipped = manualSkippedClaimSet.has(claim.claimId);
    const quarantined = quarantinedByClaimId.get(claim.claimId) ?? null;
    const isQuarantined = quarantined !== null;
    const isChecked = !dependentReason && !isManuallySkipped && !isQuarantined;
    const isDisabled = dependentReason !== null || isQuarantined;
    const disabledReason =
      dependentReason ?? (isQuarantined ? quarantined.reason : null);
    const amb = ambiguityByClaimId.get(claim.claimId);
    const isAmbiguousUnresolved = Boolean(
      amb && !amb.resolved && !dependentReason && !isManuallySkipped,
    );

    return {
      claimId: claim.claimId,
      label: formatClaimSummary(claim, personNameByRef, anchorName),
      sourceQuote: sourceQuoteByClaimId.get(claim.claimId) ?? null,
      isChecked,
      isDisabled,
      disabledReason,
      isManuallySkipped,
      isQuarantined,
      isAmbiguousUnresolved,
    };
  });

  const hasPartialExclusion =
    (resolutions.skippedPersonTempIds?.length ?? 0) > 0 ||
    (resolutions.skippedClaimIds?.length ?? 0) > 0;
  const hasSelectedChanges = hasMaterialDiffChanges(proposal.diff);

  return {
    skippedPersonSet,
    manualSkippedClaimSet,
    effectiveSkippedClaimSet,
    dependentSkippedReasons,
    sourceQuoteByClaimId,
    personRows,
    claimRows,
    hasPartialExclusion,
    hasSelectedChanges,
  };
}
