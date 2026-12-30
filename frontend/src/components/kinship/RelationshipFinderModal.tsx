import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import type {
  FamilyGraph,
  KinshipBetweenResponse,
  LanguagePack,
  Person,
} from "../../api/client";
import { formatApiErrorMessage } from "../../state/workspaceHelpers";
import {
  comparePeopleForPicker,
  formatPersonDisambiguator,
  matchesPersonQuery,
} from "../../utils/personDisplay";

export interface RelationshipFinderModalProps {
  isOpen: boolean;
  graph: FamilyGraph;
  languagePack: LanguagePack;
  initialEgoId?: string | null;
  isDemoMode?: boolean;
  onChangeLanguagePack: (pack: LanguagePack) => void;
  onFindRelationship: (
    egoId: string,
    targetId: string,
    pack: LanguagePack,
  ) => Promise<KinshipBetweenResponse>;
  onClose: () => void;
}

interface SearchablePersonPickerProps {
  idPrefix: string;
  label: string;
  searchLabel: string;
  people: Person[];
  peopleById: Map<string, Person>;
  selectedId: string;
  searchQuery: string;
  onSearchChange: (query: string) => void;
  onSelect: (personId: string) => void;
}

function SearchablePersonPicker({
  idPrefix,
  label,
  searchLabel,
  people,
  peopleById,
  selectedId,
  searchQuery,
  onSearchChange,
  onSelect,
}: SearchablePersonPickerProps) {
  const [activeIndex, setActiveIndex] = useState<number>(0);

  const filteredPeople = useMemo(
    () =>
      people
        .filter((person) => matchesPersonQuery(person, searchQuery))
        .sort(comparePeopleForPicker),
    [people, searchQuery],
  );

  const clampedActiveIndex =
    filteredPeople.length === 0
      ? -1
      : Math.min(activeIndex, filteredPeople.length - 1);

  const selectedPerson = selectedId ? peopleById.get(selectedId) ?? null : null;
  const selectedDisambiguator = selectedPerson
    ? formatPersonDisambiguator(selectedPerson)
    : "";

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (filteredPeople.length === 0) {
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) =>
        Math.min(filteredPeople.length - 1, prev + 1),
      );
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => Math.max(0, prev - 1));
      return;
    }
    if (event.key === "Enter" && clampedActiveIndex >= 0) {
      const target = filteredPeople[clampedActiveIndex];
      if (target) {
        event.preventDefault();
        onSelect(target.id);
      }
    }
  };

  const listboxId = `${idPrefix}-listbox`;
  const activeOptionId =
    clampedActiveIndex >= 0
      ? `${idPrefix}-option-${filteredPeople[clampedActiveIndex]?.id}`
      : undefined;

  return (
    <div className="ft-rf-picker-col">
      <div className="ft-field">
        <label htmlFor={`${idPrefix}-search`}>{searchLabel}</label>
        <input
          id={`${idPrefix}-search`}
          type="text"
          placeholder="Filter by name, alias, or place..."
          aria-controls={listboxId}
          aria-activedescendant={activeOptionId}
          value={searchQuery}
          onChange={(event) => {
            onSearchChange(event.target.value);
            setActiveIndex(0);
          }}
          onKeyDown={handleKeyDown}
        />
      </div>

      <div
        className="ft-rf-selected-indicator"
        data-testid={`${idPrefix}-selected`}
      >
        <span className="ft-rf-selected-text">
          {selectedPerson ? (
            <>
              <strong>{selectedPerson.displayName}</strong>
              {selectedPerson.isPlaceholder ? (
                <span className="ft-candidate-meta"> (Placeholder)</span>
              ) : null}
              {selectedDisambiguator ? (
                <span className="ft-candidate-meta">
                  {" "}
                  · {selectedDisambiguator}
                </span>
              ) : null}
            </>
          ) : (
            <span className="ft-rf-selected-empty">None selected</span>
          )}
        </span>
        {selectedPerson ? (
          <button
            type="button"
            className="ft-rf-clear-btn"
            aria-label={`Clear ${label}`}
            onClick={() => onSelect("")}
          >
            Clear
          </button>
        ) : null}
      </div>

      <ul
        id={listboxId}
        role="listbox"
        aria-label={label}
        tabIndex={0}
        className="ft-rf-listbox"
        onKeyDown={handleKeyDown}
      >
        {filteredPeople.length === 0 ? (
          <li className="ft-rf-option-empty" role="presentation">
            No matching people found.
          </li>
        ) : (
          filteredPeople.map((person, idx) => {
            const isSelected = person.id === selectedId;
            const isActive = idx === clampedActiveIndex;
            const disambiguator = formatPersonDisambiguator(person);
            return (
              <li
                key={person.id}
                id={`${idPrefix}-option-${person.id}`}
                role="option"
                aria-selected={isSelected}
                className={`ft-rf-option${isActive ? " is-active" : ""}`}
                onClick={() => {
                  setActiveIndex(idx);
                  onSelect(person.id);
                }}
              >
                <div className="ft-rf-option-primary">
                  <span>{person.displayName}</span>
                  {person.isPlaceholder ? (
                    <span className="ft-badge">Placeholder</span>
                  ) : null}
                </div>
                {disambiguator ? (
                  <div className="ft-rf-option-meta">{disambiguator}</div>
                ) : null}
              </li>
            );
          })
        )}
      </ul>
    </div>
  );
}

function formatHopCount(hopCount: number): string {
  return hopCount === 1 ? "1 hop" : `${hopCount} hops`;
}

export function RelationshipFinderModal({
  isOpen,
  graph,
  languagePack,
  initialEgoId = null,
  onChangeLanguagePack,
  onFindRelationship,
  onClose,
}: RelationshipFinderModalProps) {
  const people = useMemo(() => graph.people ?? [], [graph.people]);
  const peopleById = useMemo(() => {
    const map = new Map<string, Person>();
    for (const person of people) {
      map.set(person.id, person);
    }
    return map;
  }, [people]);

  const [egoId, setEgoId] = useState<string>(initialEgoId ?? "");
  const [targetId, setTargetId] = useState<string>("");
  const [egoSearch, setEgoSearch] = useState<string>("");
  const [targetSearch, setTargetSearch] = useState<string>("");
  const [response, setResponse] = useState<KinshipBetweenResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);

  const requestSeqRef = useRef<number>(0);
  const wasActiveOpenRef = useRef<boolean>(false);

  useEffect(() => {
    if (!isOpen) {
      wasActiveOpenRef.current = false;
      requestSeqRef.current += 1;
      setEgoId(initialEgoId ?? "");
      setTargetId("");
      setEgoSearch("");
      setTargetSearch("");
      setResponse(null);
      setError(null);
      setIsLoading(false);
      return;
    }

    if (!wasActiveOpenRef.current) {
      requestSeqRef.current += 1;
      setEgoId(initialEgoId ?? "");
      setTargetId("");
      setEgoSearch("");
      setTargetSearch("");
      setResponse(null);
      setError(null);
      setIsLoading(false);
    }
  }, [isOpen, initialEgoId]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent | globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    if (!wasActiveOpenRef.current) {
      wasActiveOpenRef.current = true;
      return;
    }

    if (egoId === "" || targetId === "") {
      requestSeqRef.current += 1;
      setIsLoading(false);
      setResponse(null);
      setError(null);
      return;
    }

    let cancelled = false;
    const requestSeq = requestSeqRef.current + 1;
    requestSeqRef.current = requestSeq;
    setIsLoading(true);
    setError(null);

    onFindRelationship(egoId, targetId, languagePack)
      .then((res) => {
        if (cancelled || requestSeqRef.current !== requestSeq) {
          return;
        }
        setResponse(res);
        setError(null);
        setIsLoading(false);
      })
      .catch((err: unknown) => {
        if (cancelled || requestSeqRef.current !== requestSeq) {
          return;
        }
        setResponse(null);
        setError(formatApiErrorMessage(err, "Could not find relationship."));
        setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [isOpen, egoId, targetId, languagePack, onFindRelationship]);

  if (!isOpen) {
    return null;
  }

  const handleSwap = () => {
    const nextEgo = targetId;
    const nextTarget = egoId;
    const nextEgoSearch = targetSearch;
    const nextTargetSearch = egoSearch;
    setEgoId(nextEgo);
    setTargetId(nextTarget);
    setEgoSearch(nextEgoSearch);
    setTargetSearch(nextTargetSearch);
  };

  const secondaryPaths = response?.secondary ?? [];

  return (
    <div className="ft-modal-backdrop">
      <div
        className="ft-modal ft-relationship-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="relationship-finder-title"
      >
        <div className="ft-rf-header">
          <h2 id="relationship-finder-title">Relationship Finder</h2>
          <div
            className="ft-top-bar-toggle-group"
            role="group"
            aria-label="Relationship Finder language pack"
          >
            <button
              type="button"
              aria-pressed={languagePack === "en-generic"}
              onClick={() => onChangeLanguagePack("en-generic")}
            >
              English
            </button>
            <button
              type="button"
              aria-pressed={languagePack === "ta-IN"}
              onClick={() => onChangeLanguagePack("ta-IN")}
            >
              தமிழ் (ta-IN)
            </button>
          </div>
        </div>

        <p className="ft-modal-subtitle">
          Compare two people to see how Person B is related to Person A.
        </p>

        <div className="ft-rf-pickers">
          <SearchablePersonPicker
            idPrefix="rf-ego"
            label="Person A (Ego)"
            searchLabel="Search Person A (Ego)"
            people={people}
            peopleById={peopleById}
            selectedId={egoId}
            searchQuery={egoSearch}
            onSearchChange={setEgoSearch}
            onSelect={setEgoId}
          />

          <div className="ft-rf-swap-col">
            <button
              type="button"
              className="ft-rf-swap-button"
              onClick={handleSwap}
            >
              Swap
            </button>
          </div>

          <SearchablePersonPicker
            idPrefix="rf-target"
            label="Person B (Target)"
            searchLabel="Search Person B (Target)"
            people={people}
            peopleById={peopleById}
            selectedId={targetId}
            searchQuery={targetSearch}
            onSearchChange={setTargetSearch}
            onSelect={setTargetId}
          />
        </div>

        {isLoading ? (
          <p className="ft-loading-text" role="status">
            Finding relationship...
          </p>
        ) : null}

        {error ? (
          <div className="ft-inline-error" role="alert">
            {error}
          </div>
        ) : null}

        {!isLoading && !error && response ? (
          <div className="ft-rf-results" data-testid="relationship-finder-results">
            {response.primary ? (
              <div className="ft-rf-primary-card">
                <div className="ft-rf-primary-label">
                  {response.primary.primaryLabel}
                </div>
                <div className="ft-rf-primary-gloss">
                  {response.primary.englishGloss}
                </div>
                <div className="ft-rf-badges">
                  <span className="ft-badge">
                    {formatHopCount(response.primary.hopCount)}
                  </span>
                  <span
                    className={`ft-badge ${
                      response.primary.isConsanguineal
                        ? "ft-badge-consanguineal"
                        : "ft-badge-affinal"
                    }`}
                  >
                    {response.primary.isConsanguineal
                      ? "Consanguineal"
                      : "Affinal (By Marriage)"}
                  </span>
                </div>
                {response.primary.fallbackApplied ? (
                  <p className="ft-helper-text">
                    Descriptive fallback applied (generic path summary).
                  </p>
                ) : null}

                {secondaryPaths.length > 0 ? (
                  <div className="ft-rf-secondary">
                    <h3>Other paths</h3>
                    <ul className="ft-rf-secondary-list">
                      {secondaryPaths.map((item, idx) => (
                        <li
                          key={`${item.primaryLabel}-${item.hopCount}-${idx}`}
                          className="ft-rf-secondary-item"
                        >
                          <span>
                            also {item.primaryLabel} ({item.englishGloss})
                          </span>
                          <span className="ft-rf-badges">
                            <span className="ft-badge">
                              {formatHopCount(item.hopCount)}
                            </span>
                            <span
                              className={`ft-badge ${
                                item.isConsanguineal
                                  ? "ft-badge-consanguineal"
                                  : "ft-badge-affinal"
                              }`}
                            >
                              {item.isConsanguineal
                                ? "Consanguineal"
                                : "Affinal (By Marriage)"}
                            </span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="ft-rf-empty-result">
                {response.message ?? "No relationship path within 8 hops."}
              </div>
            )}
          </div>
        ) : null}

        <div className="ft-modal-actions">
          <button type="button" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
