export interface PersonDisplayLike {
  id: string;
  displayName: string;
  aliases?: readonly string[] | null;
  isPlaceholder?: boolean | null;
  birthDate?: {
    year?: number | null;
    circa?: boolean | null;
  } | null;
  nativePlace?: string | null;
}

function compareIds(a: string, b: string): number {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

export function formatPersonDisambiguator(person: PersonDisplayLike): string {
  const parts: string[] = [];
  const birthYear = person.birthDate?.year;
  if (birthYear != null && Number.isFinite(birthYear)) {
    parts.push(person.birthDate?.circa ? `c. ${birthYear}` : `b. ${birthYear}`);
  }
  const nativePlace = person.nativePlace?.trim();
  if (nativePlace) {
    parts.push(nativePlace);
  }
  const aliases = (person.aliases ?? [])
    .map((alias) => alias.trim())
    .filter((alias) => alias.length > 0);
  if (aliases.length > 0) {
    parts.push(`aka ${aliases.join(", ")}`);
  }
  return parts.join(" · ");
}

export function formatPersonOptionText(
  person: PersonDisplayLike,
  duplicateNameCount?: number,
): string {
  const disambiguator = formatPersonDisambiguator(person);
  if (disambiguator) {
    return `${person.displayName} (${disambiguator})`;
  }
  if (person.isPlaceholder) {
    return `${person.displayName} (Placeholder)`;
  }
  if (duplicateNameCount !== undefined && duplicateNameCount > 1) {
    return `${person.displayName} (${person.id.slice(0, 6)})`;
  }
  return person.displayName;
}

export function matchesPersonQuery(
  person: PersonDisplayLike,
  query: string,
): boolean {
  const q = query.trim().toLowerCase();
  if (!q) {
    return true;
  }
  if (person.displayName.toLowerCase().includes(q)) {
    return true;
  }
  if (
    person.nativePlace &&
    person.nativePlace.toLowerCase().includes(q)
  ) {
    return true;
  }
  return (person.aliases ?? []).some((alias) =>
    alias.toLowerCase().includes(q),
  );
}

export function comparePeopleForPicker(
  a: PersonDisplayLike,
  b: PersonDisplayLike,
): number {
  const nameCmp = a.displayName.localeCompare(b.displayName, undefined, {
    sensitivity: "base",
  });
  if (nameCmp !== 0) {
    return nameCmp;
  }
  const yearA =
    a.birthDate?.year != null && Number.isFinite(a.birthDate.year)
      ? a.birthDate.year
      : Infinity;
  const yearB =
    b.birthDate?.year != null && Number.isFinite(b.birthDate.year)
      ? b.birthDate.year
      : Infinity;
  if (yearA !== yearB) {
    return yearA - yearB;
  }
  return compareIds(a.id, b.id);
}
