import type { KinshipAnchorLabel, Person } from "../../api/client";
import { LAYOUT_CONSTANTS, type LayoutNode } from "../../layout/types";

export interface PlaceholderCardProps {
  node: LayoutNode;
  person: Person;
  isSelected: boolean;
  isHighlighted: boolean;
  isAnchor?: boolean;
  kinshipLabel?: KinshipAnchorLabel | null;
  onSelect: (personId: string) => void;
}

export function PlaceholderCard({
  node,
  person,
  isSelected,
  isHighlighted,
  isAnchor = false,
  kinshipLabel = null,
  onSelect,
}: PlaceholderCardProps) {
  const classNames = [
    "placeholder-card-btn",
    isSelected ? "is-selected" : "",
    isHighlighted ? "is-highlighted" : "",
    isAnchor ? "is-anchor" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <foreignObject
      x={node.x}
      y={node.y}
      width={LAYOUT_CONSTANTS.placeholderWidth}
      height={LAYOUT_CONSTANTS.placeholderHeight}
    >
      <button
        type="button"
        className={classNames}
        data-testid={`placeholder-card-${person.id}`}
        data-canvas-node="true"
        aria-selected={isSelected}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => {
          e.stopPropagation();
          onSelect(person.id);
        }}
      >
        <span className="placeholder-card-name" title={person.displayName}>
          {person.displayName}
        </span>
        <div className="placeholder-card-meta">
          <span className="placeholder-card-tag">Placeholder</span>
          {isAnchor ? (
            <span
              className="kinship-badge kinship-badge-anchor"
              data-testid={`kinship-badge-${person.id}`}
            >
              Anchor
            </span>
          ) : kinshipLabel ? (
            <span
              className="kinship-badge"
              data-testid={`kinship-badge-${person.id}`}
              title={`${kinshipLabel.primaryLabel} — ${kinshipLabel.englishGloss}`}
            >
              {kinshipLabel.primaryLabel}
            </span>
          ) : null}
        </div>
      </button>
    </foreignObject>
  );
}
