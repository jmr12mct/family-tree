import type { PartialDate, Person, Union } from "../../api/client";
import type { LayoutBounds } from "../../layout/types";

export const MIN_CANVAS_SCALE = 0.05;
export const MAX_CANVAS_SCALE = 2.5;
export const MIN_FOCUS_SCALE = 0.85;
export const DRAG_THRESHOLD_PX = 4;
export const FALLBACK_VIEWPORT_WIDTH = 800;
export const FALLBACK_VIEWPORT_HEIGHT = 600;

export interface CanvasViewport {
  tx: number;
  ty: number;
  scale: number;
}

export function clampScale(scale: number): number {
  if (!Number.isFinite(scale)) {
    return 1;
  }
  return Math.min(MAX_CANVAS_SCALE, Math.max(MIN_CANVAS_SCALE, scale));
}

export function formatPartialDateShort(date: PartialDate | null | undefined): string {
  if (!date) return "";
  const prefix = date.circa ? "c. " : "";
  if (date.year != null) {
    return `${prefix}${date.year}`;
  }
  if (date.month != null && date.day != null) {
    return `${prefix}${String(date.month).padStart(2, "0")}/${String(date.day).padStart(2, "0")}`;
  }
  if (date.month != null) {
    return `${prefix}m.${date.month}`;
  }
  if (date.dateNote) {
    const trimmed = date.dateNote.trim();
    if (trimmed.length > 18) {
      return `${prefix}${trimmed.slice(0, 17)}…`;
    }
    return `${prefix}${trimmed}`;
  }
  return "";
}

export function formatLifeSpanSummary(person: Person): string {
  const birth = formatPartialDateShort(person.birthDate);
  const death = formatPartialDateShort(person.deathDate);

  if (birth && death) {
    return `${birth} – ${death}`;
  }
  if (birth) {
    return `b. ${birth}`;
  }
  if (death) {
    return `d. ${death}`;
  }
  return "";
}

export function getLivenessBadge(isLiving: boolean | null | undefined): {
  label: "Living" | "Deceased" | "Unknown";
  variant: "living" | "deceased" | "unknown";
} {
  if (isLiving === true) {
    return { label: "Living", variant: "living" };
  }
  if (isLiving === false) {
    return { label: "Deceased", variant: "deceased" };
  }
  return { label: "Unknown", variant: "unknown" };
}

export function getUnionAriaLabel(union: Union): string {
  const typeLabel =
    union.unionType === "marriage"
      ? "Marriage"
      : union.unionType === "partnership"
        ? "Partnership"
        : "Union";
  const statusLabel = union.unionStatus ?? "unknown";
  const childCount = (union.childIds ?? []).length;
  return `${typeLabel} (${statusLabel}), ${childCount} ${childCount === 1 ? "child" : "children"}`;
}

export function resolveContainerSize(
  width: number,
  height: number,
): { width: number; height: number } {
  return {
    width: width > 0 ? width : FALLBACK_VIEWPORT_WIDTH,
    height: height > 0 ? height : FALLBACK_VIEWPORT_HEIGHT,
  };
}

export function computeFitViewport(
  bounds: LayoutBounds,
  containerWidth: number,
  containerHeight: number,
): CanvasViewport {
  const size = resolveContainerSize(containerWidth, containerHeight);
  if (bounds.width <= 0 || bounds.height <= 0) {
    return { tx: 0, ty: 0, scale: 1 };
  }

  const padding = 32;
  const availW = Math.max(100, size.width - padding * 2);
  const availH = Math.max(100, size.height - padding * 2);
  const rawScale = Math.min(availW / bounds.width, availH / bounds.height, 1.15);
  const scale = clampScale(rawScale);
  const tx = (size.width - bounds.width * scale) / 2;
  const ty = (size.height - bounds.height * scale) / 2;
  return { tx, ty, scale };
}

export function computeFocusViewport(
  centerX: number,
  centerY: number,
  currentScale: number,
  containerWidth: number,
  containerHeight: number,
): CanvasViewport {
  const size = resolveContainerSize(containerWidth, containerHeight);
  const scale = clampScale(Math.max(currentScale, MIN_FOCUS_SCALE));
  return {
    tx: size.width / 2 - centerX * scale,
    ty: size.height / 2 - centerY * scale,
    scale,
  };
}
