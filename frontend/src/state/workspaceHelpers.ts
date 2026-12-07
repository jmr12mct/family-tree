import {
  ApiClientError,
  type ErrorDetail,
  type FamilyGraph,
  type Person,
  type PersonCreate,
  type Union,
} from "../api/client";
import type { QuickAddPersonInput } from "../components/inspector";

export const EMPTY_GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [],
  unions: [],
};

export function formatApiErrorMessage(
  error: unknown,
  fallbackMessage: string,
): string {
  if (!(error instanceof ApiClientError)) {
    return fallbackMessage;
  }

  if (error.code === "ERR_NETWORK") {
    return "Unable to reach the local FamilyTree server (127.0.0.1:8000). Verify the backend is running, or switch to Demo Mode.";
  }

  const baseMessage = error.message || fallbackMessage;
  if (!error.details || error.details.length === 0) {
    return baseMessage;
  }

  const detailSummaries = error.details
    .slice(0, 3)
    .map((detail) => {
      const locPrefix =
        detail.loc && detail.loc.length > 0 ? `${detail.loc.join(".")}: ` : "";
      return `${locPrefix}${detail.msg}`;
    })
    .filter((line) => line.length > 0 && line !== baseMessage);

  if (detailSummaries.length === 0) {
    return baseMessage;
  }

  return `${baseMessage} (${detailSummaries.join("; ")})`;
}

export function extractApiErrorDetails(error: unknown): ErrorDetail[] {
  if (error instanceof ApiClientError && Array.isArray(error.details)) {
    return error.details;
  }
  return [];
}

export function findPersonInGraph(
  graph: FamilyGraph,
  personId: string | null,
): Person | null {
  if (!personId) {
    return null;
  }
  return (graph.people ?? []).find((person) => person.id === personId) ?? null;
}

export function findUnionInGraph(
  graph: FamilyGraph,
  unionId: string | null,
): Union | null {
  if (!unionId) {
    return null;
  }
  return (graph.unions ?? []).find((union) => union.id === unionId) ?? null;
}

export function entityExistsInGraph(
  graph: FamilyGraph,
  entityId: string,
): boolean {
  return (
    findPersonInGraph(graph, entityId) !== null ||
    findUnionInGraph(graph, entityId) !== null
  );
}

export function toPersonCreatePayload(
  input: QuickAddPersonInput,
): PersonCreate {
  return {
    displayName: input.displayName ?? null,
    aliases: [],
    isPlaceholder: input.isPlaceholder,
    gender: input.gender,
    birthDate: input.birthDate ?? null,
    deathDate: null,
    isLiving: input.isLiving ?? null,
    nativePlace: input.nativePlace ?? null,
    notes: null,
  };
}

export function triggerJsonDownload(filename: string, payload: unknown): void {
  const jsonText = JSON.stringify(payload, null, 2);
  const blob = new Blob([jsonText], { type: "application/json" });
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  try {
    anchor.click();
  } finally {
    document.body.removeChild(anchor);
    URL.revokeObjectURL(objectUrl);
  }
}
