export type Gender = "male" | "female" | "non_binary" | "unknown";

export type UnionType = "marriage" | "partnership" | "unknown";

export type UnionStatus = "active" | "divorced" | "widowed" | "unknown";

export interface PartialDate {
  year?: number | null;
  month?: number | null;
  day?: number | null;
  circa?: boolean;
  dateNote?: string | null;
}

export interface Person {
  id: string;
  displayName: string;
  aliases?: string[];
  isPlaceholder?: boolean;
  gender?: Gender;
  birthDate?: PartialDate | null;
  deathDate?: PartialDate | null;
  isLiving?: boolean | null;
  nativePlace?: string | null;
  notes?: string | null;
}

export interface Union {
  id: string;
  partnerIds: string[];
  childIds?: string[];
  birthOrderKnown?: boolean;
  unionType?: UnionType;
  unionStatus?: UnionStatus;
  startDate?: PartialDate | null;
  endDate?: PartialDate | null;
  notes?: string | null;
}

export interface FamilyGraph {
  schemaVersion?: number;
  people: Person[];
  unions: Union[];
}

export type LayoutNodeKind = "person" | "placeholder" | "union";

export interface LayoutPoint {
  x: number;
  y: number;
}

export interface LayoutNode {
  id: string;
  entityId: string;
  kind: LayoutNodeKind;
  x: number;
  y: number;
  width: number;
  height: number;
  centerX: number;
  centerY: number;
  layer: number;
  componentIndex: number;
  person?: Person;
  union?: Union;
}

export type LayoutEdgeKind = "partner-to-union" | "union-to-child";

export interface LayoutEdge {
  id: string;
  kind: LayoutEdgeKind;
  unionId: string;
  personId: string;
  sourceId: string;
  targetId: string;
  source: LayoutPoint;
  target: LayoutPoint;
  points: LayoutPoint[];
  path: string;
  isCrossRow: boolean;
}

export interface LayoutBounds {
  width: number;
  height: number;
  padding: number;
}

export interface LayoutResult {
  nodes: LayoutNode[];
  edges: LayoutEdge[];
  bounds: LayoutBounds;
}

export const LAYOUT_CONSTANTS = {
  personWidth: 180,
  personHeight: 76,
  placeholderWidth: 150,
  placeholderHeight: 52,
  unionHubSize: 16,
  horizontalGutter: 32,
  verticalLayerGap: 56,
  componentGutter: 48,
  canvasPadding: 24,
} as const;
