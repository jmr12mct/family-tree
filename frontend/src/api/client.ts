import type { components } from "./schema.d.ts";

export type AffectedEntities = components["schemas"]["AffectedEntities"];
export type AmbiguityCandidate = components["schemas"]["AmbiguityCandidate"];
export type AmbiguityItem = components["schemas"]["AmbiguityItem"];
export type ErrorBody = components["schemas"]["ErrorBody"];
export type ErrorCode = ErrorBody["code"];
export type ApiErrorCode = ErrorCode | "ERR_NETWORK";
export type ErrorDetail = components["schemas"]["ErrorDetail"];
export type ErrorResponse = components["schemas"]["ErrorResponse"];
export type ExtractedClaim = components["schemas"]["ExtractedClaim"];
export type ExtractedPerson = components["schemas"]["ExtractedPerson"];
export type ExtractionMetricsSummary = components["schemas"]["ExtractionMetricsSummary"];
export type FamilyGraph = components["schemas"]["FamilyGraph"];
export type FieldOverwriteItem = components["schemas"]["FieldOverwriteItem"];
export type FuzzyMatchCandidate = components["schemas"]["FuzzyMatchCandidate"];
export type Gender = Person["gender"];
export type GraphMutationResponse = components["schemas"]["GraphMutationResponse"];
export type GraphStateResponse = components["schemas"]["GraphStateResponse"];
export type HealthResponse = components["schemas"]["HealthResponse"];
export type IngestionApplyRequest = components["schemas"]["IngestionApplyRequest"];
export type IngestionExtractRequest = components["schemas"]["IngestionExtractRequest"];
export type IngestionRecompileRequest = components["schemas"]["IngestionRecompileRequest"];
export type IngestionRejectRequest = components["schemas"]["IngestionRejectRequest"];
export type IngestionRejectResponse = components["schemas"]["IngestionRejectResponse"];
export type IngestionStatusResponse = components["schemas"]["IngestionStatusResponse"];
export type InitialConflictItem = components["schemas"]["InitialConflictItem"];
export type KinshipAnchorLabel = components["schemas"]["KinshipAnchorLabel"];
export type KinshipBetweenResponse = components["schemas"]["KinshipBetweenResponse"];
export type KinshipFromResponse = components["schemas"]["KinshipFromResponse"];
export type KinshipHop = components["schemas"]["KinshipHop"];
export type KinshipPathSummary = components["schemas"]["KinshipPathSummary"];
export type LanguagePack = KinshipBetweenResponse["pack"];
export type MergeFieldOverrides = components["schemas"]["MergeFieldOverrides"];
export type MergePeopleRequest = components["schemas"]["MergePeopleRequest"];
export type PartialDate = components["schemas"]["PartialDate"];
export type Person = components["schemas"]["Person"];
export type PersonCreate = components["schemas"]["PersonCreate"];
export type PersonDeleteImpactResponse = components["schemas"]["PersonDeleteImpactResponse"];
export type PersonInlineOverride = components["schemas"]["PersonInlineOverride"];
export type PersonUpdate = components["schemas"]["PersonUpdate"];
export type ProposalDiffSummary = components["schemas"]["ProposalDiffSummary"];
export type ProposalResponse = components["schemas"]["ProposalResponse"];
export type ProposedPersonSummary = components["schemas"]["ProposedPersonSummary"];
export type ProposedUnionSummary = components["schemas"]["ProposedUnionSummary"];
export type QuarantinedClaimItem = components["schemas"]["QuarantinedClaimItem"];
export type Stage1Extraction = components["schemas"]["Stage1Extraction"];
export type Union = components["schemas"]["Union"];
export type UnionCreate = components["schemas"]["UnionCreate"];
export type UnionDeleteImpactResponse = components["schemas"]["UnionDeleteImpactResponse"];
export type UnionInlineOverride = components["schemas"]["UnionInlineOverride"];
export type UnionStatus = Union["unionStatus"];
export type UnionType = Union["unionType"];
export type UnionUpdate = components["schemas"]["UnionUpdate"];
export type UserResolutions = components["schemas"]["UserResolutions"];
export type WarningItem = components["schemas"]["WarningItem"];

export interface ApiClientErrorOptions {
  status: number;
  code: ApiErrorCode;
  details?: ErrorDetail[];
  body?: ErrorResponse;
  cause?: unknown;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;
  readonly details: ErrorDetail[];
  readonly body?: ErrorResponse;

  constructor(message: string, options: ApiClientErrorOptions) {
    super(message, options.cause !== undefined ? { cause: options.cause } : undefined);
    this.name = "ApiClientError";
    this.status = options.status;
    this.code = options.code;
    this.details = options.details ?? [];
    this.body = options.body;
    Object.setPrototypeOf(this, ApiClientError.prototype);
  }
}

export interface ApiClient {
  readonly baseUrl: string;
  getHealth(): Promise<HealthResponse>;
  getGraph(): Promise<GraphStateResponse>;
  exportGraph(): Promise<FamilyGraph>;
  importGraph(graph: FamilyGraph): Promise<GraphMutationResponse>;
  undoGraph(): Promise<GraphMutationResponse>;
  createPerson(payload: PersonCreate): Promise<GraphMutationResponse>;
  updatePerson(personId: string, payload: PersonUpdate): Promise<GraphMutationResponse>;
  getPersonDeleteImpact(personId: string): Promise<PersonDeleteImpactResponse>;
  deletePerson(personId: string): Promise<GraphMutationResponse>;
  mergePeople(payload: MergePeopleRequest): Promise<GraphMutationResponse>;
  createUnion(payload: UnionCreate): Promise<GraphMutationResponse>;
  updateUnion(unionId: string, payload: UnionUpdate): Promise<GraphMutationResponse>;
  getUnionDeleteImpact(unionId: string): Promise<UnionDeleteImpactResponse>;
  deleteUnion(unionId: string): Promise<GraphMutationResponse>;
  getKinshipBetween(
    egoId: string,
    targetId: string,
    pack: LanguagePack,
  ): Promise<KinshipBetweenResponse>;
  getKinshipFrom(egoId: string, pack: LanguagePack): Promise<KinshipFromResponse>;
  getIngestionStatus(): Promise<IngestionStatusResponse>;
  extractFromNotes(payload: IngestionExtractRequest): Promise<ProposalResponse>;
  recompileIngestion(payload: IngestionRecompileRequest): Promise<ProposalResponse>;
  applyIngestion(payload: IngestionApplyRequest): Promise<GraphMutationResponse>;
  rejectIngestion(payload: IngestionRejectRequest): Promise<IngestionRejectResponse>;
}

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export function resolveBaseUrl(baseUrl?: string): string {
  if (baseUrl !== undefined) {
    return baseUrl.trim().replace(/\/+$/, "");
  }

  const rawEnvUrl = import.meta.env?.VITE_API_BASE_URL as string | undefined;
  const envUrl = typeof rawEnvUrl === "string" ? rawEnvUrl.trim() : "";
  if (envUrl.length > 0) {
    return envUrl.replace(/\/+$/, "");
  }

  if (
    typeof window !== "undefined" &&
    !import.meta.env?.DEV &&
    import.meta.env?.MODE !== "test" &&
    (window.location.protocol === "http:" ||
      window.location.protocol === "https:")
  ) {
    return "";
  }

  return DEFAULT_API_BASE_URL;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isErrorDetail(value: unknown): value is ErrorDetail {
  return isRecord(value) && typeof value.msg === "string";
}

function isErrorResponse(value: unknown): value is ErrorResponse {
  if (!isRecord(value) || !isRecord(value.error)) {
    return false;
  }
  const error = value.error;
  return typeof error.code === "string" && typeof error.message === "string";
}

function safeParseJson(text: string): unknown {
  if (!text.trim()) {
    return null;
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

function buildHttpError(status: number, rawBody: string): ApiClientError {
  const parsed = safeParseJson(rawBody);
  if (isErrorResponse(parsed)) {
    const details = Array.isArray(parsed.error.details)
      ? parsed.error.details.filter(isErrorDetail)
      : [];
    return new ApiClientError(parsed.error.message, {
      status,
      code: parsed.error.code,
      details,
      body: parsed,
    });
  }

  return new ApiClientError(`Request failed with status ${status}`, {
    status,
    code: status === 422 ? "ERR_VALIDATION_FAILED" : "ERR_INTERNAL_ERROR",
    details: [],
  });
}

export function createApiClient(baseUrl?: string, fetchImpl?: typeof fetch): ApiClient {
  const normalizedBaseUrl = resolveBaseUrl(baseUrl);

  async function request<TResponse>(
    method: "GET" | "POST" | "PATCH" | "DELETE",
    path: string,
    body?: unknown,
  ): Promise<TResponse> {
    const headers: Record<string, string> = {
      Accept: "application/json",
    };

    const init: RequestInit = {
      method,
      headers,
    };

    if (method === "POST" || method === "PATCH") {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body ?? {});
    }

    const url = `${normalizedBaseUrl}${path}`;
    let response: Response;
    try {
      response = fetchImpl ? await fetchImpl(url, init) : await globalThis.fetch(url, init);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Network request failed";
      throw new ApiClientError(message, {
        status: 0,
        code: "ERR_NETWORK",
        details: [],
        cause: error,
      });
    }

    const text = await response.text();
    if (!response.ok) {
      throw buildHttpError(response.status, text);
    }

    const parsed = safeParseJson(text);
    if (parsed === null) {
      throw new ApiClientError("Invalid JSON response from server", {
        status: response.status,
        code: "ERR_INTERNAL_ERROR",
        details: [],
      });
    }

    return parsed as TResponse;
  }

  return {
    baseUrl: normalizedBaseUrl,

    getHealth(): Promise<HealthResponse> {
      return request<HealthResponse>("GET", "/api/health");
    },

    getGraph(): Promise<GraphStateResponse> {
      return request<GraphStateResponse>("GET", "/api/graph");
    },

    exportGraph(): Promise<FamilyGraph> {
      return request<FamilyGraph>("GET", "/api/graph/export");
    },

    importGraph(graph: FamilyGraph): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>("POST", "/api/graph/import", graph);
    },

    undoGraph(): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>("POST", "/api/graph/undo", {});
    },

    createPerson(payload: PersonCreate): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>("POST", "/api/people", payload);
    },

    updatePerson(personId: string, payload: PersonUpdate): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>(
        "PATCH",
        `/api/people/${encodeURIComponent(personId)}`,
        payload,
      );
    },

    getPersonDeleteImpact(personId: string): Promise<PersonDeleteImpactResponse> {
      return request<PersonDeleteImpactResponse>(
        "GET",
        `/api/people/${encodeURIComponent(personId)}/delete-impact`,
      );
    },

    deletePerson(personId: string): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>(
        "DELETE",
        `/api/people/${encodeURIComponent(personId)}`,
      );
    },

    mergePeople(payload: MergePeopleRequest): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>("POST", "/api/people/merge", payload);
    },

    createUnion(payload: UnionCreate): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>("POST", "/api/unions", payload);
    },

    updateUnion(unionId: string, payload: UnionUpdate): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>(
        "PATCH",
        `/api/unions/${encodeURIComponent(unionId)}`,
        payload,
      );
    },

    getUnionDeleteImpact(unionId: string): Promise<UnionDeleteImpactResponse> {
      return request<UnionDeleteImpactResponse>(
        "GET",
        `/api/unions/${encodeURIComponent(unionId)}/delete-impact`,
      );
    },

    deleteUnion(unionId: string): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>(
        "DELETE",
        `/api/unions/${encodeURIComponent(unionId)}`,
      );
    },

    getKinshipBetween(
      egoId: string,
      targetId: string,
      pack: LanguagePack,
    ): Promise<KinshipBetweenResponse> {
      const params = new URLSearchParams({
        egoId,
        targetId,
        pack,
      });
      return request<KinshipBetweenResponse>(
        "GET",
        `/api/kinship/between?${params.toString()}`,
      );
    },

    getKinshipFrom(
      egoId: string,
      pack: LanguagePack,
    ): Promise<KinshipFromResponse> {
      const params = new URLSearchParams({ pack });
      return request<KinshipFromResponse>(
        "GET",
        `/api/kinship/from/${encodeURIComponent(egoId)}?${params.toString()}`,
      );
    },

    getIngestionStatus(): Promise<IngestionStatusResponse> {
      return request<IngestionStatusResponse>("GET", "/api/ingestion/status");
    },

    extractFromNotes(payload: IngestionExtractRequest): Promise<ProposalResponse> {
      return request<ProposalResponse>("POST", "/api/ingestion/extract", payload);
    },

    recompileIngestion(payload: IngestionRecompileRequest): Promise<ProposalResponse> {
      return request<ProposalResponse>("POST", "/api/ingestion/recompile", payload);
    },

    applyIngestion(payload: IngestionApplyRequest): Promise<GraphMutationResponse> {
      return request<GraphMutationResponse>("POST", "/api/ingestion/apply", payload);
    },

    rejectIngestion(payload: IngestionRejectRequest): Promise<IngestionRejectResponse> {
      return request<IngestionRejectResponse>("POST", "/api/ingestion/reject", payload);
    },
  };
}

export const apiClient: ApiClient = createApiClient();
