import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  ApiClientError,
  type FamilyGraph,
  type IngestionStatusResponse,
  type Person,
  type ProposalResponse,
} from "../../../api/client";
import { NoteImportModal } from "../index";

const ALICE_ID = "11111111-1111-4111-8111-111111111111";
const SENTHIL_R_ID = "22222222-2222-4222-8222-222222222222";
const KAVITHA_ID = "33333333-3333-4333-8333-333333333333";
const SAMPLE_REQUEST_ID = "11111111-1111-4111-8111-111111111111";
const SAMPLE_PROMPT_VERSION = "stage1-v1.0.0";

function makePerson(id: string, displayName: string, extra: Partial<Person> = {}): Person {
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

const SAMPLE_GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson(ALICE_ID, "Alice", { gender: "female" }),
    makePerson(SENTHIL_R_ID, "R. Senthil", { gender: "male", nativePlace: "Madurai" }),
    makePerson(KAVITHA_ID, "Kavitha", { gender: "female" }),
  ],
  unions: [],
};

function makeStatus(overrides: Partial<IngestionStatusResponse> = {}): IngestionStatusResponse {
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
    ...overrides,
  };
}

function makeProposal(overrides: Partial<ProposalResponse> = {}): ProposalResponse {
  return {
    baseSnapshotId: 7,
    extraction: {
      people: [
        {
          tempId: "p1",
          displayName: "Kavitha",
          aliases: [],
          gender: "female",
          isPlaceholderHint: false,
          birthCirca: false,
          deathCirca: false,
        },
        {
          tempId: "p2",
          displayName: "M. Senthil",
          aliases: [],
          gender: "male",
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
        },
        {
          claimId: "c2",
          subjectRef: "p2",
          objectRef: "ANCHOR",
          claimKind: "kinship_term",
          relationTerm: "cousin_unknown",
          sideHint: "unknown",
          seniorityHint: "unknown",
          unionType: "unknown",
          unionStatus: "unknown",
        },
      ],
      ambiguityNotes: ["Note mentions chithi without mother's or father's side."],
    },
    anchorPersonId: ALICE_ID,
    ambiguities: [
      {
        claimId: "c1",
        relationTerm: "chithi",
        subjectRef: "p1",
        subjectName: "Kavitha",
        objectRef: "ANCHOR",
        objectName: "Alice",
        candidates: [
          {
            patternKey: "mother_younger_sister",
            englishLabel: "Mother's Younger Sister",
            taLabel: "Chithi / சித்தி",
            side: "maternal",
            seniority: "younger",
            targetGender: "female",
          },
          {
            patternKey: "father_younger_brother_wife",
            englishLabel: "Father's Younger Brother's Wife",
            taLabel: "Chithi / சித்தி",
            side: "paternal",
            seniority: "younger",
            targetGender: "female",
          },
        ],
        selectedPatternKey: null,
        isSkipped: false,
        resolved: false,
      },
    ],
    unresolvedAmbiguityCount: 1,
    fuzzyMatches: [
      {
        tempId: "p1",
        extractedName: "Kavitha",
        candidatePersonId: KAVITHA_ID,
        candidateDisplayName: "Kavitha",
        similarity: 1.0,
        matchedVia: "displayName",
      },
    ],
    initialConflicts: [
      {
        tempId: "p2",
        extractedName: "M. Senthil",
        existingPersonId: SENTHIL_R_ID,
        existingDisplayName: "R. Senthil",
        extractedInitials: ["M"],
        existingInitials: ["R"],
        reason: "Patronymic initials differ (M vs R).",
      },
    ],
    fieldOverwrites: [
      {
        personId: KAVITHA_ID,
        personDisplayName: "Kavitha",
        tempId: "p1",
        field: "nativePlace",
        existingValue: "Trichy",
        proposedValue: "Thanjavur",
      },
    ],
    quarantinedClaims: [
      {
        claimId: "c2",
        reasonCode: "WARN_UNMAPPED_KINSHIP_TERM",
        reason: "Could not map kinship term 'cousin_unknown'.",
        warningCode: "WARN_UNMAPPED_KINSHIP_TERM",
      },
    ],
    warnings: [],
    diff: {
      newPeopleCount: 1,
      updatedPeopleCount: 1,
      reusedPlaceholderCount: 0,
      newUnionsCount: 1,
      updatedUnionsCount: 0,
      people: [
        {
          tempId: null,
          personId: ALICE_ID,
          displayName: "Alice",
          gender: "female",
          isLiving: true,
          isPlaceholder: false,
          action: "anchor",
        },
        {
          tempId: "p1",
          personId: KAVITHA_ID,
          displayName: "Kavitha",
          gender: "female",
          isLiving: null,
          isPlaceholder: false,
          action: "update",
        },
      ],
      unions: [
        {
          unionId: "44444444-4444-4444-8444-444444444444",
          unionKey: `new:ex:${ALICE_ID}+ex:${KAVITHA_ID}`,
          partnerIds: [ALICE_ID, KAVITHA_ID],
          partnerNames: ["Alice", "Kavitha"],
          childIds: [],
          childNames: [],
          unionType: "unknown",
          unionStatus: "unknown",
          birthOrderKnown: false,
          action: "create",
        },
      ],
    },
    proposedGraph: SAMPLE_GRAPH,
    metrics: {
      model: "gemma4:e4b",
      latencyMs: 420,
      promptTokens: 200,
      completionTokens: 80,
      retryTriggered: false,
      requestId: SAMPLE_REQUEST_ID,
      promptVersion: SAMPLE_PROMPT_VERSION,
    },
    ...overrides,
  };
}

function makeMockIngestionClient() {
  return {
    getIngestionStatus: vi.fn().mockResolvedValue(makeStatus()),
    extractFromNotes: vi.fn(),
    recompileIngestion: vi.fn(),
    rejectIngestion: vi.fn().mockResolvedValue({ recorded: true }),
  };
}

describe("NoteImportModal", () => {
  it("returns null and emits zero requests when closed or in Demo Mode", () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();

    const { rerender, container } = render(
      <NoteImportModal
        isOpen={false}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={onClose}
      />,
    );
    expect(container).toBeEmptyDOMElement();

    rerender(
      <NoteImportModal
        isOpen={true}
        isDemoMode={true}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={onClose}
      />,
    );
    expect(container).toBeEmptyDOMElement();
    expect(client.getIngestionStatus).not.toHaveBeenCalled();
  });

  it("displays Ollama off, Model missing + pull command, Retry recovery, and WARN_VRAM_OFFLOAD notice", async () => {
    const client = makeMockIngestionClient();
    vi.mocked(client.getIngestionStatus)
      .mockResolvedValueOnce(
        makeStatus({
          ollamaReachable: false,
          modelAvailable: false,
          modelLoaded: false,
          vramFullyResident: null,
          guidance: "Local Ollama is not running. Start Ollama and click Retry.",
        }),
      )
      .mockResolvedValueOnce(
        makeStatus({
          ollamaReachable: true,
          modelAvailable: false,
          modelLoaded: false,
          vramFullyResident: null,
          guidance: "Model not found locally. Run: ollama pull gemma4:e4b",
        }),
      )
      .mockResolvedValueOnce(
        makeStatus({
          ollamaReachable: true,
          modelAvailable: true,
          modelLoaded: true,
          vramFullyResident: false,
          warnings: [
            {
              code: "WARN_VRAM_OFFLOAD",
              message: "Model partially offloaded to system RAM.",
            },
          ],
        }),
      );

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ollama off")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Extract Proposal" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(screen.getByText("Model missing")).toBeInTheDocument();
    });
    expect(screen.getByText(/ollama pull gemma4:e4b/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });
    expect(screen.getByTestId("vram-offload-notice")).toHaveTextContent(
      "Model partially offloaded to system RAM.",
    );
  });

  it("renders ambiguities, initial conflicts, entity links, overwrites, quarantined claims, preserves anchorPersonId on recompile/apply, and supports Skip", async () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();

    const p1 = makeProposal();
    const p2 = makeProposal({
      ambiguities: [
        {
          ...p1.ambiguities[0],
          isSkipped: true,
          resolved: true,
        },
      ],
      unresolvedAmbiguityCount: 0,
    });
    const p3 = makeProposal({
      ...p2,
      fuzzyMatches: [],
    });

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(p1);
    vi.mocked(client.recompileIngestion)
      .mockResolvedValueOnce(p2)
      .mockResolvedValueOnce(p3);

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        defaultAnchorPersonId={ALICE_ID}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={onClose}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    expect(
      screen.getByLabelText("Who is speaking in this note? (Optional Anchor)"),
    ).toHaveValue(ALICE_ID);

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "En chithi Kavitha, M. Senthil" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));

    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    // Verify conflicts, overwrites, quarantined claims, fuzzy suggestions
    expect(screen.getByTestId("initial-conflicts-section")).toHaveTextContent(
      "M. Senthil",
    );
    expect(screen.getByTestId("initial-conflicts-section")).toHaveTextContent(
      "R. Senthil",
    );
    expect(screen.getByTestId("field-overwrites-section")).toHaveTextContent(
      "Thanjavur",
    );
    expect(screen.getByTestId("quarantined-claims-section")).toHaveTextContent(
      "cousin_unknown",
    );
    expect(screen.getByTestId("entity-links-section")).toHaveTextContent(
      "Possible match: Kavitha (100%)",
    );

    // Approve All disabled while ambiguity unresolved
    expect(screen.getByRole("button", { name: "Approve All" })).toBeDisabled();

    // Skip the ambiguity claim -> triggers recompile with anchorPersonId preserved
    fireEvent.change(screen.getByLabelText(/Meaning for chithi/i), {
      target: { value: "__SKIP__" },
    });

    await waitFor(() => {
      expect(client.recompileIngestion).toHaveBeenNthCalledWith(1, {
        baseSnapshotId: 7,
        extraction: p1.extraction,
        resolutions: {
          anchorPersonId: ALICE_ID,
          termChoices: {},
          entityLinks: {},
          skippedClaimIds: ["c1"],
          personOverrides: {},
          unionOverrides: {},
        },
      });
    });

    // Link Kavitha to existing person -> triggers recompile preserving skippedClaimIds & anchorPersonId
    fireEvent.change(
      screen.getByLabelText("Link to Existing Person for Kavitha"),
      { target: { value: KAVITHA_ID } },
    );

    await waitFor(() => {
      expect(client.recompileIngestion).toHaveBeenNthCalledWith(2, {
        baseSnapshotId: 7,
        extraction: p1.extraction,
        resolutions: {
          anchorPersonId: ALICE_ID,
          termChoices: {},
          entityLinks: { p1: KAVITHA_ID },
          skippedClaimIds: ["c1"],
          personOverrides: {},
          unionOverrides: {},
        },
      });
    });

    const approveBtn = screen.getByRole("button", { name: "Approve All" });
    expect(approveBtn).toBeEnabled();
    fireEvent.click(approveBtn);

    await waitFor(() => {
      expect(onApply).toHaveBeenCalledWith({
        baseSnapshotId: 7,
        extraction: p1.extraction,
        resolutions: {
          anchorPersonId: ALICE_ID,
          termChoices: {},
          entityLinks: { p1: KAVITHA_ID },
          skippedClaimIds: ["c1"],
          personOverrides: {},
          unionOverrides: {},
        },
        requestId: SAMPLE_REQUEST_ID,
        promptVersion: SAMPLE_PROMPT_VERSION,
      });
    });
  });

  it("handles 429/502/503 extract errors with manual guidance and 409 stale snapshot on apply without losing review state", async () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockRejectedValueOnce(
      new ApiClientError("Tree changed while reviewing proposal; please re-extract.", {
        status: 409,
        code: "ERR_STALE_SNAPSHOT",
      }),
    );

    vi.mocked(client.extractFromNotes)
      .mockRejectedValueOnce(
        new ApiClientError("Busy", { status: 429, code: "ERR_INGESTION_BUSY" }),
      )
      .mockRejectedValueOnce(
        new ApiClientError("Bad schema", {
          status: 502,
          code: "ERR_LLM_SCHEMA_FAILED",
        }),
      )
      .mockRejectedValueOnce(
        new ApiClientError("Offline", {
          status: 503,
          code: "ERR_OLLAMA_UNAVAILABLE",
        }),
      )
      .mockResolvedValueOnce(
        makeProposal({ ambiguities: [], unresolvedAmbiguityCount: 0 }),
      );

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "My aunt Kavitha" },
    });

    const extractBtn = screen.getByRole("button", { name: "Extract Proposal" });

    fireEvent.click(extractBtn);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /already running.*manually/i,
      );
    });

    fireEvent.click(extractBtn);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/add people manually/i);
    });

    fireEvent.click(extractBtn);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /Start Ollama and click Retry/i,
      );
    });

    // Now succeed extract, then fail apply with 409 stale snapshot
    fireEvent.click(extractBtn);
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Approve All" }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Tree changed/i);
    });
    expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
  });

  it("treats Reject All as best-effort telemetry and always closes cleanly even if reject fails", async () => {
    const client = makeMockIngestionClient();
    const onClose = vi.fn();
    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(
      makeProposal({ ambiguities: [], unresolvedAmbiguityCount: 0 }),
    );
    vi.mocked(client.rejectIngestion).mockRejectedValueOnce(
      new ApiClientError("Network down", { status: 0, code: "ERR_NETWORK" }),
    );

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={onClose}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "My aunt Kavitha" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Reject All" }));

    await waitFor(() => {
      expect(client.rejectIngestion).toHaveBeenCalledWith({
        claimedCount: 2,
        ambiguityCount: 0,
        quarantinedCount: 1,
        requestId: SAMPLE_REQUEST_ID,
        promptVersion: SAMPLE_PROMPT_VERSION,
      });
      expect(onClose).toHaveBeenCalledTimes(1);
    });
  });

  it("discards stale in-flight extract responses after closing and reopening", async () => {
    const client = makeMockIngestionClient();
    let resolveStaleExtract!: (val: ProposalResponse) => void;
    const stalePromise = new Promise<ProposalResponse>((resolve) => {
      resolveStaleExtract = resolve;
    });
    vi.mocked(client.extractFromNotes).mockReturnValueOnce(stalePromise);

    const { rerender } = render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "Stale note" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    expect(screen.getByRole("button", { name: "Extracting..." })).toBeDisabled();

    // Close modal while extract is in flight
    rerender(
      <NoteImportModal
        isOpen={false}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    // Reopen fresh
    rerender(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    // Resolve stale extract -> must be ignored
    resolveStaleExtract(
      makeProposal({ ambiguities: [], unresolvedAmbiguityCount: 0 }),
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });
    expect(within(screen.getByRole("dialog")).queryByTestId("diff-preview-panel")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Family Notes")).toHaveValue("");
  });

  it("supports non-blocking inline Person/Union overrides, Set Married · Active shortcut, and Ordered children badge", async () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockResolvedValue(undefined);
    const unionKey = "new:tmp:p1+tmp:p2";

    const propInitial = makeProposal({
      ambiguities: [],
      unresolvedAmbiguityCount: 0,
      fuzzyMatches: [],
      initialConflicts: [],
      fieldOverwrites: [],
      quarantinedClaims: [],
      diff: {
        newPeopleCount: 2,
        updatedPeopleCount: 0,
        reusedPlaceholderCount: 0,
        newUnionsCount: 1,
        updatedUnionsCount: 0,
        people: [
          {
            tempId: "p1",
            personId: "55555555-5555-4555-8555-555555555551",
            displayName: "Sundar",
            gender: "unknown",
            isLiving: null,
            isPlaceholder: false,
            action: "create",
          },
          {
            tempId: "p2",
            personId: "55555555-5555-4555-8555-555555555552",
            displayName: "Revathi",
            gender: "female",
            isLiving: true,
            isPlaceholder: false,
            action: "create",
          },
        ],
        unions: [
          {
            unionId: "66666666-6666-4666-8666-666666666661",
            unionKey,
            partnerIds: [
              "55555555-5555-4555-8555-555555555551",
              "55555555-5555-4555-8555-555555555552",
            ],
            partnerNames: ["Sundar", "Revathi"],
            childIds: [ALICE_ID, KAVITHA_ID],
            childNames: ["Alice", "Kavitha"],
            unionType: "unknown",
            unionStatus: "unknown",
            birthOrderKnown: true,
            action: "create",
          },
        ],
      },
    });

    const propAfterGender = {
      ...propInitial,
      diff: {
        ...propInitial.diff,
        people: [
          { ...propInitial.diff.people[0], gender: "male" as const },
          propInitial.diff.people[1],
        ],
      },
    };
    const propAfterLiving = {
      ...propAfterGender,
      diff: {
        ...propAfterGender.diff,
        people: [
          { ...propAfterGender.diff.people[0], isLiving: true },
          propAfterGender.diff.people[1],
        ],
      },
    };
    const propAfterUnionShortcut = {
      ...propAfterLiving,
      diff: {
        ...propAfterLiving.diff,
        unions: [
          {
            ...propAfterLiving.diff.unions[0],
            unionType: "marriage" as const,
            unionStatus: "active" as const,
          },
        ],
      },
    };

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(propInitial);
    vi.mocked(client.recompileIngestion)
      .mockResolvedValueOnce(propAfterGender)
      .mockResolvedValueOnce(propAfterLiving)
      .mockResolvedValueOnce(propAfterUnionShortcut);

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        defaultAnchorPersonId={ALICE_ID}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "My appa Sundar and my amma Revathi." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));

    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    // Non-blocking: Approve All is already enabled even when fields are Unknown
    expect(screen.getByRole("button", { name: "Approve All" })).toBeEnabled();
    expect(screen.getByText("Ordered")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Gender for Sundar"), {
      target: { value: "male" },
    });
    await waitFor(() => {
      expect(client.recompileIngestion).toHaveBeenNthCalledWith(
        1,
        expect.objectContaining({
          resolutions: expect.objectContaining({
            personOverrides: { p1: { gender: "male" } },
          }),
        }),
      );
    });

    fireEvent.change(screen.getByLabelText("Living status for Sundar"), {
      target: { value: "living" },
    });
    await waitFor(() => {
      expect(client.recompileIngestion).toHaveBeenNthCalledWith(
        2,
        expect.objectContaining({
          resolutions: expect.objectContaining({
            personOverrides: { p1: { gender: "male", isLiving: "living" } },
          }),
        }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Set Married · Active" }));
    await waitFor(() => {
      expect(client.recompileIngestion).toHaveBeenNthCalledWith(
        3,
        expect.objectContaining({
          resolutions: expect.objectContaining({
            unionOverrides: {
              [unionKey]: { unionType: "marriage", unionStatus: "active" },
            },
          }),
        }),
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "Approve All" }));
    await waitFor(() => {
      expect(onApply).toHaveBeenCalledWith(
        expect.objectContaining({
          resolutions: expect.objectContaining({
            personOverrides: { p1: { gender: "male", isLiving: "living" } },
            unionOverrides: {
              [unionKey]: { unionType: "marriage", unionStatus: "active" },
            },
          }),
        }),
      );
    });
  });

  it("shows Warming up... pill and guidance, keeps textarea enabled while disabling Extract, and auto-polls to Ready without flashing Checking local AI...", async () => {
    vi.useFakeTimers();
    try {
      const client = makeMockIngestionClient();
      vi.mocked(client.getIngestionStatus)
        .mockResolvedValueOnce(
          makeStatus({
            ollamaReachable: true,
            modelAvailable: true,
            modelLoaded: false,
            warmingUp: true,
            vramFullyResident: null,
            guidance:
              "Warming up gemma4:e4b in the background. You can start typing your note now.",
          }),
        )
        .mockResolvedValueOnce(
          makeStatus({
            ollamaReachable: true,
            modelAvailable: true,
            modelLoaded: false,
            warmingUp: true,
            vramFullyResident: null,
            guidance: "",
          }),
        )
        .mockResolvedValueOnce(
          makeStatus({
            ollamaReachable: true,
            modelAvailable: true,
            modelLoaded: true,
            warmingUp: false,
            vramFullyResident: true,
            guidance: "Ready",
          }),
        );

      render(
        <NoteImportModal
          isOpen={true}
          isDemoMode={false}
          graph={SAMPLE_GRAPH}
          isApplying={false}
          client={client}
          onApplyProposal={vi.fn()}
          onClose={vi.fn()}
        />,
      );

      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });

      const banner = screen.getByTestId("ollama-status-banner");
      expect(banner).toHaveTextContent("Warming up...");
      expect(screen.getByTestId("ollama-warming-notice")).toHaveTextContent(
        "Warming up gemma4:e4b in the background. You can start typing your note now.",
      );

      const textarea = screen.getByLabelText("Family Notes");
      expect(textarea).toBeEnabled();
      fireEvent.change(textarea, {
        target: { value: "My periyappa Muthu lives in Madurai." },
      });
      expect(
        screen.getByLabelText("Who is speaking in this note? (Optional Anchor)"),
      ).toBeEnabled();
      expect(
        screen.getByRole("button", { name: "Extract Proposal" }),
      ).toBeDisabled();

      // First background poll tick: still warming up, empty guidance falls back cleanly, no Checking flash
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1500);
      });
      expect(client.getIngestionStatus).toHaveBeenCalledTimes(2);
      expect(
        within(banner).queryByText("Checking local AI..."),
      ).not.toBeInTheDocument();
      expect(banner).toHaveTextContent("Warming up...");
      expect(screen.getByTestId("ollama-warming-notice")).toHaveTextContent(
        "Warming up local AI model in the background. You can start typing your note now.",
      );
      expect(
        screen.getByRole("button", { name: "Extract Proposal" }),
      ).toBeDisabled();

      // Second background poll tick: flips to ready automatically without Retry click
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1500);
      });
      expect(client.getIngestionStatus).toHaveBeenCalledTimes(3);
      expect(banner).toHaveTextContent("Ready (gemma4:e4b)");
      expect(
        screen.queryByTestId("ollama-warming-notice"),
      ).not.toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: "Extract Proposal" }),
      ).toBeEnabled();

      // Polling stops once ready
      await act(async () => {
        await vi.advanceTimersByTimeAsync(4500);
      });
      expect(client.getIngestionStatus).toHaveBeenCalledTimes(3);
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows error state with Retry if a background warm-up poll fails", async () => {
    vi.useFakeTimers();
    try {
      const client = {
        getIngestionStatus: vi
          .fn()
          .mockResolvedValueOnce(
            makeStatus({
              modelLoaded: false,
              warmingUp: true,
              guidance: "Warming up gemma4:e4b in the background.",
            }),
          )
          .mockRejectedValueOnce(
            new ApiClientError("Network down", {
              status: 0,
              code: "ERR_NETWORK",
            }),
          )
          .mockResolvedValueOnce(
            makeStatus({
              modelLoaded: true,
              warmingUp: false,
              guidance: "Local AI ready.",
            }),
          ),
        extractFromNotes: vi.fn(),
        recompileIngestion: vi.fn(),
        rejectIngestion: vi.fn().mockResolvedValue({ recorded: true }),
      };

      render(
        <NoteImportModal
          isOpen={true}
          isDemoMode={false}
          graph={SAMPLE_GRAPH}
          isApplying={false}
          client={client}
          onApplyProposal={vi.fn().mockResolvedValue(undefined)}
          onClose={vi.fn()}
        />,
      );

      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(screen.getByTestId("ollama-status-banner")).toHaveTextContent(
        "Warming up...",
      );

      await act(async () => {
        await vi.advanceTimersByTimeAsync(1500);
      });
      expect(screen.getByTestId("ollama-status-banner")).toHaveTextContent(
        "AI check failed",
      );
      expect(screen.queryByTestId("ollama-warming-notice")).not.toBeInTheDocument();

      const retryBtn = screen.getByRole("button", { name: "Retry" });
      await act(async () => {
        fireEvent.click(retryBtn);
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(screen.getByTestId("ollama-status-banner")).toHaveTextContent(
        "Ready (gemma4:e4b)",
      );
      fireEvent.change(screen.getByLabelText("Family Notes"), {
        target: { value: "My periyappa Muthu lives in Madurai." },
      });
      expect(
        screen.getByRole("button", { name: "Extract Proposal" }),
      ).toBeEnabled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("annotates duplicate existing vs new names in union rows, shows link hint, and formats Link to Existing Person with disambiguators (#59)", async () => {
    const EXISTING_ARUN_1 = "aaaa1111-1111-4111-8111-111111111111";
    const EXISTING_ARUN_2 = "aaaa2222-2222-4222-8222-222222222222";
    const NEW_ARUN_ID = "bbbb3333-3333-4333-8333-333333333333";

    const dupGraph: FamilyGraph = {
      schemaVersion: 1,
      people: [
        makePerson(ALICE_ID, "Alice", { gender: "female" }),
        makePerson(EXISTING_ARUN_1, "Arun", {
          gender: "male",
          birthDate: { year: 1990, month: null, day: null, circa: false, dateNote: null },
          nativePlace: "Madurai",
        }),
        makePerson(EXISTING_ARUN_2, "Arun", {
          gender: "male",
          birthDate: { year: 2015, month: null, day: null, circa: false, dateNote: null },
          nativePlace: "Salem",
        }),
      ],
      unions: [],
    };

    const client = makeMockIngestionClient();
    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(
      makeProposal({
        ambiguities: [],
        unresolvedAmbiguityCount: 0,
        fuzzyMatches: [],
        initialConflicts: [],
        fieldOverwrites: [],
        quarantinedClaims: [],
        extraction: {
          people: [
            {
              tempId: "p_new_arun",
              displayName: "Arun",
              aliases: [],
              gender: "male",
              isPlaceholderHint: false,
              birthCirca: false,
              deathCirca: false,
            },
          ],
          claims: [],
          ambiguityNotes: [],
        },
        diff: {
          newPeopleCount: 1,
          updatedPeopleCount: 0,
          reusedPlaceholderCount: 0,
          newUnionsCount: 0,
          updatedUnionsCount: 1,
          people: [
            {
              tempId: "p_new_arun",
              personId: NEW_ARUN_ID,
              displayName: "Arun",
              gender: "male",
              isLiving: true,
              isPlaceholder: false,
              action: "create",
            },
          ],
          unions: [
            {
              unionId: "cccc4444-4444-4444-8444-444444444444",
              unionKey: `upd:${ALICE_ID}`,
              partnerIds: [ALICE_ID],
              partnerNames: ["Alice"],
              childIds: [EXISTING_ARUN_1, EXISTING_ARUN_2, NEW_ARUN_ID],
              childNames: ["Arun", "Arun", "Arun"],
              unionType: "marriage",
              unionStatus: "active",
              birthOrderKnown: false,
              action: "update",
            },
          ],
        },
      }),
    );

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={dupGraph}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "Arun is Alice's son" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));

    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    const diffPanel = screen.getByTestId("diff-preview-panel");
    expect(diffPanel).toHaveTextContent("Arun (existing; b. 1990 · Madurai)");
    expect(diffPanel).toHaveTextContent("Arun (existing; b. 2015 · Salem)");
    expect(diffPanel).toHaveTextContent("Arun (new)");
    expect(diffPanel).toHaveTextContent(
      "Same name appears as both existing and new — link matching people in 'Link to Existing Person' above to avoid duplicates.",
    );

    const linkSelect = screen.getByLabelText("Link to Existing Person for Arun");
    expect(within(linkSelect).getByText("Arun (b. 1990 · Madurai)")).toBeInTheDocument();
    expect(within(linkSelect).getByText("Arun (b. 2015 · Salem)")).toBeInTheDocument();
  });

  it("forwards requestId and promptVersion on direct Approve All (#66)", async () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockResolvedValue(undefined);
    const proposal = makeProposal({
      ambiguities: [],
      unresolvedAmbiguityCount: 0,
    });

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(proposal);

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        defaultAnchorPersonId={ALICE_ID}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "My aunt Kavitha" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Approve All" }));

    await waitFor(() => {
      expect(onApply).toHaveBeenCalledWith({
        baseSnapshotId: proposal.baseSnapshotId,
        extraction: proposal.extraction,
        resolutions: {
          anchorPersonId: ALICE_ID,
          termChoices: {},
          entityLinks: {},
          skippedClaimIds: [],
          personOverrides: {},
          unionOverrides: {},
        },
        requestId: SAMPLE_REQUEST_ID,
        promptVersion: SAMPLE_PROMPT_VERSION,
      });
    });
  });

  it("preserves original requestId and promptVersion across recompile when recompile returns metrics: null (#66)", async () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockResolvedValue(undefined);

    const initialProposal = makeProposal();
    const recompiledProposal = makeProposal({
      ambiguities: [
        {
          ...initialProposal.ambiguities[0],
          selectedPatternKey: "mother_younger_sister",
          resolved: true,
        },
      ],
      unresolvedAmbiguityCount: 0,
      metrics: null,
    });

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(initialProposal);
    vi.mocked(client.recompileIngestion).mockResolvedValueOnce(recompiledProposal);

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        defaultAnchorPersonId={ALICE_ID}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "En chithi Kavitha" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText(/Meaning for chithi/i), {
      target: { value: "mother_younger_sister" },
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Approve All" })).toBeEnabled();
    });

    fireEvent.click(screen.getByRole("button", { name: "Approve All" }));

    await waitFor(() => {
      expect(onApply).toHaveBeenCalledWith({
        baseSnapshotId: recompiledProposal.baseSnapshotId,
        extraction: recompiledProposal.extraction,
        resolutions: {
          anchorPersonId: ALICE_ID,
          termChoices: { c1: "mother_younger_sister" },
          entityLinks: {},
          skippedClaimIds: [],
          personOverrides: {},
          unionOverrides: {},
        },
        requestId: SAMPLE_REQUEST_ID,
        promptVersion: SAMPLE_PROMPT_VERSION,
      });
    });
  });

  it("forwards requestId and promptVersion on Reject All (#66)", async () => {
    const client = makeMockIngestionClient();
    const onClose = vi.fn();

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(makeProposal());

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        isApplying={false}
        client={client}
        onApplyProposal={vi.fn()}
        onClose={onClose}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "En chithi Kavitha" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Reject All" }));

    await waitFor(() => {
      expect(client.rejectIngestion).toHaveBeenCalledWith({
        claimedCount: 2,
        ambiguityCount: 1,
        quarantinedCount: 1,
        requestId: SAMPLE_REQUEST_ID,
        promptVersion: SAMPLE_PROMPT_VERSION,
      });
      expect(onClose).toHaveBeenCalledTimes(1);
    });
  });

  it("falls back to null requestId and promptVersion when proposal.metrics is null (#66)", async () => {
    const client = makeMockIngestionClient();
    const onApply = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();
    const proposalWithoutMetrics = makeProposal({
      ambiguities: [],
      unresolvedAmbiguityCount: 0,
      metrics: null,
    });

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(
      proposalWithoutMetrics,
    );

    const { unmount } = render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        defaultAnchorPersonId={ALICE_ID}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={onClose}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "My aunt Kavitha" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Approve All" }));

    await waitFor(() => {
      expect(onApply).toHaveBeenCalledWith(
        expect.objectContaining({
          requestId: null,
          promptVersion: null,
        }),
      );
    });

    unmount();

    vi.mocked(client.extractFromNotes).mockResolvedValueOnce(
      proposalWithoutMetrics,
    );

    render(
      <NoteImportModal
        isOpen={true}
        isDemoMode={false}
        graph={SAMPLE_GRAPH}
        defaultAnchorPersonId={ALICE_ID}
        isApplying={false}
        client={client}
        onApplyProposal={onApply}
        onClose={onClose}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Ready (gemma4:e4b)")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Family Notes"), {
      target: { value: "My aunt Kavitha" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Extract Proposal" }));
    await waitFor(() => {
      expect(screen.getByTestId("diff-preview-panel")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Reject All" }));

    await waitFor(() => {
      expect(client.rejectIngestion).toHaveBeenCalledWith({
        claimedCount: 2,
        ambiguityCount: 0,
        quarantinedCount: 1,
        requestId: null,
        promptVersion: null,
      });
      expect(onClose).toHaveBeenCalledTimes(1);
    });
  });
});
