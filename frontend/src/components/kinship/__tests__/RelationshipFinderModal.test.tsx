import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  ApiClientError,
  type FamilyGraph,
  type KinshipBetweenResponse,
  type Person,
} from "../../../api/client";
import { RelationshipFinderModal } from "../index";

const ALICE_ID = "11111111-1111-4111-8111-111111111111";
const BOB_ID = "22222222-2222-4222-8222-222222222222";
const CAROL_ID = "33333333-3333-4333-8333-333333333333";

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

const GRAPH: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson(ALICE_ID, "R. Senthil", { gender: "male", aliases: ["Sen"] }),
    makePerson(BOB_ID, "K. Murugan", { gender: "male", aliases: ["Kutty"] }),
    makePerson(CAROL_ID, "S. Meena", { gender: "female" }),
  ],
  unions: [],
};

describe("RelationshipFinderModal", () => {
  it("opens, filters, swaps, and switches language packs in Demo Mode using the provided lookup callback", async () => {
    const onChangeLanguagePack = vi.fn();
    const onFindRelationship = vi.fn().mockResolvedValue({
      egoId: ALICE_ID,
      targetId: BOB_ID,
      pack: "en-generic",
      primary: {
        primaryLabel: "Maternal Uncle",
        romanized: null,
        tamilScript: null,
        englishGloss: "Mother's Brother",
        hopCount: 2,
        affinalHopCount: 0,
        isConsanguineal: true,
        fallbackApplied: false,
        hops: [],
      },
      secondary: [
        {
          primaryLabel: "Husband",
          romanized: null,
          tamilScript: null,
          englishGloss: "Husband",
          hopCount: 1,
          affinalHopCount: 1,
          isConsanguineal: false,
          fallbackApplied: false,
          hops: [],
        },
      ],
      message: null,
    } satisfies KinshipBetweenResponse);

    render(
      <RelationshipFinderModal
        isOpen={true}
        graph={GRAPH}
        languagePack="en-generic"
        initialEgoId={ALICE_ID}
        isDemoMode={true}
        onChangeLanguagePack={onChangeLanguagePack}
        onFindRelationship={onFindRelationship}
        onClose={vi.fn()}
      />,
    );

    const dialog = screen.getByRole("dialog", { name: "Relationship Finder" });
    expect(dialog).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Person B (Target)"), {
      target: { value: BOB_ID },
    });

    await waitFor(() => {
      expect(onFindRelationship).toHaveBeenCalledWith(
        ALICE_ID,
        BOB_ID,
        "en-generic",
      );
    });
    const results = await screen.findByTestId("relationship-finder-results");
    expect(results).toHaveTextContent("Maternal Uncle");
    expect(results).toHaveTextContent("also Husband (Husband)");

    fireEvent.click(
      within(
        within(dialog).getByRole("group", {
          name: "Relationship Finder language pack",
        }),
      ).getByRole("button", { name: "தமிழ் (ta-IN)" }),
    );
    expect(onChangeLanguagePack).toHaveBeenCalledWith("ta-IN");
  });

  it("supports searchable pickers, primary and 'also ...' paths, Swap, language pack switch, and Escape close", async () => {
    const onChangeLanguagePack = vi.fn();
    const onClose = vi.fn();
    const onFindRelationship = vi
      .fn()
      .mockResolvedValueOnce({
        egoId: ALICE_ID,
        targetId: BOB_ID,
        pack: "ta-IN",
        primary: {
          primaryLabel: "Kanavar / கணவர்",
          romanized: "Kanavar",
          tamilScript: "கணவர்",
          englishGloss: "Husband",
          hopCount: 1,
          affinalHopCount: 1,
          isConsanguineal: false,
          fallbackApplied: false,
          hops: [],
        },
        secondary: [
          {
            primaryLabel: "Maama / மாமா",
            romanized: "Maama",
            tamilScript: "மாமா",
            englishGloss: "Mother's Brother",
            hopCount: 2,
            affinalHopCount: 0,
            isConsanguineal: true,
            fallbackApplied: false,
            hops: [],
          },
        ],
        message: null,
      } satisfies KinshipBetweenResponse)
      .mockResolvedValueOnce({
        egoId: BOB_ID,
        targetId: ALICE_ID,
        pack: "ta-IN",
        primary: {
          primaryLabel: "Manaivi / மனைவி",
          romanized: "Manaivi",
          tamilScript: "மனைவி",
          englishGloss: "Wife",
          hopCount: 1,
          affinalHopCount: 1,
          isConsanguineal: false,
          fallbackApplied: true,
          hops: [],
        },
        secondary: [],
        message: null,
      } satisfies KinshipBetweenResponse);

    render(
      <RelationshipFinderModal
        isOpen={true}
        graph={GRAPH}
        languagePack="ta-IN"
        initialEgoId={ALICE_ID}
        isDemoMode={false}
        onChangeLanguagePack={onChangeLanguagePack}
        onFindRelationship={onFindRelationship}
        onClose={onClose}
      />,
    );

    const dialog = screen.getByRole("dialog", { name: "Relationship Finder" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByLabelText("Person A (Ego)")).toHaveValue(ALICE_ID);
    expect(screen.getByLabelText("Person B (Target)")).toHaveValue("");
    expect(onFindRelationship).not.toHaveBeenCalled();

    // Filter Person B by alias "Kutty"
    fireEvent.change(screen.getByLabelText("Search Person B (Target)"), {
      target: { value: "Kutty" },
    });
    const targetSelect = screen.getByLabelText("Person B (Target)");
    expect(within(targetSelect).getByText(/K\. Murugan/)).toBeInTheDocument();
    expect(within(targetSelect).queryByText(/S\. Meena/)).not.toBeInTheDocument();

    fireEvent.change(targetSelect, { target: { value: BOB_ID } });

    await waitFor(() => {
      expect(onFindRelationship).toHaveBeenCalledWith(ALICE_ID, BOB_ID, "ta-IN");
    });

    const results = await screen.findByTestId("relationship-finder-results");
    expect(results).toHaveTextContent("Kanavar / கணவர்");
    expect(results).toHaveTextContent("Husband");
    expect(results).toHaveTextContent("1 hop");
    expect(results).toHaveTextContent("Affinal (By Marriage)");
    expect(results).toHaveTextContent("also Maama / மாமா (Mother's Brother)");
    expect(results).toHaveTextContent("2 hops");
    expect(results).toHaveTextContent("Consanguineal");

    // Swap Ego & Target
    fireEvent.click(screen.getByRole("button", { name: "Swap" }));
    await waitFor(() => {
      expect(onFindRelationship).toHaveBeenCalledWith(BOB_ID, ALICE_ID, "ta-IN");
    });
    expect(await screen.findByTestId("relationship-finder-results")).toHaveTextContent(
      "Manaivi / மனைவி",
    );
    expect(screen.getByTestId("relationship-finder-results")).toHaveTextContent(
      /Descriptive fallback applied/i,
    );

    // Language toggle inside modal
    fireEvent.click(
      within(
        screen.getByRole("group", { name: "Relationship Finder language pack" }),
      ).getByRole("button", { name: "English" }),
    );
    expect(onChangeLanguagePack).toHaveBeenCalledWith("en-generic");

    // Escape closes dialog
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("resets selections and prior results on reopen, ignores stale responses, and displays empty/error states", async () => {
    let resolveSlow!: (value: KinshipBetweenResponse) => void;
    const slowPromise = new Promise<KinshipBetweenResponse>((resolve) => {
      resolveSlow = resolve;
    });

    const onFindRelationship = vi
      .fn()
      .mockReturnValueOnce(slowPromise)
      .mockResolvedValueOnce({
        egoId: ALICE_ID,
        targetId: ALICE_ID,
        pack: "en-generic",
        primary: null,
        secondary: [],
        message: "Same person selected.",
      })
      .mockRejectedValueOnce(
        new ApiClientError("Person not found.", {
          status: 404,
          code: "ERR_NOT_FOUND",
        }),
      );

    const { rerender } = render(
      <RelationshipFinderModal
        isOpen={true}
        graph={GRAPH}
        languagePack="en-generic"
        initialEgoId={ALICE_ID}
        isDemoMode={false}
        onChangeLanguagePack={vi.fn()}
        onFindRelationship={onFindRelationship}
        onClose={vi.fn()}
      />,
    );

    // Start slow call (ALICE -> BOB)
    fireEvent.change(screen.getByLabelText("Person B (Target)"), {
      target: { value: BOB_ID },
    });
    expect(screen.getByRole("status")).toHaveTextContent("Finding relationship...");

    // Immediately switch target to ALICE (same-person) before slow call resolves
    fireEvent.change(screen.getByLabelText("Person B (Target)"), {
      target: { value: ALICE_ID },
    });

    await waitFor(() => {
      expect(screen.getByTestId("relationship-finder-results")).toHaveTextContent(
        "Same person selected.",
      );
    });

    // Late resolution of first slow call must be ignored
    resolveSlow({
      egoId: ALICE_ID,
      targetId: BOB_ID,
      pack: "en-generic",
      primary: {
        primaryLabel: "Stale Brother",
        romanized: null,
        tamilScript: null,
        englishGloss: "Stale Brother",
        hopCount: 1,
        affinalHopCount: 0,
        isConsanguineal: true,
        fallbackApplied: false,
        hops: [],
      },
      secondary: [],
      message: null,
    });
    await waitFor(() => {
      expect(screen.getByTestId("relationship-finder-results")).toHaveTextContent(
        "Same person selected.",
      );
    });

    // Trigger API error
    fireEvent.change(screen.getByLabelText("Person B (Target)"), {
      target: { value: CAROL_ID },
    });
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Person not found.");
    });

    // Close and reopen -> clears prior error/response and resets targetId=""
    rerender(
      <RelationshipFinderModal
        isOpen={false}
        graph={GRAPH}
        languagePack="en-generic"
        initialEgoId={BOB_ID}
        isDemoMode={false}
        onChangeLanguagePack={vi.fn()}
        onFindRelationship={onFindRelationship}
        onClose={vi.fn()}
      />,
    );
    rerender(
      <RelationshipFinderModal
        isOpen={true}
        graph={GRAPH}
        languagePack="en-generic"
        initialEgoId={BOB_ID}
        isDemoMode={false}
        onChangeLanguagePack={vi.fn()}
        onFindRelationship={onFindRelationship}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Person A (Ego)")).toHaveValue(BOB_ID);
    expect(screen.getByLabelText("Person B (Target)")).toHaveValue("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(
      screen.queryByTestId("relationship-finder-results"),
    ).not.toBeInTheDocument();
    expect(onFindRelationship).toHaveBeenCalledTimes(3);
  });
});
