import { useId, useMemo, useState, type KeyboardEvent } from "react";
import type { Person } from "../../api/client";
import { rankPeopleSearch, type SearchMatch } from "./searchUtils";
import "./search.css";

export interface SearchAutocompleteProps {
  people: readonly Person[];
  onSelectPerson: (personId: string) => void;
  placeholder?: string;
  disabled?: boolean;
}

export function SearchAutocomplete({
  people,
  onSelectPerson,
  placeholder = "Search by name or alias...",
  disabled = false,
}: SearchAutocompleteProps) {
  const listboxId = useId();
  const [query, setQuery] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  const matches: SearchMatch[] = useMemo(
    () => rankPeopleSearch(people, query),
    [people, query],
  );

  const hasQuery = query.trim().length > 0;
  const showDropdown = isOpen && hasQuery && !disabled;
  const clampedActiveIndex =
    matches.length === 0 ? -1 : Math.min(activeIndex, matches.length - 1);

  const handleSelect = (match: SearchMatch) => {
    setQuery(match.person.displayName);
    setIsOpen(false);
    setActiveIndex(0);
    onSelectPerson(match.person.id);
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      if (isOpen) {
        event.preventDefault();
        setIsOpen(false);
      }
      return;
    }

    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!isOpen && hasQuery) {
        setIsOpen(true);
        setActiveIndex(0);
        return;
      }
      if (matches.length > 0) {
        setActiveIndex((prev) => (prev + 1) % matches.length);
      }
      return;
    }

    if (event.key === "ArrowUp") {
      event.preventDefault();
      if (!isOpen && hasQuery) {
        setIsOpen(true);
        setActiveIndex(Math.max(0, matches.length - 1));
        return;
      }
      if (matches.length > 0) {
        setActiveIndex((prev) => (prev - 1 + matches.length) % matches.length);
      }
      return;
    }

    if (event.key === "Enter" && showDropdown && clampedActiveIndex >= 0) {
      const target = matches[clampedActiveIndex];
      if (target) {
        event.preventDefault();
        handleSelect(target);
      }
    }
  };

  const activeOptionId =
    showDropdown && clampedActiveIndex >= 0
      ? `${listboxId}-option-${matches[clampedActiveIndex]?.person.id}`
      : undefined;

  return (
    <div className="search-autocomplete" data-testid="search-autocomplete">
      <div className="search-input-wrap">
        <input
          type="search"
          className="search-input"
          role="combobox"
          aria-label="Search relatives by name or alias"
          aria-autocomplete="list"
          aria-expanded={showDropdown}
          aria-controls={listboxId}
          aria-activedescendant={activeOptionId}
          value={query}
          placeholder={placeholder}
          disabled={disabled}
          onChange={(e) => {
            setQuery(e.target.value);
            setIsOpen(true);
            setActiveIndex(0);
          }}
          onFocus={() => {
            if (hasQuery) {
              setIsOpen(true);
            }
          }}
          onBlur={() => {
            setIsOpen(false);
          }}
          onKeyDown={handleKeyDown}
        />
        {query.length > 0 && !disabled ? (
          <button
            type="button"
            className="search-clear-btn"
            aria-label="Clear search"
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => {
              setQuery("");
              setIsOpen(false);
              setActiveIndex(0);
            }}
          >
            x
          </button>
        ) : null}
      </div>

      {showDropdown ? (
        <ul
          id={listboxId}
          role="listbox"
          aria-label="Matching relatives"
          className="search-dropdown"
        >
          {matches.length === 0 ? (
            <li className="search-empty" role="presentation">
              No matching relatives found.
            </li>
          ) : (
            matches.map((match, idx) => {
              const isSelected = idx === clampedActiveIndex;
              const optionId = `${listboxId}-option-${match.person.id}`;
              return (
                <li
                  key={match.person.id}
                  id={optionId}
                  role="option"
                  aria-selected={isSelected}
                  className="search-option"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    handleSelect(match);
                  }}
                >
                  <div className="search-option-primary">
                    <span className="search-option-name">
                      {match.person.displayName}
                    </span>
                    {match.person.isPlaceholder ? (
                      <span className="search-placeholder-tag">Placeholder</span>
                    ) : null}
                  </div>
                  {match.matchedAlias || match.person.nativePlace ? (
                    <div className="search-option-meta">
                      {match.matchedAlias ? (
                        <span className="search-option-alias">
                          aka &quot;{match.matchedAlias}&quot;
                        </span>
                      ) : null}
                      {match.person.nativePlace ? (
                        <span>{match.person.nativePlace}</span>
                      ) : null}
                    </div>
                  ) : null}
                </li>
              );
            })
          )}
        </ul>
      ) : null}
    </div>
  );
}
