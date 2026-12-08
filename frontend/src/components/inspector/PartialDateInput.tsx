import type { PartialDate } from "../../api/client";
import { MAX_DATE_NOTE_LENGTH, validatePartialDateDraft } from "./dateValidation";

export interface PartialDateInputProps {
  idPrefix: string;
  label: string;
  value: PartialDate | null;
  disabled?: boolean;
  helperText?: string;
  onChange: (next: PartialDate | null) => void;
}

function parseOptionalInt(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) {
    return null;
  }
  const parsed = Number(trimmed);
  if (!Number.isFinite(parsed)) {
    return null;
  }
  return Math.trunc(parsed);
}

function emitNormalized(candidate: PartialDate): PartialDate | null {
  const noteHasContent =
    typeof candidate.dateNote === "string" && candidate.dateNote.trim().length > 0;
  if (
    candidate.year == null &&
    candidate.month == null &&
    candidate.day == null &&
    !candidate.circa &&
    !noteHasContent
  ) {
    return null;
  }
  return candidate;
}

export function PartialDateInput({
  idPrefix,
  label,
  value,
  disabled = false,
  helperText,
  onChange,
}: PartialDateInputProps) {
  const current: PartialDate = value ?? {
    year: null,
    month: null,
    day: null,
    circa: false,
    dateNote: null,
  };

  const validationError = validatePartialDateDraft(value);

  const updateField = (patch: Partial<PartialDate>) => {
    const next: PartialDate = {
      year: current.year ?? null,
      month: current.month ?? null,
      day: current.day ?? null,
      circa: Boolean(current.circa),
      dateNote: current.dateNote ?? null,
      ...patch,
    };
    onChange(emitNormalized(next));
  };

  return (
    <fieldset
      className="ft-partial-date"
      disabled={disabled}
      aria-describedby={validationError ? `${idPrefix}-error` : undefined}
    >
      <legend>{label}</legend>
      <div className="ft-partial-date-grid">
        <div className="ft-field">
          <label htmlFor={`${idPrefix}-year`}>Year</label>
          <input
            id={`${idPrefix}-year`}
            type="number"
            inputMode="numeric"
            min={1}
            max={9999}
            placeholder="YYYY"
            value={current.year ?? ""}
            disabled={disabled}
            onChange={(event) =>
              updateField({ year: parseOptionalInt(event.target.value) })
            }
          />
        </div>
        <div className="ft-field">
          <label htmlFor={`${idPrefix}-month`}>Month</label>
          <input
            id={`${idPrefix}-month`}
            type="number"
            inputMode="numeric"
            min={1}
            max={12}
            placeholder="MM"
            value={current.month ?? ""}
            disabled={disabled}
            onChange={(event) =>
              updateField({ month: parseOptionalInt(event.target.value) })
            }
          />
        </div>
        <div className="ft-field">
          <label htmlFor={`${idPrefix}-day`}>Day</label>
          <input
            id={`${idPrefix}-day`}
            type="number"
            inputMode="numeric"
            min={1}
            max={31}
            placeholder="DD"
            value={current.day ?? ""}
            disabled={disabled}
            onChange={(event) =>
              updateField({ day: parseOptionalInt(event.target.value) })
            }
          />
        </div>
      </div>

      <div className="ft-partial-date-meta">
        <label className="ft-checkbox-label" htmlFor={`${idPrefix}-circa`}>
          <input
            id={`${idPrefix}-circa`}
            type="checkbox"
            checked={Boolean(current.circa)}
            disabled={disabled}
            onChange={(event) => updateField({ circa: event.target.checked })}
          />
          <span>Approximate (circa)</span>
        </label>

        <div className="ft-field">
          <label htmlFor={`${idPrefix}-note`}>Date note</label>
          <input
            id={`${idPrefix}-note`}
            type="text"
            maxLength={MAX_DATE_NOTE_LENGTH}
            placeholder="e.g. Thai month, around harvest"
            value={current.dateNote ?? ""}
            disabled={disabled}
            onChange={(event) =>
              updateField({
                dateNote: event.target.value.length > 0 ? event.target.value : null,
              })
            }
          />
        </div>
      </div>

      {helperText ? <p className="ft-helper-text">{helperText}</p> : null}
      {validationError ? (
        <p id={`${idPrefix}-error`} className="ft-inline-error" role="alert">
          {validationError}
        </p>
      ) : null}
    </fieldset>
  );
}
