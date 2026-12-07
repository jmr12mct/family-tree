import type { FamilyGraph } from "../api/client";
import presetsData from "./presets.json";

export type DemoPresetId = "simple" | "tamil";

export interface DemoPreset {
  id: DemoPresetId;
  label: string;
  description: string;
  graph: FamilyGraph;
}

export const SIMPLE_DEMO_GRAPH: FamilyGraph = presetsData.simple as FamilyGraph;
export const TAMIL_DEMO_GRAPH: FamilyGraph = presetsData.tamil as FamilyGraph;

export const DEMO_PRESETS: Record<DemoPresetId, DemoPreset> = {
  simple: {
    id: "simple",
    label: "Simple Family",
    description:
      "3-generation sample family with ordered siblings, partial dates, and native place notes.",
    graph: SIMPLE_DEMO_GRAPH,
  },
  tamil: {
    id: "tamil",
    label: "Tamil Multi-Generation",
    description:
      "4-generation fictional sample covering aliases, patronymic initials, placeholders, remarriage, concurrent unions, cross-cousin marriage, and maternal uncle-niece marriage.",
    graph: TAMIL_DEMO_GRAPH,
  },
};
