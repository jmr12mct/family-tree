import { useEffect, useMemo, useRef, useState } from "react";
import type {
  FamilyGraph,
  KinshipBetweenResponse,
  LanguagePack,
  Person,
} from "../../api/client";
import { formatApiErrorMessage } from "../../state/workspaceHelpers";

export interface RelationshipFinderModalProps {
  isOpen: boolean;
  graph: FamilyGraph;
  languagePack: LanguagePack;
  initialEgoId?: string | null;
  isDemoMode: boolean;
  onChangeLanguagePack: (pack: LanguagePack) => void;
  onFindRelationship: (
    egoId: string,
    targetId: string,
    pack: LanguagePack,
  ) => Promise<KinshipBetweenResponse>;
  onClose: () => void;
}

function filterPeopleByQuery(people: Person[], query: string): Person[] {
  const q = query.trim().toLowerCase();
  if (!q) {
    return people;
  }
  return people.filter((person) => {
    if (person.displayName.toLowerCase().includes(q)) {
      return true;
    }
    return (person.aliases ?? []).some((alias) =>
      alias.toLowerCase().includes(q),
    );
  });
}

function formatPersonOptionLabel(person: Person): string {
  const aliases = person.aliases ?? [];
  if (aliases.length === 0) {
    return person.displayName;
  }
  return `${person.displayName} (aka ${aliases.join(", ")})`;
}

function formatHopCount(hopCount: number): string {
  return hopCount === 1 ? "1 hop" : `${hopCount} hops`;
}

export function RelationshipFinderModal({
  isOpen,
  graph,
  languagePack,
  initialEgoId = null,
  isDemoMode,
  onChangeLanguagePack,
  onFindRelationship,
  onClose,
}: RelationshipFinderModalProps) {
  const people = useMemo(() => graph.people ?? [], [graph.people]);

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
    const activeOpen = isOpen && !isDemoMode;
    if (!activeOpen) {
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
  }, [isOpen, isDemoMode, initialEgoId]);

  useEffect(() => {
    if (!isOpen || isDemoMode) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, isDemoMode, onClose]);

  useEffect(() => {
    if (!isOpen || isDemoMode) {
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
  }, [isOpen, isDemoMode, egoId, targetId, languagePack, onFindRelationship]);

  const filteredEgoPeople = useMemo(
    () => filterPeopleByQuery(people, egoSearch),
    [people, egoSearch],
  );

  const filteredTargetPeople = useMemo(
    () => filterPeopleByQuery(people, targetSearch),
    [people, targetSearch],
  );

  if (!isOpen || isDemoMode) {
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
          <div className="ft-rf-picker-col">
            <div className="ft-field">
              <label htmlFor="rf-ego-search">Search Person A (Ego)</label>
              <input
                id="rf-ego-search"
                type="text"
                placeholder="Filter by name or alias..."
                value={egoSearch}
                onChange={(event) => setEgoSearch(event.target.value)}
              />
            </div>
            <div className="ft-field">
              <label htmlFor="rf-ego-select">Person A (Ego)</label>
              <select
                id="rf-ego-select"
                value={egoId}
                onChange={(event) => setEgoId(event.target.value)}
              >
                <option value="">Select Person A...</option>
                {filteredEgoPeople.map((person) => (
                  <option key={person.id} value={person.id}>
                    {formatPersonOptionLabel(person)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="ft-rf-swap-col">
            <button
              type="button"
              className="ft-rf-swap-button"
              onClick={handleSwap}
            >
              Swap
            </button>
          </div>

          <div className="ft-rf-picker-col">
            <div className="ft-field">
              <label htmlFor="rf-target-search">Search Person B (Target)</label>
              <input
                id="rf-target-search"
                type="text"
                placeholder="Filter by name or alias..."
                value={targetSearch}
                onChange={(event) => setTargetSearch(event.target.value)}
              />
            </div>
            <div className="ft-field">
              <label htmlFor="rf-target-select">Person B (Target)</label>
              <select
                id="rf-target-select"
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
              >
                <option value="">Select Person B...</option>
                {filteredTargetPeople.map((person) => (
                  <option key={person.id} value={person.id}>
                    {formatPersonOptionLabel(person)}
                  </option>
                ))}
              </select>
            </div>
          </div>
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
