import { expect, test, type Page, type Route } from "@playwright/test";
import type { components } from "../../src/api/schema.d.ts";

type ErrorResponse = components["schemas"]["ErrorResponse"];
type FamilyGraph = components["schemas"]["FamilyGraph"];
type GraphMutationResponse = components["schemas"]["GraphMutationResponse"];
type GraphStateResponse = components["schemas"]["GraphStateResponse"];
type IngestionApplyRequest = components["schemas"]["IngestionApplyRequest"];
type IngestionExtractRequest = components["schemas"]["IngestionExtractRequest"];
type IngestionRecompileRequest =
  components["schemas"]["IngestionRecompileRequest"];
type IngestionRejectRequest = components["schemas"]["IngestionRejectRequest"];
type IngestionRejectResponse = components["schemas"]["IngestionRejectResponse"];
type IngestionStatusResponse = components["schemas"]["IngestionStatusResponse"];
type KinshipFromResponse = components["schemas"]["KinshipFromResponse"];
type Person = components["schemas"]["Person"];
type ProposalResponse = components["schemas"]["ProposalResponse"];
type UserResolutions = components["schemas"]["UserResolutions"];

const ANAND_ID = "11111111-1111-4111-8111-111111111111";
const MURUGAN_ID = "22222222-2222-4222-8222-222222222222";
const KAVITHA_ID = "33333333-3333-4333-8333-333333333333";
const SELVI_ID = "44444444-4444-4444-8444-444444444444";
const UNION_ID = "55555555-5555-4555-8555-555555555555";
const REQUEST_ID = "66666666-6666-4666-8666-666666666666";
const PROMPT_VERSION = "stage1-v1.1.0";
const TANGLISH_NOTE =
  "En chithi Kavitha lives in Madurai. Her daughter Selvi lives in Trichy.";
const XSS_QUOTE = "En chithi Kavitha <img src=x onerror=alert(1)>";
const STALE_SNAPSHOT_MESSAGE =
  "Tree changed while reviewing proposal; please re-extract.";
const APP_ORIGIN = "http://127.0.0.1:4173";

function makePerson(
  id: string,
  displayName: string,
  extra: Partial<Person> = {},
): Person {
  return {
    id,
    displayName,
    aliases: [],
    isPlaceholder: false,
    gender: "unknown",
    birthDate: null,
    deathDate: null,
    isLiving: true,
    nativePlace: null,
    notes: null,
    ...extra,
  };
}

function makeInitialGraph(): FamilyGraph {
  return {
    schemaVersion: 1,
    people: [
      makePerson(ANAND_ID, "Anand", { gender: "male", nativePlace: "Chennai" }),
      makePerson(MURUGAN_ID, "Murugan", {
        gender: "male",
        nativePlace: "Coimbatore",
      }),
    ],
    unions: [],
  };
}

function makeStatusResponse(): IngestionStatusResponse {
  return {
    ollamaReachable: true,
    modelConfigured: "gemma4:e4b",
    modelAvailable: true,
    modelLoaded: true,
    warmingUp: false,
    vramFullyResident: true,
    sizeBytes: 4000,
    sizeVramBytes: 4000,
    warnings: [],
    guidance: "Ready",
  };
}

function makeExtraction(): ProposalResponse["extraction"] {
  return {
    people: [
      {
        tempId: "p1",
        displayName: "Kavitha",
        aliases: [],
        gender: "female",
        isLiving: true,
        nativePlace: "Madurai",
        isPlaceholderHint: false,
        birthCirca: false,
        deathCirca: false,
      },
      {
        tempId: "p2",
        displayName: "Selvi",
        aliases: [],
        gender: "female",
        isLiving: true,
        nativePlace: "Trichy",
        isPlaceholderHint: false,
        birthCirca: false,
        deathCirca: false,
      },
    ],
    claims: [
      {
        claimId: "c1",
        subjectRef: "p1",
        objectRef: "ANCHOR",
        claimKind: "kinship_term",
        relationTerm: "chithi",
        sideHint: "unknown",
        seniorityHint: "younger",
        unionType: "unknown",
        unionStatus: "unknown",
        sourceQuote: XSS_QUOTE,
      },
      {
        claimId: "c2",
        subjectRef: "p1",
        objectRef: "p2",
        claimKind: "direct",
        directRelation: "parent_of",
        sideHint: "unknown",
        seniorityHint: "unknown",
        unionType: "unknown",
        unionStatus: "unknown",
        sourceQuote: "Her daughter Selvi lives in Trichy.",
      },
    ],
    ambiguityNotes: ["Chithi can refer to either maternal or paternal side."],
  };
}

function buildProposal(
  snapshotId: number,
  anchorPersonId: string | null,
  resolutions: UserResolutions = {},
): ProposalResponse {
  const skippedPeople = new Set(resolutions.skippedPersonTempIds ?? []);
  const skippedClaims = new Set(resolutions.skippedClaimIds ?? []);
  const termChoice = resolutions.termChoices?.c1 ?? null;
  const p1Skipped = skippedPeople.has("p1");
  const p2Skipped = skippedPeople.has("p2");
  const c1Skipped = skippedClaims.has("c1") || p1Skipped;
  const c1Resolved = c1Skipped || termChoice !== null;

  const peopleSummaries: ProposalResponse["diff"]["people"] = [];
  if (anchorPersonId === ANAND_ID) {
    peopleSummaries.push({
      tempId: null,
      personId: ANAND_ID,
      displayName: "Anand",
      gender: "male",
      isLiving: true,
      isPlaceholder: false,
      action: "anchor",
    });
  }
  if (!p1Skipped) {
    peopleSummaries.push({
      tempId: "p1",
      personId: KAVITHA_ID,
      displayName: "Kavitha",
      gender: "female",
      isLiving: true,
      isPlaceholder: false,
      action: "create",
    });
  }
  if (!p2Skipped) {
    peopleSummaries.push({
      tempId: "p2",
      personId: SELVI_ID,
      displayName: "Selvi",
      gender: "female",
      isLiving: true,
      isPlaceholder: false,
      action: "create",
    });
  }

  const newPeopleCount = (p1Skipped ? 0 : 1) + (p2Skipped ? 0 : 1);
  const includeUnion = !p1Skipped && !p2Skipped;
  const graphPeople = [...makeInitialGraph().people!];
  if (!p1Skipped) {
    graphPeople.push(
      makePerson(KAVITHA_ID, "Kavitha", {
        gender: "female",
        nativePlace: "Madurai",
      }),
    );
  }
  if (!p2Skipped) {
    graphPeople.push(
      makePerson(SELVI_ID, "Selvi", {
        gender: "female",
        nativePlace: "Trichy",
      }),
    );
  }

  return {
    baseSnapshotId: snapshotId,
    extraction: makeExtraction(),
    anchorPersonId,
    ambiguities: [
      {
        claimId: "c1",
        relationTerm: "chithi",
        subjectRef: "p1",
        subjectName: "Kavitha",
        objectRef: "ANCHOR",
        objectName: "Anand",
        candidates: [
          {
            patternKey: "mothers_younger_sister",
            englishLabel: "Mother's Younger Sister",
            taLabel: "Chithi / சித்தி",
            side: "maternal",
            seniority: "younger",
            targetGender: "female",
          },
          {
            patternKey: "fathers_younger_brothers_wife",
            englishLabel: "Father's Younger Brother's Wife",
            taLabel: "Chithi / சித்தி",
            side: "paternal",
            seniority: "younger",
            targetGender: "female",
          },
        ],
        selectedPatternKey: c1Skipped ? null : termChoice,
        isSkipped: c1Skipped,
        resolved: c1Resolved,
      },
    ],
    unresolvedAmbiguityCount: c1Resolved ? 0 : 1,
    fuzzyMatches: [],
    initialConflicts: [],
    fieldOverwrites: [],
    quarantinedClaims: [],
    warnings: [],
    diff: {
      newPeopleCount,
      updatedPeopleCount: 0,
      reusedPlaceholderCount: 0,
      newUnionsCount: includeUnion ? 1 : 0,
      updatedUnionsCount: 0,
      people: peopleSummaries,
      unions: includeUnion
        ? [
            {
              unionId: UNION_ID,
              unionKey: "new:p1",
              partnerIds: [KAVITHA_ID],
              partnerNames: ["Kavitha"],
              childIds: [SELVI_ID],
              childNames: ["Selvi"],
              unionType: "unknown",
              unionStatus: "unknown",
              birthOrderKnown: false,
              action: "create",
            },
          ]
        : [],
    },
    proposedGraph: {
      schemaVersion: 1,
      people: graphPeople,
      unions: includeUnion
        ? [
            {
              id: UNION_ID,
              partnerIds: [KAVITHA_ID],
              childIds: [SELVI_ID],
              unionType: "unknown",
              unionStatus: "unknown",
              birthOrderKnown: false,
            },
          ]
        : [],
    },
    metrics: {
      model: "gemma4:e4b",
      latencyMs: 320,
      promptTokens: 180,
      completionTokens: 90,
      retryTriggered: false,
      requestId: REQUEST_ID,
      promptVersion: PROMPT_VERSION,
    },
  };
}

interface MockApiOptions {
  staleOnApply?: boolean;
  allowExpected409?: boolean;
}

interface MockApiRecorder {
  extractCalls: IngestionExtractRequest[];
  recompileCalls: IngestionRecompileRequest[];
  applyCalls: IngestionApplyRequest[];
  rejectCalls: IngestionRejectRequest[];
  undoCalls: number;
  unexpectedRequests: string[];
  externalRequests: string[];
  consoleErrors: string[];
  pageErrors: string[];
  browserDialogs: string[];
}

function fulfillJson(route: Route, status: number, body: unknown): Promise<void> {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function setupMockEnvironment(
  page: Page,
  options: MockApiOptions = {},
): Promise<MockApiRecorder> {
  const recorder: MockApiRecorder = {
    extractCalls: [],
    recompileCalls: [],
    applyCalls: [],
    rejectCalls: [],
    undoCalls: 0,
    unexpectedRequests: [],
    externalRequests: [],
    consoleErrors: [],
    pageErrors: [],
    browserDialogs: [],
  };

  let currentSnapshotId = 1;
  let currentGraph: FamilyGraph = makeInitialGraph();
  let previousSnapshot: { snapshotId: number; graph: FamilyGraph } | null = null;
  let currentAnchorId: string | null = ANAND_ID;

  page.on("console", (msg) => {
    if (msg.type() !== "error") {
      return;
    }
    const text = msg.text();
    if (
      options.allowExpected409 &&
      /^Failed to load resource: the server responded with a status of 409\b/i.test(
        text,
      )
    ) {
      return;
    }
    recorder.consoleErrors.push(text);
  });
  page.on("pageerror", (error) => {
    recorder.pageErrors.push(error.message);
  });
  page.on("dialog", (dialog) => {
    recorder.browserDialogs.push(dialog.message());
    void dialog.dismiss();
  });

  await page.route(
    (url) =>
      (url.protocol === "http:" || url.protocol === "https:") &&
      url.origin !== APP_ORIGIN,
    async (route) => {
      recorder.externalRequests.push(route.request().url());
      await route.abort();
    },
  );

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const method = request.method();
    const url = new URL(request.url());
    const pathname = url.pathname;

    if (method === "GET" && pathname === "/api/graph") {
      const response: GraphStateResponse = {
        snapshotId: currentSnapshotId,
        canUndo: previousSnapshot !== null,
        graph: currentGraph,
        warnings: [],
      };
      await fulfillJson(route, 200, response);
      return;
    }

    if (method === "GET" && pathname === "/api/ingestion/status") {
      await fulfillJson(route, 200, makeStatusResponse());
      return;
    }

    if (method === "GET" && pathname.startsWith("/api/kinship/from/")) {
      const egoId = decodeURIComponent(
        pathname.slice("/api/kinship/from/".length),
      );
      const pack =
        url.searchParams.get("pack") === "ta-IN" ? "ta-IN" : "en-generic";
      const response: KinshipFromResponse = {
        egoId,
        pack,
        labels: {},
      };
      await fulfillJson(route, 200, response);
      return;
    }

    if (method === "POST" && pathname === "/api/ingestion/extract") {
      const body = request.postDataJSON() as IngestionExtractRequest;
      recorder.extractCalls.push(body);
      currentAnchorId = body.anchorPersonId ?? null;
      await fulfillJson(
        route,
        200,
        buildProposal(currentSnapshotId, currentAnchorId),
      );
      return;
    }

    if (method === "POST" && pathname === "/api/ingestion/recompile") {
      const body = request.postDataJSON() as IngestionRecompileRequest;
      recorder.recompileCalls.push(body);
      const resolutions = body.resolutions ?? {};
      const anchorId = resolutions.anchorPersonId ?? currentAnchorId;
      await fulfillJson(
        route,
        200,
        buildProposal(body.baseSnapshotId, anchorId, resolutions),
      );
      return;
    }

    if (method === "POST" && pathname === "/api/ingestion/reject") {
      const body = request.postDataJSON() as IngestionRejectRequest;
      recorder.rejectCalls.push(body);
      const response: IngestionRejectResponse = { recorded: true };
      await fulfillJson(route, 200, response);
      return;
    }

    if (method === "POST" && pathname === "/api/ingestion/apply") {
      const body = request.postDataJSON() as IngestionApplyRequest;
      recorder.applyCalls.push(body);
      if (options.staleOnApply) {
        const errorResponse: ErrorResponse = {
          error: {
            code: "ERR_STALE_SNAPSHOT",
            message: STALE_SNAPSHOT_MESSAGE,
            details: [],
          },
        };
        await fulfillJson(route, 409, errorResponse);
        return;
      }
      const nextProposal = buildProposal(
        body.baseSnapshotId,
        body.resolutions?.anchorPersonId ?? currentAnchorId,
        body.resolutions ?? {},
      );
      previousSnapshot = {
        snapshotId: currentSnapshotId,
        graph: currentGraph,
      };
      currentSnapshotId += 1;
      currentGraph = nextProposal.proposedGraph;
      const createdIds = nextProposal.diff.people
        .filter((p) => p.action === "create")
        .map((p) => p.personId);
      const response: GraphMutationResponse = {
        snapshotId: currentSnapshotId,
        canUndo: true,
        graph: currentGraph,
        warnings: [],
        affected: {
          createdPersonId: createdIds[0] ?? null,
          createdUnionId: null,
          updatedPersonIds: [],
          updatedUnionIds: [],
          deletedPersonIds: [],
          deletedUnionIds: [],
          prunedUnionIds: [],
        },
      };
      await fulfillJson(route, 200, response);
      return;
    }

    if (method === "POST" && pathname === "/api/graph/undo") {
      recorder.undoCalls += 1;
      if (previousSnapshot) {
        currentSnapshotId = previousSnapshot.snapshotId;
        currentGraph = previousSnapshot.graph;
        previousSnapshot = null;
      }
      const response: GraphMutationResponse = {
        snapshotId: currentSnapshotId,
        canUndo: false,
        graph: currentGraph,
        warnings: [],
        affected: {
          createdPersonId: null,
          createdUnionId: null,
          updatedPersonIds: [],
          updatedUnionIds: [],
          deletedPersonIds: [],
          deletedUnionIds: [],
          prunedUnionIds: [],
        },
      };
      await fulfillJson(route, 200, response);
      return;
    }

    recorder.unexpectedRequests.push(`${method} ${pathname}`);
    await fulfillJson(route, 500, {
      error: {
        code: "ERR_INTERNAL_ERROR",
        message: `Unexpected unmocked API route: ${method} ${pathname}`,
        details: [],
      },
    });
  });

  return recorder;
}

function assertCleanRuntime(recorder: MockApiRecorder): void {
  expect(recorder.unexpectedRequests).toEqual([]);
  expect(recorder.externalRequests).toEqual([]);
  expect(recorder.consoleErrors).toEqual([]);
  expect(recorder.pageErrors).toEqual([]);
  expect(recorder.browserDialogs).toEqual([]);
}

async function openAndExtractProposal(page: Page) {
  await page.getByRole("button", { name: "Import from Notes (AI)" }).click();
  const dialog = page.getByRole("dialog", { name: "Import from Notes (AI)" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText("Ready (gemma4:e4b)")).toBeVisible();
  await dialog
    .getByLabel(/Who is speaking in this note/i)
    .selectOption(ANAND_ID);
  await dialog.getByLabel("Family Notes").fill(TANGLISH_NOTE);
  await dialog.getByRole("button", { name: "Extract Proposal" }).click();
  await expect(
    dialog.getByRole("heading", { name: "Review Proposed Changes" }),
  ).toBeVisible();
  return dialog;
}

test.describe("Mocked AI Ingestion UI UAT", () => {
  test("1. NoteImportModal ready status, anchor selection, and Tanglish note extraction", async ({
    page,
  }) => {
    const recorder = await setupMockEnvironment(page);
    await page.goto("/");

    const canvas = page.getByRole("region", { name: "Family Tree Canvas" });
    await expect(canvas.getByRole("button", { name: /Anand/i })).toBeVisible();
    await expect(
      canvas.getByRole("button", { name: /Murugan/i }),
    ).toBeVisible();

    const dialog = await openAndExtractProposal(page);
    expect(recorder.extractCalls).toEqual([
      {
        noteText: TANGLISH_NOTE,
        anchorPersonId: ANAND_ID,
      },
    ]);
    await expect(
      dialog.getByRole("heading", { name: "Review Proposed Changes" }),
    ).toBeVisible();

    assertCleanRuntime(recorder);
  });

  test("2. DiffPreviewPanel XSS-safe sourceQuote, chithi ambiguity recompile, and selective gating", async ({
    page,
  }) => {
    const recorder = await setupMockEnvironment(page);
    await page.goto("/");

    const dialog = await openAndExtractProposal(page);

    // XSS safety: literal text shown, zero <img> nodes rendered, zero browser dialogs.
    await expect(dialog.getByText(XSS_QUOTE).first()).toBeVisible();
    await expect(dialog.locator("img")).toHaveCount(0);
    expect(recorder.browserDialogs).toEqual([]);

    // Unresolved chithi ambiguity keeps Approve All disabled.
    const approveButton = dialog.getByRole("button", { name: "Approve All" });
    await expect(approveButton).toBeDisabled();

    // Selecting exact branch triggers recompile (no extra /extract call) and enables Approve All.
    await dialog
      .getByLabel(/Meaning for chithi/i)
      .selectOption("mothers_younger_sister");
    await expect(approveButton).toBeEnabled();
    expect(recorder.extractCalls).toHaveLength(1);
    expect(recorder.recompileCalls).toHaveLength(1);
    expect(recorder.recompileCalls[0].resolutions?.termChoices).toEqual({
      c1: "mothers_younger_sister",
    });

    // Uncheck Selvi -> dependent relationship checkbox auto-unchecks & disables with reason,
    // entity link select disables, and primary action switches to Apply Selected.
    await dialog
      .getByRole("checkbox", { name: "Include person Selvi" })
      .uncheck();
    const dependentCheckbox = dialog.getByRole("checkbox", {
      name: "Include relationship: Kavitha — Parent of Selvi",
    });
    await expect(dependentCheckbox).not.toBeChecked();
    await expect(dependentCheckbox).toBeDisabled();
    await expect(
      dialog.getByText("Skipped because Selvi is unchecked"),
    ).toBeVisible();
    await expect(
      dialog.getByLabel("Link to Existing Person for Selvi"),
    ).toBeDisabled();
    const applySelectedButton = dialog.getByRole("button", {
      name: "Apply Selected",
    });
    await expect(applySelectedButton).toBeVisible();
    await expect(applySelectedButton).toBeEnabled();

    // Uncheck remaining person Kavitha -> Apply Selected disables and empty-apply hint appears.
    await dialog
      .getByRole("checkbox", { name: "Include person Kavitha" })
      .uncheck();
    await expect(applySelectedButton).toBeDisabled();
    await expect(
      dialog.getByText(
        "Select at least one person or relationship to apply, or click Reject All.",
      ),
    ).toBeVisible();

    // Re-check Kavitha -> Apply Selected re-enables.
    await dialog
      .getByRole("checkbox", { name: "Include person Kavitha" })
      .check();
    await expect(applySelectedButton).toBeEnabled();

    assertCleanRuntime(recorder);
  });

  test("3. Reject All outcome and partial Apply Selected with skippedPersonTempIds", async ({
    page,
  }) => {
    const recorder = await setupMockEnvironment(page);
    await page.goto("/");

    const canvas = page.getByRole("region", { name: "Family Tree Canvas" });
    await expect(page.getByText("2 people")).toBeVisible();

    // Reject All records metadata, closes modal, and leaves canvas count unchanged.
    const firstDialog = await openAndExtractProposal(page);
    await firstDialog.getByRole("button", { name: "Reject All" }).click();
    await expect(firstDialog).toBeHidden();
    expect(recorder.rejectCalls).toHaveLength(1);
    expect(recorder.rejectCalls[0]).toMatchObject({
      requestId: REQUEST_ID,
      promptVersion: PROMPT_VERSION,
    });
    await expect(page.getByText("2 people")).toBeVisible();
    await expect(canvas.getByRole("button", { name: /Kavitha/i })).toHaveCount(
      0,
    );

    // Re-open, extract, resolve ambiguity, exclude Selvi, and click Apply Selected.
    const secondDialog = await openAndExtractProposal(page);
    await secondDialog
      .getByLabel(/Meaning for chithi/i)
      .selectOption("mothers_younger_sister");
    await secondDialog
      .getByRole("checkbox", { name: "Include person Selvi" })
      .uncheck();
    await secondDialog.getByRole("button", { name: "Apply Selected" }).click();

    await expect(secondDialog).toBeHidden();
    expect(recorder.applyCalls).toHaveLength(1);
    expect(recorder.applyCalls[0]).toMatchObject({
      requestId: REQUEST_ID,
      promptVersion: PROMPT_VERSION,
    });
    expect(recorder.applyCalls[0].resolutions?.skippedPersonTempIds).toEqual([
      "p2",
    ]);
    await expect(page.getByText("3 people")).toBeVisible();
    await expect(
      canvas.getByRole("button", { name: /Kavitha/i }),
    ).toBeVisible();
    await expect(canvas.getByRole("button", { name: /Selvi/i })).toHaveCount(0);

    assertCleanRuntime(recorder);
  });

  test("4. 409 ERR_STALE_SNAPSHOT keeps modal open with alert and leaves canvas unchanged", async ({
    page,
  }) => {
    const recorder = await setupMockEnvironment(page, {
      staleOnApply: true,
      allowExpected409: true,
    });
    await page.goto("/");

    const canvas = page.getByRole("region", { name: "Family Tree Canvas" });
    const dialog = await openAndExtractProposal(page);
    await dialog
      .getByLabel(/Meaning for chithi/i)
      .selectOption("mothers_younger_sister");
    await dialog.getByRole("button", { name: "Approve All" }).click();

    await expect(dialog).toBeVisible();
    await expect(dialog.getByRole("alert")).toContainText(
      STALE_SNAPSHOT_MESSAGE,
    );
    expect(recorder.applyCalls).toHaveLength(1);
    await expect(page.getByText("2 people")).toBeVisible();
    await expect(canvas.getByRole("button", { name: /Kavitha/i })).toHaveCount(
      0,
    );
    await expect(canvas.getByRole("button", { name: /Selvi/i })).toHaveCount(0);

    assertCleanRuntime(recorder);
  });

  test("5. 1-click Undo after partial AI batch apply restores pre-apply canvas and disables Undo", async ({
    page,
  }) => {
    const recorder = await setupMockEnvironment(page);
    await page.goto("/");

    const canvas = page.getByRole("region", { name: "Family Tree Canvas" });
    const undoButton = page.getByRole("button", { name: "Undo" });
    await expect(undoButton).toBeDisabled();

    const dialog = await openAndExtractProposal(page);
    await dialog
      .getByLabel(/Meaning for chithi/i)
      .selectOption("mothers_younger_sister");
    await dialog
      .getByRole("checkbox", { name: "Include person Selvi" })
      .uncheck();
    await dialog.getByRole("button", { name: "Apply Selected" }).click();

    await expect(dialog).toBeHidden();
    await expect(page.getByText("3 people")).toBeVisible();
    await expect(
      canvas.getByRole("button", { name: /Kavitha/i }),
    ).toBeVisible();
    await expect(undoButton).toBeEnabled();

    await undoButton.click();
    expect(recorder.undoCalls).toBe(1);
    await expect(page.getByText("2 people")).toBeVisible();
    await expect(canvas.getByRole("button", { name: /Kavitha/i })).toHaveCount(
      0,
    );
    await expect(undoButton).toBeDisabled();

    assertCleanRuntime(recorder);
  });
});
