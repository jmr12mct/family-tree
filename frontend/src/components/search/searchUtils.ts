import type { Person } from "../../api/client";

export interface SearchMatch {
  person: Person;
  matchedAlias: string | null;
  rank: number;
}

export const MAX_SEARCH_RESULTS = 10;

export function rankPeopleSearch(
  people: readonly Person[],
  rawQuery: string,
  limit: number = MAX_SEARCH_RESULTS,
): SearchMatch[] {
  const query = rawQuery.trim().toLowerCase();
  if (!query) {
    return [];
  }

  const matches: SearchMatch[] = [];

  for (const person of people) {
    const nameLower = person.displayName.trim().toLowerCase();
    let bestRank: number | null = null;
    let matchedAlias: string | null = null;

    if (nameLower === query) {
      bestRank = 1;
    } else if (nameLower.startsWith(query)) {
      bestRank = 2;
    } else if (nameLower.includes(query)) {
      bestRank = 3;
    }

    if (bestRank === null) {
      for (const alias of person.aliases ?? []) {
        const aliasLower = alias.trim().toLowerCase();
        if (!aliasLower) continue;

        if (aliasLower === query || aliasLower.startsWith(query)) {
          bestRank = 4;
          matchedAlias = alias;
          break;
        }
        if (bestRank === null && aliasLower.includes(query)) {
          bestRank = 5;
          matchedAlias = alias;
        }
      }
    }

    if (bestRank !== null) {
      matches.push({
        person,
        matchedAlias,
        rank: bestRank,
      });
    }
  }

  matches.sort((a, b) => {
    if (a.rank !== b.rank) {
      return a.rank - b.rank;
    }
    return a.person.displayName.localeCompare(b.person.displayName);
  });

  return matches.slice(0, limit);
}
