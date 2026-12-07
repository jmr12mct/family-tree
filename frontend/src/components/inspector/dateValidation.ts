import type { PartialDate } from "../../api/client";

export interface PartialDateDraft {
  year?: number | null;
  month?: number | null;
  day?: number | null;
  circa?: boolean;
  dateNote?: string | null;
}

export const MAX_DATE_NOTE_LENGTH = 200;

export function isPartialDateEmpty(value: PartialDateDraft | null | undefined): boolean {
  if (!value) {
    return true;
  }
  const hasNote = typeof value.dateNote === "string" && value.dateNote.trim().length > 0;
  return (
    value.year == null &&
    value.month == null &&
    value.day == null &&
    !value.circa &&
    !hasNote
  );
}

export function normalizePartialDateDraft(
  value: PartialDateDraft | null | undefined,
): PartialDate | null {
  if (!value) {
    return null;
  }
  const trimmedNote =
    typeof value.dateNote === "string" ? value.dateNote.trim() : "";
  const dateNote = trimmedNote.length > 0 ? trimmedNote : null;
  const circa = Boolean(value.circa);
  const year = value.year ?? null;
  const month = value.month ?? null;
  const day = value.day ?? null;

  if (year === null && month === null && day === null && dateNote === null && !circa) {
    return null;
  }

  return {
    year,
    month,
    day,
    circa,
    dateNote,
  };
}

export function validatePartialDateDraft(
  value: PartialDateDraft | null | undefined,
): string | null {
  if (!value) {
    return null;
  }

  const year = value.year ?? null;
  const month = value.month ?? null;
  const day = value.day ?? null;
  const circa = Boolean(value.circa);
  const trimmedNote =
    typeof value.dateNote === "string" ? value.dateNote.trim() : "";

  if (trimmedNote.length > MAX_DATE_NOTE_LENGTH) {
    return `Date note must be at most ${MAX_DATE_NOTE_LENGTH} characters.`;
  }

  if (year !== null && (!Number.isInteger(year) || year < 1 || year > 9999)) {
    return "Year must be a whole number between 1 and 9999.";
  }

  if (month !== null && (!Number.isInteger(month) || month < 1 || month > 12)) {
    return "Month must be between 1 and 12.";
  }

  if (day !== null && (!Number.isInteger(day) || day < 1 || day > 31)) {
    return "Day must be between 1 and 31.";
  }

  if (day !== null && month === null) {
    return "Day cannot be set without a month.";
  }

  if (month !== null && day !== null) {
    // Match backend models.py:97 — year-less (month, day) validates against leap year 2000.
    const checkYear = year ?? 2000;
    const probe = new Date(Date.UTC(2000, month - 1, day));
    probe.setUTCFullYear(checkYear);
    const isValidDate =
      probe.getUTCFullYear() === checkYear &&
      probe.getUTCMonth() === month - 1 &&
      probe.getUTCDate() === day;
    if (!isValidDate) {
      return "Please enter a valid calendar date.";
    }
  }

  if (circa && year === null && month === null && day === null && trimmedNote.length === 0) {
    return "Approximate (circa) requires a year, month, day, or date note.";
  }

  return null;
}
