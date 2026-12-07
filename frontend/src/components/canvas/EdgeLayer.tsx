import type { LayoutEdge } from "../../layout/types";

export interface EdgeLayerProps {
  edges: readonly LayoutEdge[];
}

export function EdgeLayer({ edges }: EdgeLayerProps) {
  return (
    <g data-testid="canvas-edge-layer">
      {edges.map((edge) => {
        const classNames = [
          "edge-path",
          edge.kind === "union-to-child" ? "edge-path-child" : "",
          edge.isCrossRow ? "edge-path-cross-row" : "",
        ]
          .filter(Boolean)
          .join(" ");

        return (
          <path
            key={edge.id}
            d={edge.path}
            fill="none"
            className={classNames}
            data-edge-kind={edge.kind}
            data-cross-row={edge.isCrossRow ? "true" : "false"}
            strokeDasharray={edge.isCrossRow ? "6 4" : undefined}
          />
        );
      })}
    </g>
  );
}
