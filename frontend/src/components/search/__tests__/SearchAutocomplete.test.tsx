import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Person } from "../../../api/client";
import { SearchAutocomplete } from "../index";
import { rankPeopleSearch } from "../searchUtils";

const PEOPLE: Person[] = [
  {
    id: "p1",
    displayName: "K. Murugan",
    aliases: ["Kutty", "Chinna"],
    isPlaceholder: false,
    gender: "male",
    nativePlace: "Marudham",
  },
  {
    id: "p2",
    displayName: "R. Senthil",
    aliases: ["Senthil"],
    isPlaceholder: false,
    gender: "male",
    nativePlace: "Neythal Puram",
  },
  {
    id: "p3",
    displayName: "Kutty",
    aliases: [],
    isPlaceholder: false,
    gender: "female",
    nativePlace: "Mullaiyur",
  },
  {
    id: "p4",
    displayName: "Kutty Krishnan",
    aliases: [],
    isPlaceholder: false,
    gender: "male",
  },
  {
    id: "p5",
    displayName: "M. Kuttyram",
    aliases: [],
    isPlaceholder: false,
    gender: "male",
  },
  {
    id: "p6",
    displayName: "Unknown Father",
    aliases: ["Kuttyappa"],
    isPlaceholder: true,
    gender: "male",
    nativePlace: "Palai Kudi",
  },
  {
    id: "p7",
    displayName: "S. Alamelu",
    aliases: ["Subkutty"],
    isPlaceholder: false,
    gender: "female",
  },
];

describe("rankPeopleSearch", () => {
  it("ranks exact > prefix > substring displayName > exact/prefix alias > substring alias and caps at 10", () => {
    const ranked = rankPeopleSearch(PEOPLE, "kutty");
    expect(ranked.map((m) => m.person.id)).toEqual([
      "p3", // rank 1: exact displayName "Kutty"
      "p4", // rank 2: prefix displayName "Kutty Krishnan"
      "p5", // rank 3: substring displayName "M. Kuttyram"
      "p1", // rank 4: exact alias "Kutty"
      "p6", // rank 4: prefix alias "Kuttyappa"
      "p7", // rank 5: substring alias "Subkutty"
    ]);
    expect(ranked[3].matchedAlias).toBe("Kutty");
    expect(ranked[5].matchedAlias).toBe("Subkutty");

    const manyPeople: Person[] = Array.from({ length: 15 }, (_, idx) => ({
      id: `id-${idx}`,
      displayName: `Anu ${idx}`,
      aliases: [],
      isPlaceholder: false,
      gender: "female",
    }));
    expect(rankPeopleSearch(manyPeople, "Anu")).toHaveLength(10);
  });
});

describe("SearchAutocomplete", () => {
  it("finds relatives by alias and patronymic initial purely in memory with zero fetch calls", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    const onSelectPerson = vi.fn();

    render(<SearchAutocomplete people={PEOPLE} onSelectPerson={onSelectPerson} />);

    const input = screen.getByRole("combobox", {
      name: "Search relatives by name or alias",
    });

    fireEvent.change(input, { target: { value: "Kutty" } });
    const options = screen.getAllByRole("option");
    expect(options.length).toBeGreaterThanOrEqual(4);
    expect(screen.getByText('aka "Kutty"')).toBeInTheDocument();
    expect(screen.getByText("Marudham")).toBeInTheDocument();
    expect(screen.getByText("Placeholder")).toBeInTheDocument();

    // Navigate with ArrowDown / ArrowUp / Enter
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(onSelectPerson).toHaveBeenCalledWith("p1");

    // Patronymic initial search
    fireEvent.change(input, { target: { value: "R. Senthil" } });
    fireEvent.mouseDown(screen.getByText("R. Senthil"));
    expect(onSelectPerson).toHaveBeenLastCalledWith("p2");

    // Escape closes dropdown
    fireEvent.change(input, { target: { value: "Kutty" } });
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.keyDown(input, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    expect(fetchSpy).not.toHaveBeenCalled();
    fetchSpy.mockRestore();
  });
});
