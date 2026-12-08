import type { Person } from "../../api/client";
import { LAYOUT_CONSTANTS, type LayoutNode } from "../../layout/types";

export interface PlaceholderCardProps {
  node: LayoutNode;
  person: Person;
  isSelected: boolean;
  isHighlighted: boolean;
  onSelect: (personId: string) => void;
}

export function PlaceholderCard({
  node,
  person,
  isSelected,
  isHighlighted,
  onSelect,
}: PlaceholderCardProps) {
  const classNames = [
    "placeholder-card-btn",
    isSelected ? "is-selected" : "",
    isHighlighted ? "is-highlighted" : "",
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
        <span className="placeholder-card-tag">Placeholder</span>
      </button>
    </foreignObject>
  );
}
