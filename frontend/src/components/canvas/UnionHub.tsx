import type { Union } from "../../api/client";
import { LAYOUT_CONSTANTS, type LayoutNode } from "../../layout/types";
import { getUnionAriaLabel } from "./canvasUtils";

export interface UnionHubProps {
  node: LayoutNode;
  union: Union;
  isSelected: boolean;
  isHighlighted: boolean;
  onSelect: (unionId: string) => void;
}

export function UnionHub({
  node,
  union,
  isSelected,
  isHighlighted,
  onSelect,
}: UnionHubProps) {
  const status = union.unionStatus ?? "unknown";
  const classNames = [
    "union-hub-btn",
    `status-${status}`,
    isSelected ? "is-selected" : "",
    isHighlighted ? "is-highlighted" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <foreignObject
      x={node.x}
      y={node.y}
      width={LAYOUT_CONSTANTS.unionHubSize}
      height={LAYOUT_CONSTANTS.unionHubSize}
    >
      <button
        type="button"
        className={classNames}
        data-testid={`union-hub-${union.id}`}
        data-canvas-node="true"
        data-union-status={status}
        aria-label={getUnionAriaLabel(union)}
        aria-pressed={isSelected}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => {
          e.stopPropagation();
          onSelect(union.id);
        }}
      />
    </foreignObject>
  );
}
