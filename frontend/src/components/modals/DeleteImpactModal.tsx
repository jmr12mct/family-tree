import { useEffect } from "react";
import type {
  Person,
  PersonDeleteImpactResponse,
  Union,
  UnionDeleteImpactResponse,
} from "../../api/client";

export type DeleteTarget =
  | {
      kind: "person";
      person: Person;
      impact: PersonDeleteImpactResponse | null;
      loading: boolean;
      error: string | null;
    }
  | {
      kind: "union";
      union: Union;
      impact: UnionDeleteImpactResponse | null;
      loading: boolean;
      error: string | null;
    };

export interface DeleteImpactModalProps {
  target: DeleteTarget | null;
  isDeleting: boolean;
  onCancel: () => void;
  onConfirmDelete: () => Promise<void>;
}

export function DeleteImpactModal({
  target,
  isDeleting,
  onCancel,
  onConfirmDelete,
}: DeleteImpactModalProps) {
  useEffect(() => {
    if (!target) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !isDeleting) {
        onCancel();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [target, isDeleting, onCancel]);

  if (!target) {
    return null;
  }

  const confirmDisabled =
    target.loading ||
    target.error !== null ||
    isDeleting ||
    target.impact === null;

  return (
    <div className="ft-modal-backdrop">
      <div
        className="ft-modal ft-delete-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delete-modal-title"
      >
        <h2 id="delete-modal-title">
          {target.kind === "person" ? "Delete Person" : "Delete Union"}
        </h2>

        {target.kind === "person" ? (
          <p>
            Are you sure you want to delete{" "}
            <strong>{target.person.displayName}</strong>? This can be undone
            with 1-click Undo.
          </p>
        ) : (
          <p>
            Are you sure you want to delete this {target.union.unionType} union (
            {target.union.unionStatus})? People in the union will stay in the
            tree.
          </p>
        )}

        {target.loading ? (
          <p className="ft-loading-text" role="status">
            Calculating delete impact...
          </p>
        ) : null}

        {target.error ? (
          <p className="ft-inline-error" role="alert">
            {target.error}
          </p>
        ) : null}

        {!target.loading && target.impact ? (
          <div className="ft-impact-summary">
            <h3>Impact Summary</h3>
            {target.kind === "person" ? (
              <ul>
                <li>
                  Partner unions affected:{" "}
                  <strong>{target.impact.partnerUnionCount}</strong>
                </li>
                <li>
                  Child unions affected:{" "}
                  <strong>{target.impact.childUnionCount}</strong>
                </li>
                <li>
                  Empty unions automatically pruned:{" "}
                  <strong>{(target.impact.wouldPruneUnionIds ?? []).length}</strong>
                </li>
              </ul>
            ) : (
              <ul>
                <li>
                  Partners in union (will remain):{" "}
                  <strong>{target.impact.partnerCount}</strong>
                </li>
                <li>
                  Children in union (will remain):{" "}
                  <strong>{target.impact.childCount}</strong>
                </li>
              </ul>
            )}
          </div>
        ) : null}

        <div className="ft-modal-actions">
          <button type="button" disabled={isDeleting} onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className="ft-danger-button"
            disabled={confirmDisabled}
            onClick={() => void onConfirmDelete()}
          >
            {isDeleting
              ? "Deleting..."
              : target.kind === "person"
                ? "Confirm Delete Person"
                : "Confirm Delete Union"}
          </button>
        </div>
      </div>
    </div>
  );
}
