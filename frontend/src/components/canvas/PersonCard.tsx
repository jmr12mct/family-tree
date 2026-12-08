import type { Person } from "../../api/client";
import { LAYOUT_CONSTANTS, type LayoutNode } from "../../layout/types";
import { formatLifeSpanSummary, getLivenessBadge } from "./canvasUtils";

export interface PersonCardProps {
  node: LayoutNode;
  person: Person;
  isSelected: boolean;
  isHighlighted: boolean;
  onSelect: (personId: string) => void;
}

export function PersonCard({
  node,
  person,
  isSelected,
  isHighlighted,
  onSelect,
}: PersonCardProps) {
  const liveness = getLivenessBadge(person.isLiving);
  const lifeSpan = formatLifeSpanSummary(person);
  const aliases = person.aliases ?? [];
  const primaryAlias = aliases.length > 0 ? aliases[0] : null;
  const extraAliasCount = aliases.length > 1 ? aliases.length - 1 : 0;

  const classNames = [
    "person-card-btn",
    isSelected ? "is-selected" : "",
    isHighlighted ? "is-highlighted" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <foreignObject
      x={node.x}
      y={node.y}
      width={LAYOUT_CONSTANTS.personWidth}
      height={LAYOUT_CONSTANTS.personHeight}
    >
      <button
        type="button"
        className={classNames}
        data-testid={`person-card-${person.id}`}
        data-canvas-node="true"
        aria-selected={isSelected}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => {
          e.stopPropagation();
          onSelect(person.id);
        }}
      >
        <div className="person-card-header">
          <span className="person-card-name" title={person.displayName}>
            {person.displayName}
          </span>
          <span className={`liveness-badge liveness-${liveness.variant}`}>
            {liveness.label}
          </span>
        </div>

        <div className="person-card-dates">
          {lifeSpan || "\u00A0"}
        </div>

        <div className="person-card-footer">
          <span
            className="person-card-place"
            title={person.nativePlace ?? undefined}
          >
            {person.nativePlace ?? ""}
          </span>
          {primaryAlias ? (
            <span
              className="person-card-alias"
              title={`aka ${aliases.join(", ")}`}
            >
              aka {primaryAlias}
              {extraAliasCount > 0 ? ` +${extraAliasCount}` : ""}
            </span>
          ) : null}
        </div>
      </button>
    </foreignObject>
  );
}
