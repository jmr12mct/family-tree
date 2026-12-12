import { useState } from "react";
import type { WarningItem } from "../../api/client";

export interface WarningsBarProps {
  warnings: readonly WarningItem[];
  onFocusEntity: (entityId: string) => void;
}

const WARNING_LABELS: Record<WarningItem["code"], string> = {
  WARN_BIRTH_ORDER_DATE_CONFLICT: "Birth order conflict",
  WARN_PARALLEL_COUSIN_UNION: "Parallel-cousin check",
  WARN_AUNT_NEPHEW_UNION: "Aunt-nephew check",
  WARN_UNION_PRUNED: "Empty union pruned",
  WARN_MERGE_FIELD_CONFLICT: "Merge field kept from target",
  WARN_VRAM_OFFLOAD: "Partial RAM offload",
  WARN_UNMAPPED_KINSHIP_TERM: "Unmapped kinship term",
  WARN_INITIAL_CONFLICT: "Initial conflict",
  WARN_FUZZY_MATCH_CANDIDATE: "Possible existing match",
  WARN_FIELD_OVERWRITE: "Field overwrite",
  WARN_CLAIM_QUARANTINED: "Claim quarantined",
};

export function WarningsBar({ warnings, onFocusEntity }: WarningsBarProps) {
  const [isCollapsed, setIsCollapsed] = useState<boolean>(false);

  if (warnings.length === 0) {
    return null;
  }

  return (
    <section className="ft-warnings-bar" aria-label="Tree Warnings">
      <div className="ft-warnings-header">
        <button
          type="button"
          className="ft-warnings-toggle"
          aria-expanded={!isCollapsed}
          onClick={() => setIsCollapsed((prev) => !prev)}
        >
          {isCollapsed ? "Show" : "Hide"} Warnings ({warnings.length})
        </button>
      </div>

      {!isCollapsed ? (
        <ul className="ft-warnings-list">
          {warnings.map((warning, index) => {
            const firstEntityId = warning.entityIds?.[0];
            const categoryLabel = WARNING_LABELS[warning.code];
            return (
              <li
                key={`${warning.code}-${firstEntityId ?? index}-${index}`}
                className="ft-warning-item"
              >
                {firstEntityId ? (
                  <button
                    type="button"
                    className="ft-warning-focus-button"
                    onClick={() => onFocusEntity(firstEntityId)}
                  >
                    <span className="ft-warning-badge">{categoryLabel}</span>
                    <span className="ft-warning-message">{warning.message}</span>
                  </button>
                ) : (
                  <div className="ft-warning-static">
                    <span className="ft-warning-badge">{categoryLabel}</span>
                    <span className="ft-warning-message">{warning.message}</span>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}
