import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
  type PointerEvent,
  type WheelEvent,
} from "react";
import type {
  FamilyGraph,
  KinshipAnchorLabel,
  Person,
  Union,
} from "../../api/client";
import { computeFamilyLayout } from "../../layout/pedigreeLayout";
import {
  clampScale,
  computeFitViewport,
  computeFocusViewport,
  DRAG_THRESHOLD_PX,
  type CanvasViewport,
} from "./canvasUtils";
import { EdgeLayer } from "./EdgeLayer";
import { PersonCard } from "./PersonCard";
import { PlaceholderCard } from "./PlaceholderCard";
import { UnionHub } from "./UnionHub";
import "./canvas.css";

export interface FocusRequest {
  entityId: string;
  nonce: number;
}

export interface TreeCanvasProps {
  graph: FamilyGraph;
  selectedPersonId: string | null;
  selectedUnionId: string | null;
  anchorPersonId?: string | null;
  kinshipLabelsByPersonId?: Record<string, KinshipAnchorLabel>;
  highlightedEntityIds?: readonly string[];
  focusRequest?: FocusRequest | null;
  isDemoMode: boolean;
  onSelectPerson: (personId: string) => void;
  onSelectUnion: (unionId: string) => void;
  onClearSelection: () => void;
  onAddFirstPerson: () => void;
  onTryDemoFamily: () => void;
}

interface PanDragState {
  pointerId: number;
  startX: number;
  startY: number;
  originTx: number;
  originTy: number;
  hasMoved: boolean;
}

export function TreeCanvas({
  graph,
  selectedPersonId,
  selectedUnionId,
  anchorPersonId = null,
  kinshipLabelsByPersonId = {},
  highlightedEntityIds = [],
  focusRequest = null,
  isDemoMode,
  onSelectPerson,
  onSelectUnion,
  onClearSelection,
  onAddFirstPerson,
  onTryDemoFamily,
}: TreeCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<PanDragState | null>(null);
  const suppressClickRef = useRef(false);
  const handledInPointerUpRef = useRef(false);
  const [isPanning, setIsPanning] = useState(false);
  const [viewport, setViewport] = useState<CanvasViewport>({
    tx: 0,
    ty: 0,
    scale: 1,
  });

  const people = useMemo(() => graph.people ?? [], [graph.people]);
  const unions = useMemo(() => graph.unions ?? [], [graph.unions]);

  const layout = useMemo(
    () =>
      computeFamilyLayout({
        schemaVersion: graph.schemaVersion,
        people,
        unions,
      }),
    [graph.schemaVersion, people, unions],
  );

  const personById = useMemo(() => {
    const map = new Map<string, Person>();
    for (const p of people) {
      map.set(p.id, p);
    }
    return map;
  }, [people]);

  const unionById = useMemo(() => {
    const map = new Map<string, Union>();
    for (const u of unions) {
      map.set(u.id, u);
    }
    return map;
  }, [unions]);

  const highlightedSet = useMemo(
    () => new Set<string>(highlightedEntityIds),
    [highlightedEntityIds],
  );

  const getContainerDimensions = useCallback(() => {
    const el = containerRef.current;
    return {
      width: el?.clientWidth ?? 0,
      height: el?.clientHeight ?? 0,
    };
  }, []);

  const handleFitToScreen = useCallback(() => {
    const { width, height } = getContainerDimensions();
    setViewport(computeFitViewport(layout.bounds, width, height));
  }, [getContainerDimensions, layout.bounds]);

  const handleZoomBy = useCallback(
    (factor: number) => {
      const { width, height } = getContainerDimensions();
      const cx = (width > 0 ? width : 800) / 2;
      const cy = (height > 0 ? height : 600) / 2;
      setViewport((prev) => {
        const nextScale = clampScale(prev.scale * factor);
        if (nextScale === prev.scale) return prev;
        const ratio = nextScale / prev.scale;
        return {
          tx: cx - (cx - prev.tx) * ratio,
          ty: cy - (cy - prev.ty) * ratio,
          scale: nextScale,
        };
      });
    },
    [getContainerDimensions],
  );

  useEffect(() => {
    if (!focusRequest) return;
    const targetNode = layout.nodes.find(
      (n) => n.entityId === focusRequest.entityId,
    );
    if (!targetNode) return;
    const { width, height } = getContainerDimensions();
    setViewport((prev) =>
      computeFocusViewport(
        targetNode.centerX,
        targetNode.centerY,
        prev.scale,
        width,
        height,
      ),
    );
  }, [focusRequest, layout.nodes, getContainerDimensions]);

  const handlePointerDown = (event: PointerEvent<SVGSVGElement>) => {
    if (typeof event.button === "number" && event.button !== 0) return;
    const target = event.target as HTMLElement | null;
    if (target?.closest?.('[data-canvas-node="true"]')) {
      return;
    }

    const pointerId = event.pointerId ?? 0;
    dragRef.current = {
      pointerId,
      startX: event.clientX ?? 0,
      startY: event.clientY ?? 0,
      originTx: viewport.tx,
      originTy: viewport.ty,
      hasMoved: false,
    };
    suppressClickRef.current = false;
    handledInPointerUpRef.current = false;
    if (event.pointerId !== undefined) {
      event.currentTarget.setPointerCapture?.(event.pointerId);
    }
  };

  const handlePointerMove = (event: PointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current;
    const pointerId = event.pointerId ?? 0;
    if (!drag || drag.pointerId !== pointerId) return;

    const dx = (event.clientX ?? 0) - drag.startX;
    const dy = (event.clientY ?? 0) - drag.startY;
    if (!drag.hasMoved && Math.hypot(dx, dy) > DRAG_THRESHOLD_PX) {
      drag.hasMoved = true;
      setIsPanning(true);
    }

    if (drag.hasMoved) {
      setViewport((prev) => ({
        ...prev,
        tx: drag.originTx + dx,
        ty: drag.originTy + dy,
      }));
    }
  };

  const handlePointerUp = (event: PointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current;
    const pointerId = event.pointerId ?? 0;
    if (!drag || drag.pointerId !== pointerId) return;
    dragRef.current = null;
    setIsPanning(false);
    if (event.pointerId !== undefined) {
      event.currentTarget.releasePointerCapture?.(event.pointerId);
    }

    const endDx = (event.clientX ?? drag.startX) - drag.startX;
    const endDy = (event.clientY ?? drag.startY) - drag.startY;
    const didMove =
      drag.hasMoved || Math.hypot(endDx, endDy) > DRAG_THRESHOLD_PX;

    if (didMove) {
      suppressClickRef.current = true;
      handledInPointerUpRef.current = false;
    } else {
      suppressClickRef.current = false;
      handledInPointerUpRef.current = true;
      onClearSelection();
    }
  };

  const handleSvgClick = (event: MouseEvent<SVGSVGElement>) => {
    if (handledInPointerUpRef.current) {
      handledInPointerUpRef.current = false;
      return;
    }
    if (suppressClickRef.current) {
      suppressClickRef.current = false;
      return;
    }
    const target = event.target as HTMLElement | null;
    if (target?.closest?.('[data-canvas-node="true"]')) {
      return;
    }
    onClearSelection();
  };

  const handlePointerCancel = (event: PointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current;
    if (drag && drag.pointerId === event.pointerId) {
      dragRef.current = null;
      setIsPanning(false);
    }
  };

  const handleWheel = (event: WheelEvent<SVGSVGElement>) => {
    if (event.deltaY === 0) return;
    const rect = containerRef.current?.getBoundingClientRect();
    const cx =
      rect && rect.width > 0 ? event.clientX - rect.left : 400;
    const cy =
      rect && rect.height > 0 ? event.clientY - rect.top : 300;
    const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12;

    setViewport((prev) => {
      const nextScale = clampScale(prev.scale * factor);
      if (nextScale === prev.scale) return prev;
      const ratio = nextScale / prev.scale;
      return {
        tx: cx - (cx - prev.tx) * ratio,
        ty: cy - (cy - prev.ty) * ratio,
        scale: nextScale,
      };
    });
  };

  if (people.length === 0) {
    return (
      <div
        ref={containerRef}
        className="tree-canvas-container"
        data-testid="tree-canvas-empty"
      >
        <div className="canvas-empty-state">
          <div className="canvas-empty-card">
            <h2 className="canvas-empty-title">Start your family tree</h2>
            <p className="canvas-empty-copy">
              Your tree is saved locally on your computer. Add your first family
              member, or explore a read-only demo family first.
            </p>
            <div className="canvas-empty-actions">
              <button
                type="button"
                className="canvas-cta-primary"
                onClick={onAddFirstPerson}
              >
                + Add First Person
              </button>
              <button
                type="button"
                className="canvas-cta-secondary"
                disabled={isDemoMode}
                onClick={onTryDemoFamily}
              >
                Try Demo Family
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="tree-canvas-container"
      data-testid="tree-canvas"
    >
      <svg
        className={`tree-canvas-svg${isPanning ? " is-panning" : ""}`}
        aria-label="Family tree canvas"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerCancel}
        onClick={handleSvgClick}
        onWheel={handleWheel}
      >
        <g
          data-testid="canvas-viewport-group"
          transform={`translate(${viewport.tx}, ${viewport.ty}) scale(${viewport.scale})`}
        >
          <EdgeLayer edges={layout.edges} />

          {layout.nodes.map((node) => {
            if (node.kind === "union") {
              const union = unionById.get(node.entityId);
              if (!union) return null;
              return (
                <UnionHub
                  key={node.id}
                  node={node}
                  union={union}
                  isSelected={selectedUnionId === union.id}
                  isHighlighted={highlightedSet.has(union.id)}
                  onSelect={onSelectUnion}
                />
              );
            }

            const person = personById.get(node.entityId);
            if (!person) return null;
            const isSelected = selectedPersonId === person.id;
            const isHighlighted = highlightedSet.has(person.id);
            const isAnchor = !isDemoMode && anchorPersonId === person.id;
            const kinshipLabel = !isDemoMode
              ? (kinshipLabelsByPersonId[person.id] ?? null)
              : null;

            if (node.kind === "placeholder" || person.isPlaceholder) {
              return (
                <PlaceholderCard
                  key={node.id}
                  node={node}
                  person={person}
                  isSelected={isSelected}
                  isHighlighted={isHighlighted}
                  isAnchor={isAnchor}
                  kinshipLabel={kinshipLabel}
                  onSelect={onSelectPerson}
                />
              );
            }

            return (
              <PersonCard
                key={node.id}
                node={node}
                person={person}
                isSelected={isSelected}
                isHighlighted={isHighlighted}
                isAnchor={isAnchor}
                kinshipLabel={kinshipLabel}
                onSelect={onSelectPerson}
              />
            );
          })}
        </g>
      </svg>

      <div className="canvas-controls" role="group" aria-label="Canvas zoom controls">
        <button
          type="button"
          className="canvas-control-btn"
          aria-label="Zoom out"
          onClick={() => handleZoomBy(1 / 1.2)}
        >
          -
        </button>
        <span className="canvas-zoom-label" data-testid="canvas-zoom-label">
          {Math.round(viewport.scale * 100)}%
        </span>
        <button
          type="button"
          className="canvas-control-btn"
          aria-label="Zoom in"
          onClick={() => handleZoomBy(1.2)}
        >
          +
        </button>
        <button
          type="button"
          className="canvas-control-btn"
          aria-label="Fit to screen"
          onClick={handleFitToScreen}
        >
          Fit
        </button>
      </div>
    </div>
  );
}
