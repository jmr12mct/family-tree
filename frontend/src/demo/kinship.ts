import type {
  KinshipAnchorLabel,
  KinshipBetweenResponse,
  KinshipFromResponse,
  KinshipPathSummary,
  LanguagePack,
} from "../api/client";
import type { DemoPresetId } from "./fixtures";
import rawKinshipData from "./kinship.json";

type CompactLabelTuple = [
  primaryLabel: string,
  romanized: string | null,
  tamilScript: string | null,
  englishGloss: string,
  hopCount: number,
  affinalHopCount: number,
  isConsanguineal: boolean,
  fallbackApplied: boolean,
];

interface CompactDemoKinshipFixture {
  schemaVersion: number;
  labels: CompactLabelTuple[];
  presets: Record<
    DemoPresetId,
    Record<LanguagePack, Record<string, Record<string, number[]>>>
  >;
}

const DEMO_KINSHIP = rawKinshipData as unknown as CompactDemoKinshipFixture;

function hydrateAnchorLabel(tuple: CompactLabelTuple): KinshipAnchorLabel {
  return {
    primaryLabel: tuple[0],
    romanized: tuple[1],
    tamilScript: tuple[2],
    englishGloss: tuple[3],
    hopCount: tuple[4],
    isConsanguineal: tuple[6],
    fallbackApplied: tuple[7],
  };
}

function hydratePathSummary(tuple: CompactLabelTuple): KinshipPathSummary {
  return {
    primaryLabel: tuple[0],
    romanized: tuple[1],
    tamilScript: tuple[2],
    englishGloss: tuple[3],
    hopCount: tuple[4],
    affinalHopCount: tuple[5],
    isConsanguineal: tuple[6],
    fallbackApplied: tuple[7],
    hops: [],
  };
}

export function getDemoKinshipFrom(
  presetId: DemoPresetId,
  egoId: string,
  pack: LanguagePack,
): KinshipFromResponse {
  const byTarget = DEMO_KINSHIP.presets[presetId]?.[pack]?.[egoId];
  const labels: Record<string, KinshipAnchorLabel> = {};
  if (byTarget) {
    for (const [targetId, indices] of Object.entries(byTarget)) {
      if (!indices || indices.length === 0) {
        continue;
      }
      const tuple = DEMO_KINSHIP.labels[indices[0]];
      if (tuple) {
        labels[targetId] = hydrateAnchorLabel(tuple);
      }
    }
  }
  return {
    egoId,
    pack,
    labels,
  };
}

export function getDemoKinshipBetween(
  presetId: DemoPresetId,
  egoId: string,
  targetId: string,
  pack: LanguagePack,
): KinshipBetweenResponse {
  if (egoId === targetId) {
    return {
      egoId,
      targetId,
      pack,
      primary: null,
      secondary: [],
      message: "Same person selected.",
    };
  }

  const indices = DEMO_KINSHIP.presets[presetId]?.[pack]?.[egoId]?.[targetId];
  if (!indices || indices.length === 0) {
    return {
      egoId,
      targetId,
      pack,
      primary: null,
      secondary: [],
      message: "No relationship path within 8 hops.",
    };
  }

  const primaryTuple = DEMO_KINSHIP.labels[indices[0]];
  if (!primaryTuple) {
    return {
      egoId,
      targetId,
      pack,
      primary: null,
      secondary: [],
      message: "No relationship path within 8 hops.",
    };
  }

  const secondary: KinshipPathSummary[] = [];
  for (let i = 1; i < indices.length; i += 1) {
    const tuple = DEMO_KINSHIP.labels[indices[i]];
    if (tuple) {
      secondary.push(hydratePathSummary(tuple));
    }
  }

  return {
    egoId,
    targetId,
    pack,
    primary: hydratePathSummary(primaryTuple),
    secondary,
    message: null,
  };
}
