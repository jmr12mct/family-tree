import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  PartialDateInput,
  validatePartialDateDraft,
} from "../index";

describe("validatePartialDateDraft", () => {
  it("accepts null and valid partial dates including year-less Feb 29", () => {
    expect(validatePartialDateDraft(null)).toBeNull();
    expect(validatePartialDateDraft({ year: 1948 })).toBeNull();
    expect(validatePartialDateDraft({ year: 1948, month: 5, day: 12 })).toBeNull();
    // Year-less 02/29 validates against leap year 2000 per models.py:97
    expect(validatePartialDateDraft({ month: 2, day: 29 })).toBeNull();
    expect(validatePartialDateDraft({ year: 2000, month: 2, day: 29 })).toBeNull();
    expect(validatePartialDateDraft({ year: 4, month: 2, day: 29 })).toBeNull();
    expect(validatePartialDateDraft({ circa: true, dateNote: "Thai month" })).toBeNull();
  });

  it("rejects day without month, invalid Gregorian dates, and empty circa", () => {
    expect(validatePartialDateDraft({ day: 15 })).toMatch(/without a month/i);
    expect(validatePartialDateDraft({ year: 2023, month: 2, day: 29 })).toMatch(
      /valid calendar date/i,
    );
    expect(validatePartialDateDraft({ year: 1900, month: 2, day: 29 })).toMatch(
      /valid calendar date/i,
    );
    expect(validatePartialDateDraft({ month: 4, day: 31 })).toMatch(
      /valid calendar date/i,
    );
    expect(validatePartialDateDraft({ circa: true })).toMatch(/Approximate \(circa\)/i);
    expect(validatePartialDateDraft({ year: 0 })).toMatch(/1 and 9999/);
    expect(validatePartialDateDraft({ month: 13 })).toMatch(/1 and 12/);
  });
});

describe("PartialDateInput", () => {
  it("emits null when cleared back to empty and shows inline validation errors", () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <PartialDateInput
        idPrefix="birth"
        label="Birth Date"
        value={{ year: 1950, month: null, day: null, circa: false, dateNote: null }}
        onChange={onChange}
      />,
    );

    const yearInput = screen.getByLabelText("Year");
    fireEvent.change(yearInput, { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith(null);

    rerender(
      <PartialDateInput
        idPrefix="birth"
        label="Birth Date"
        value={{ year: null, month: null, day: 10, circa: false, dateNote: null }}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/without a month/i);
  });

  it("disables all inputs when disabled=true", () => {
    render(
      <PartialDateInput
        idPrefix="death"
        label="Death Date"
        value={null}
        disabled={true}
        helperText="Disabled while status is set to Living."
        onChange={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Year")).toBeDisabled();
    expect(screen.getByLabelText("Month")).toBeDisabled();
    expect(screen.getByLabelText("Day")).toBeDisabled();
    expect(screen.getByLabelText("Approximate (circa)")).toBeDisabled();
    expect(screen.getByLabelText("Date note")).toBeDisabled();
    expect(screen.getByText("Disabled while status is set to Living.")).toBeInTheDocument();
  });

  it("enforces UI boundary cases for circa-empty, year 0/10000, leap day 02/29, and blank dateNote", () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <PartialDateInput
        idPrefix="boundary"
        label="Boundary Date"
        value={null}
        onChange={onChange}
      />,
    );

    // Whitespace-only dateNote normalizes to null
    fireEvent.change(screen.getByLabelText("Date note"), { target: { value: "   " } });
    expect(onChange).toHaveBeenLastCalledWith(null);

    // Checking circa with empty fields emits circa=true and shows validation alert on rerender
    fireEvent.click(screen.getByLabelText("Approximate (circa)"));
    expect(onChange).toHaveBeenLastCalledWith({
      year: null,
      month: null,
      day: null,
      circa: true,
      dateNote: null,
    });
    rerender(
      <PartialDateInput
        idPrefix="boundary"
        label="Boundary Date"
        value={{ year: null, month: null, day: null, circa: true, dateNote: null }}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/Approximate \(circa\)/i);

    // year=0 and year=10000 are rejected
    for (const badYear of [0, 10000]) {
      rerender(
        <PartialDateInput
          idPrefix="boundary"
          label="Boundary Date"
          value={{ year: badYear, month: null, day: null, circa: false, dateNote: null }}
          onChange={onChange}
        />,
      );
      expect(screen.getByRole("alert")).toHaveTextContent(/1 and 9999/);
    }

    // 02/29 allowed without year and in leap year 2024, rejected in 2023
    rerender(
      <PartialDateInput
        idPrefix="boundary"
        label="Boundary Date"
        value={{ year: null, month: 2, day: 29, circa: false, dateNote: null }}
        onChange={onChange}
      />,
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    rerender(
      <PartialDateInput
        idPrefix="boundary"
        label="Boundary Date"
        value={{ year: 2024, month: 2, day: 29, circa: false, dateNote: null }}
        onChange={onChange}
      />,
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    rerender(
      <PartialDateInput
        idPrefix="boundary"
        label="Boundary Date"
        value={{ year: 2023, month: 2, day: 29, circa: false, dateNote: null }}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/valid calendar date/i);
  });
});
