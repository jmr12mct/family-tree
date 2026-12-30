import {
  coordSimplex,
  decrossTwoLayer,
  graph,
  layeringSimplex,
  sugiyama,
  twolayerAgg,
  type Coord,
  type Graph,
  type GraphNode,
  type Layering,
  type MutGraphNode,
  type Separation,
  type SugiNode,
  type SugiSeparation,
} from "d3-dag";
import {
  LAYOUT_CONSTANTS,
  type FamilyGraph,
  type LayoutEdge,
  type LayoutNode,
  type LayoutNodeKind,
  type LayoutPoint,
  type LayoutResult,
  type Person,
  type Union,
} from "./types";

interface DagNodeDatum {
  layoutId: string;
  entityId: string;
  kind: LayoutNodeKind;
  width: number;
  height: number;
  person?: Person;
  union?: Union;
  parentUnionId?: string;
  birthOrderIndex?: number;
}

interface DagLinkDatum {
  kind: "partner-to-union" | "union-to-child";
  unionId: string;
  personId: string;
  birthOrderIndex?: number;
}

type PedigreeDagNode = GraphNode<DagNodeDatum, DagLinkDatum>;
type PedigreeSugiNode = SugiNode<DagNodeDatum, DagLinkDatum>;

function round2(value: number): number {
  const rounded = Math.round(value * 100) / 100;
  return Object.is(rounded, -0) ? 0 : rounded;
}

function compareIds(a: string, b: string): number {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

function getSugiNodeSortKey(sugiNode: PedigreeSugiNode): string {
  const { data } = sugiNode;
  if (data.role === "node") {
    return `N:${data.node.data.layoutId}`;
  }
  return `L:${data.link.source.data.layoutId}->${data.link.target.data.layoutId}@${data.layer}`;
}

function getBirthOrderSlot(
  sugiNode: PedigreeSugiNode,
): { parentUnionId: string; birthOrderIndex: number } | undefined {
  const { data } = sugiNode;
  if (data.role === "node") {
    const nodeData = data.node.data;
    if (
      nodeData.kind !== "union" &&
      nodeData.parentUnionId !== undefined &&
      nodeData.birthOrderIndex !== undefined
    ) {
      return {
        parentUnionId: nodeData.parentUnionId,
        birthOrderIndex: nodeData.birthOrderIndex,
      };
    }
    return undefined;
  }

  const linkData = data.link.data;
  if (
    linkData.kind === "union-to-child" &&
    linkData.birthOrderIndex !== undefined
  ) {
    return {
      parentUnionId: linkData.unionId,
      birthOrderIndex: linkData.birthOrderIndex,
    };
  }
  return undefined;
}

function enforceBirthOrderOnLayer(layer: PedigreeSugiNode[]): void {
  const groups = new Map<
    string,
    Array<{ idx: number; order: number; node: PedigreeSugiNode }>
  >();

  for (let idx = 0; idx < layer.length; idx++) {
    const node = layer[idx];
    const slot = getBirthOrderSlot(node);
    if (!slot) continue;
    let group = groups.get(slot.parentUnionId);
    if (!group) {
      group = [];
      groups.set(slot.parentUnionId, group);
    }
    group.push({ idx, order: slot.birthOrderIndex, node });
  }

  for (const entries of groups.values()) {
    if (entries.length <= 1) continue;
    const slotIndices = entries.map((e) => e.idx);
    const sortedNodes = [...entries]
      .sort(
        (a, b) =>
          a.order - b.order ||
          compareIds(getSugiNodeSortKey(a.node), getSugiNodeSortKey(b.node)),
      )
      .map((e) => e.node);

    for (let k = 0; k < slotIndices.length; k++) {
      layer[slotIndices[k]] = sortedNodes[k];
    }
  }
}

function enforceBirthOrderAllLayers(layers: PedigreeSugiNode[][]): void {
  for (const layer of layers) {
    enforceBirthOrderOnLayer(layer);
  }
}

type DateSortKey = readonly [number, number, number];

interface SpouseEdgeInfo {
  unionId: string;
  startDateKey: DateSortKey;
}

function getUnionStartDateKey(union: Union | undefined): DateSortKey {
  const sd = union?.startDate;
  return [
    sd?.year != null && Number.isFinite(sd.year) ? sd.year : Infinity,
    sd?.month != null && Number.isFinite(sd.month) ? sd.month : Infinity,
    sd?.day != null && Number.isFinite(sd.day) ? sd.day : Infinity,
  ];
}

function compareDateSortKeys(a: DateSortKey, b: DateSortKey): number {
  return a[0] - b[0] || a[1] - b[1] || a[2] - b[2];
}

function compareSpouseEdges(a: SpouseEdgeInfo, b: SpouseEdgeInfo): number {
  const dateCmp = compareDateSortKeys(a.startDateKey, b.startDateKey);
  if (dateCmp !== 0) return dateCmp;
  return compareIds(a.unionId, b.unionId);
}

function getPersonGender(sugiNode: PedigreeSugiNode): string {
  if (sugiNode.data.role !== "node") return "unknown";
  return sugiNode.data.node.data.person?.gender ?? "unknown";
}

function orderTwoPersonCouple(
  a: PedigreeSugiNode,
  b: PedigreeSugiNode,
): [PedigreeSugiNode, PedigreeSugiNode] {
  const genderA = getPersonGender(a);
  const genderB = getPersonGender(b);
  if (genderA === "male" && genderB === "female") {
    return [a, b];
  }
  if (genderA === "female" && genderB === "male") {
    return [b, a];
  }
  return compareIds(getSugiNodeSortKey(a), getSugiNodeSortKey(b)) <= 0
    ? [a, b]
    : [b, a];
}

function orderMultiSpouseCluster(
  cluster: PedigreeSugiNode[],
  adjacency: Map<PedigreeSugiNode, Map<PedigreeSugiNode, SpouseEdgeInfo>>,
): PedigreeSugiNode[] {
  if (cluster.length <= 1) return cluster;
  if (cluster.length === 2) return orderTwoPersonCouple(cluster[0], cluster[1]);

  // Identify hub H: highest same-row spouse degree, tie-break compareIds on sort key
  const sortedByHub = [...cluster].sort((a, b) => {
    const degA = adjacency.get(a)?.size ?? 0;
    const degB = adjacency.get(b)?.size ?? 0;
    if (degB !== degA) return degB - degA;
    return compareIds(getSugiNodeSortKey(a), getSugiNodeSortKey(b));
  });
  const hub = sortedByHub[0];
  const hubNeighbors = adjacency.get(hub) ?? new Map<PedigreeSugiNode, SpouseEdgeInfo>();

  // If a single hub dominates (star graph), center H with spouses ordered by
  // (earliestStartDateKey, earliestUnionId, spouseSortKey).
  if (hubNeighbors.size === cluster.length - 1) {
    const orderedSpouses = Array.from(hubNeighbors.entries())
      .sort(([nodeA, edgeA], [nodeB, edgeB]) => {
        const edgeCmp = compareSpouseEdges(edgeA, edgeB);
        if (edgeCmp !== 0) return edgeCmp;
        return compareIds(getSugiNodeSortKey(nodeA), getSugiNodeSortKey(nodeB));
      })
      .map(([node]) => node);

    const left: PedigreeSugiNode[] = [];
    const right: PedigreeSugiNode[] = [];
    for (let i = 0; i < orderedSpouses.length; i++) {
      if (i % 2 === 0) {
        // S1, S3, ... placed outward to the left of H -> [..., S3, S1, H]
        left.unshift(orderedSpouses[i]);
      } else {
        // S2, S4, ... placed outward to the right of H -> [H, S2, S4, ...]
        right.push(orderedSpouses[i]);
      }
    }
    return [...left, hub, ...right];
  }

  // Deterministic chain walk when no single hub dominates (e.g., chain A-B-C-D)
  const startCandidates = [...cluster].sort((a, b) => {
    const degA = adjacency.get(a)?.size ?? 0;
    const degB = adjacency.get(b)?.size ?? 0;
    if (degA !== degB) return degA - degB;
    return compareIds(getSugiNodeSortKey(a), getSugiNodeSortKey(b));
  });
  const visited = new Set<PedigreeSugiNode>();
  const ordered: PedigreeSugiNode[] = [];

  const visit = (node: PedigreeSugiNode): void => {
    if (visited.has(node)) return;
    visited.add(node);
    ordered.push(node);
    const neighbors = adjacency.get(node);
    if (!neighbors) return;
    const sortedNeighbors = Array.from(neighbors.entries())
      .filter(([next]) => !visited.has(next))
      .sort(([nodeA, edgeA], [nodeB, edgeB]) => {
        const edgeCmp = compareSpouseEdges(edgeA, edgeB);
        if (edgeCmp !== 0) return edgeCmp;
        return compareIds(getSugiNodeSortKey(nodeA), getSugiNodeSortKey(nodeB));
      });
    for (const [next] of sortedNeighbors) {
      visit(next);
    }
  };

  for (const candidate of startCandidates) {
    visit(candidate);
  }
  return ordered;
}

function findCycleUnitIndices(
  unitCount: number,
  outgoing: Set<number>[],
): Set<number> {
  let nextIndex = 0;
  const indices = new Array<number>(unitCount).fill(-1);
  const lowLink = new Array<number>(unitCount).fill(0);
  const onStack = new Array<boolean>(unitCount).fill(false);
  const stack: number[] = [];
  const cycleUnits = new Set<number>();

  const strongConnect = (v: number): void => {
    indices[v] = nextIndex;
    lowLink[v] = nextIndex;
    nextIndex += 1;
    stack.push(v);
    onStack[v] = true;

    for (const w of outgoing[v]) {
      if (indices[w] === -1) {
        strongConnect(w);
        lowLink[v] = Math.min(lowLink[v], lowLink[w]);
      } else if (onStack[w]) {
        lowLink[v] = Math.min(lowLink[v], indices[w]);
      }
    }

    if (lowLink[v] === indices[v]) {
      const scc: number[] = [];
      while (stack.length > 0) {
        const w = stack.pop() as number;
        onStack[w] = false;
        scc.push(w);
        if (w === v) break;
      }
      if (scc.length > 1) {
        for (const u of scc) {
          cycleUnits.add(u);
        }
      }
    }
  };

  for (let v = 0; v < unitCount; v++) {
    if (indices[v] === -1) {
      strongConnect(v);
    }
  }
  return cycleUnits;
}

function orderLayerWithCoupleUnits(
  layer: PedigreeSugiNode[],
  prevLayer: PedigreeSugiNode[] | undefined,
  nextLayer: PedigreeSugiNode[] | undefined,
): void {
  if (layer.length <= 1) return;

  const prevPos = new Map<PedigreeSugiNode, number>();
  if (prevLayer) {
    for (let i = 0; i < prevLayer.length; i++) {
      prevPos.set(prevLayer[i], i);
    }
  }

  const nextPos = new Map<PedigreeSugiNode, number>();
  if (nextLayer) {
    for (let i = 0; i < nextLayer.length; i++) {
      nextPos.set(nextLayer[i], i);
    }
  }

  const currentPos = new Map<PedigreeSugiNode, number>();
  const realByGraphNode = new Map<PedigreeDagNode, PedigreeSugiNode>();
  for (let i = 0; i < layer.length; i++) {
    const sugiNode = layer[i];
    currentPos.set(sugiNode, i);
    if (
      sugiNode.data.role === "node" &&
      sugiNode.data.node.data.kind !== "union"
    ) {
      realByGraphNode.set(sugiNode.data.node, sugiNode);
    }
  }

  // Build deduplicated same-row spouse adjacency strictly between real person nodes
  // on this EXACT layer (skipping cross-row unions like T7c).
  const adjacency = new Map<
    PedigreeSugiNode,
    Map<PedigreeSugiNode, SpouseEdgeInfo>
  >();
  const recordSpouseEdge = (
    a: PedigreeSugiNode,
    b: PedigreeSugiNode,
    info: SpouseEdgeInfo,
  ): void => {
    if (a === b) return;
    let mapA = adjacency.get(a);
    if (!mapA) {
      mapA = new Map();
      adjacency.set(a, mapA);
    }
    const existingAB = mapA.get(b);
    if (!existingAB || compareSpouseEdges(info, existingAB) < 0) {
      mapA.set(b, info);
    }

    let mapB = adjacency.get(b);
    if (!mapB) {
      mapB = new Map();
      adjacency.set(b, mapB);
    }
    const existingBA = mapB.get(a);
    if (!existingBA || compareSpouseEdges(info, existingBA) < 0) {
      mapB.set(a, info);
    }
  };

  for (const sugiNode of realByGraphNode.values()) {
    if (sugiNode.data.role !== "node") continue;
    const dagNode = sugiNode.data.node;
    for (const unionNode of dagNode.children()) {
      if (unionNode.data.kind !== "union") continue;
      const sameLayerPartners: PedigreeSugiNode[] = [];
      for (const parent of unionNode.parents()) {
        const partnerSugi = realByGraphNode.get(parent);
        if (partnerSugi && !sameLayerPartners.includes(partnerSugi)) {
          sameLayerPartners.push(partnerSugi);
        }
      }
      if (sameLayerPartners.length !== 2) continue;
      const info: SpouseEdgeInfo = {
        unionId: unionNode.data.entityId,
        startDateKey: getUnionStartDateKey(unionNode.data.union),
      };
      recordSpouseEdge(sameLayerPartners[0], sameLayerPartners[1], info);
    }
  }

  // Partition layer nodes into couple/multi-spouse units and singleton units.
  const visited = new Set<PedigreeSugiNode>();
  let units: PedigreeSugiNode[][] = [];

  for (const node of layer) {
    if (visited.has(node)) continue;
    const neighbors = adjacency.get(node);
    if (!neighbors || neighbors.size === 0) {
      visited.add(node);
      units.push([node]);
      continue;
    }

    const cluster: PedigreeSugiNode[] = [];
    const queue: PedigreeSugiNode[] = [node];
    visited.add(node);
    for (let head = 0; head < queue.length; head++) {
      const curr = queue[head];
      cluster.push(curr);
      const currNeighbors = adjacency.get(curr);
      if (!currNeighbors) continue;
      for (const next of currNeighbors.keys()) {
        if (!visited.has(next)) {
          visited.add(next);
          queue.push(next);
        }
      }
    }

    units.push(orderMultiSpouseCluster(cluster, adjacency));
  }

  const computeUnitBarycenter = (unit: PedigreeSugiNode[]): number => {
    if (prevLayer) {
      let pSum = 0;
      let pCount = 0;
      for (const member of unit) {
        for (const parent of member.parents()) {
          const pIdx = prevPos.get(parent);
          if (pIdx !== undefined) {
            pSum += pIdx;
            pCount += 1;
          }
        }
      }
      if (pCount > 0) {
        return pSum / pCount;
      }
    }

    if (nextLayer) {
      let cSum = 0;
      let cCount = 0;
      for (const member of unit) {
        for (const child of member.children()) {
          const cIdx = nextPos.get(child);
          if (cIdx !== undefined) {
            cSum += cIdx;
            cCount += 1;
          }
        }
      }
      if (cCount > 0) {
        const avgChild = cSum / cCount;
        if (prevLayer && prevLayer.length > 1 && nextLayer.length > 1) {
          return (avgChild / (nextLayer.length - 1)) * (prevLayer.length - 1);
        }
        return avgChild;
      }
    }

    let posSum = 0;
    for (const member of unit) {
      posSum += currentPos.get(member) ?? 0;
    }
    return posSum / unit.length;
  };

  const getCanonicalUnitSortKey = (unit: PedigreeSugiNode[]): string => {
    let minKey = getSugiNodeSortKey(unit[0]);
    for (let i = 1; i < unit.length; i++) {
      const k = getSugiNodeSortKey(unit[i]);
      if (compareIds(k, minKey) < 0) {
        minKey = k;
      }
    }
    return minKey;
  };

  const buildBirthOrderEdges = (
    currentUnits: PedigreeSugiNode[][],
  ): { outgoing: Set<number>[]; inDegree: number[] } => {
    const outgoing: Set<number>[] = Array.from(
      { length: currentUnits.length },
      () => new Set<number>(),
    );
    const inDegree = new Array<number>(currentUnits.length).fill(0);

    const byUnion = new Map<
      string,
      Array<{ unitIdx: number; order: number }>
    >();

    for (let unitIdx = 0; unitIdx < currentUnits.length; unitIdx++) {
      for (const member of currentUnits[unitIdx]) {
        const slot = getBirthOrderSlot(member);
        if (!slot) continue;
        let entries = byUnion.get(slot.parentUnionId);
        if (!entries) {
          entries = [];
          byUnion.set(slot.parentUnionId, entries);
        }
        entries.push({ unitIdx, order: slot.birthOrderIndex });
      }
    }

    for (const entries of byUnion.values()) {
      if (entries.length <= 1) continue;
      entries.sort((a, b) => a.order - b.order);
      for (let i = 0; i < entries.length; i++) {
        for (let j = i + 1; j < entries.length; j++) {
          if (entries[i].order === entries[j].order) continue;
          const from = entries[i].unitIdx;
          const to = entries[j].unitIdx;
          if (from === to) continue;
          if (!outgoing[from].has(to)) {
            outgoing[from].add(to);
            inDegree[to] += 1;
          }
        }
      }
    }

    return { outgoing, inDegree };
  };

  // Detect unit-level birthOrderKnown ordering cycles (double-crossed sibling exchange)
  // and split ONLY the cycle-participating couple unit(s) back to individual nodes.
  let splitOccurred = false;
  let graphState = buildBirthOrderEdges(units);
  while (true) {
    const cycleUnitIndices = findCycleUnitIndices(
      units.length,
      graphState.outgoing,
    );
    if (cycleUnitIndices.size === 0) break;

    let splitAnyThisPass = false;
    const nextUnits: PedigreeSugiNode[][] = [];
    for (let i = 0; i < units.length; i++) {
      const unit = units[i];
      if (cycleUnitIndices.has(i) && unit.length > 1) {
        for (const member of unit) {
          nextUnits.push([member]);
        }
        splitAnyThisPass = true;
        splitOccurred = true;
      } else {
        nextUnits.push(unit);
      }
    }

    if (!splitAnyThisPass) break;
    units = nextUnits;
    graphState = buildBirthOrderEdges(units);
  }

  const unitBarycenters = units.map(computeUnitBarycenter);
  const unitSortKeys = units.map(getCanonicalUnitSortKey);
  const compareUnitIdx = (a: number, b: number): number => {
    const ba = unitBarycenters[a];
    const bb = unitBarycenters[b];
    if (ba !== bb) return ba - bb;
    return compareIds(unitSortKeys[a], unitSortKeys[b]);
  };

  // Deterministic Kahn's topological sort prioritized by (barycenter, canonicalUnitSortKey)
  // so every acyclic birthOrderKnown constraint is preserved alongside couple adjacency.
  const { outgoing, inDegree } = graphState;
  const available: number[] = [];
  for (let i = 0; i < units.length; i++) {
    if (inDegree[i] === 0) {
      available.push(i);
    }
  }

  const orderedUnitIndices: number[] = [];
  const emitted = new Set<number>();
  while (available.length > 0) {
    available.sort(compareUnitIdx);
    const chosen = available.shift() as number;
    emitted.add(chosen);
    orderedUnitIndices.push(chosen);
    for (const next of outgoing[chosen]) {
      inDegree[next] -= 1;
      if (inDegree[next] === 0) {
        available.push(next);
      }
    }
  }

  // Fallback for any irreducible same-unit-impossible residual cycle (singletons only)
  if (orderedUnitIndices.length < units.length) {
    const remaining: number[] = [];
    for (let i = 0; i < units.length; i++) {
      if (!emitted.has(i)) {
        remaining.push(i);
      }
    }
    remaining.sort(compareUnitIdx);
    orderedUnitIndices.push(...remaining);
  }

  const nextLayerOrder: PedigreeSugiNode[] = [];
  for (const unitIdx of orderedUnitIndices) {
    nextLayerOrder.push(...units[unitIdx]);
  }
  layer.splice(0, layer.length, ...nextLayerOrder);

  if (splitOccurred || orderedUnitIndices.length < units.length) {
    enforceBirthOrderOnLayer(layer);
  }
}

const pedigreeLayering: Layering<DagNodeDatum, DagLinkDatum> = <
  N extends DagNodeDatum,
  L extends DagLinkDatum,
>(
  dag: Graph<N, L>,
  sep: Separation<N, L>,
): number => {
  const baseSimplex = layeringSimplex();
  baseSimplex(dag, sep);

  // One bottom-up topological pass over person nodes with outgoing partner edges
  const topo = dag.topological();
  for (let i = topo.length - 1; i >= 0; i--) {
    const node = topo[i];
    if (node.data.kind === "union") continue;
    if (node.nchildren() === 0) continue;

    let minAllowedY = Infinity;
    for (const child of node.children()) {
      const candidateY = child.y - sep(node, child);
      if (candidateY < minAllowedY) {
        minAllowedY = candidateY;
      }
    }

    if (Number.isFinite(minAllowedY) && minAllowedY > node.y) {
      node.y = minAllowedY;
    }
  }

  // Compact layers so every layer index 0..maxLayer is non-empty
  const distinctYs = Array.from(
    new Set(Array.from(dag.nodes(), (n) => n.y)),
  ).sort((a, b) => a - b);
  const yToDenseLayer = new Map<number, number>();
  for (let idx = 0; idx < distinctYs.length; idx++) {
    yToDenseLayer.set(distinctYs[idx], idx);
  }
  for (const node of dag.nodes()) {
    node.y = yToDenseLayer.get(node.y) ?? 0;
  }

  return Math.max(0, distinctYs.length - 1);
};

function pedigreeDecross(layers: PedigreeSugiNode[][]): void {
  // Initial crossing minimization with twolayerAgg
  decrossTwoLayer().order(twolayerAgg())(layers);
  enforceBirthOrderAllLayers(layers);

  // Two deterministic top-down couple-unit sweeps across ALL layers (including layer 0)
  for (let sweep = 0; sweep < 2; sweep++) {
    for (let l = 0; l < layers.length; l++) {
      const prevLayer = l > 0 ? layers[l - 1] : undefined;
      const currLayer = layers[l];
      const nextLayer = l + 1 < layers.length ? layers[l + 1] : undefined;
      orderLayerWithCoupleUnits(currLayer, prevLayer, nextLayer);
    }
  }
}

const pedigreeCoord: Coord<DagNodeDatum, DagLinkDatum> = <
  N extends DagNodeDatum,
  L extends DagLinkDatum,
>(
  layers: SugiNode<N, L>[][],
  sep: SugiSeparation<N, L>,
): number => {
  const baseWidth = coordSimplex()(layers, sep);
  if (layers.length === 0) {
    return baseWidth;
  }

  // Collect ordered child chains per birthOrderKnown union across real nodes
  // and union-to-child dummy link nodes.
  const unionChildren = new Map<
    string,
    Map<number, { realNode?: SugiNode<N, L>; dummyNodes: SugiNode<N, L>[] }>
  >();

  for (const layer of layers) {
    for (const sugiNode of layer) {
      const { data } = sugiNode;
      if (data.role === "node") {
        const nodeData = data.node.data;
        if (
          nodeData.kind !== "union" &&
          nodeData.parentUnionId !== undefined &&
          nodeData.birthOrderIndex !== undefined
        ) {
          let byOrder = unionChildren.get(nodeData.parentUnionId);
          if (!byOrder) {
            byOrder = new Map();
            unionChildren.set(nodeData.parentUnionId, byOrder);
          }
          let entry = byOrder.get(nodeData.birthOrderIndex);
          if (!entry) {
            entry = { dummyNodes: [] };
            byOrder.set(nodeData.birthOrderIndex, entry);
          }
          entry.realNode = sugiNode;
        }
      } else {
        const linkData = data.link.data;
        if (
          linkData.kind === "union-to-child" &&
          linkData.birthOrderIndex !== undefined
        ) {
          let byOrder = unionChildren.get(linkData.unionId);
          if (!byOrder) {
            byOrder = new Map();
            unionChildren.set(linkData.unionId, byOrder);
          }
          let entry = byOrder.get(linkData.birthOrderIndex);
          if (!entry) {
            entry = { dummyNodes: [] };
            byOrder.set(linkData.birthOrderIndex, entry);
          }
          entry.dummyNodes.push(sugiNode);
        }
      }
    }
  }

  // Build deterministic list of ordered sibling sequences
  const orderedSiblingChains: Array<
    Array<{ realNode: SugiNode<N, L>; dummyNodes: SugiNode<N, L>[] }>
  > = [];
  const sortedUnionIds = Array.from(unionChildren.keys()).sort(compareIds);
  for (const uid of sortedUnionIds) {
    const byOrder = unionChildren.get(uid);
    if (!byOrder || byOrder.size <= 1) continue;
    const sortedIndices = Array.from(byOrder.keys()).sort((a, b) => a - b);
    const chain: Array<{
      realNode: SugiNode<N, L>;
      dummyNodes: SugiNode<N, L>[];
    }> = [];
    for (const idx of sortedIndices) {
      const entry = byOrder.get(idx);
      if (entry?.realNode) {
        chain.push({
          realNode: entry.realNode,
          dummyNodes: entry.dummyNodes,
        });
      }
    }
    if (chain.length > 1) {
      orderedSiblingChains.push(chain);
    }
  }

  if (orderedSiblingChains.length > 0) {
    const minSiblingDelta = LAYOUT_CONSTANTS.horizontalGutter;
    const maxIters = 64;
    const eps = 1e-6;

    for (let iter = 0; iter < maxIters; iter++) {
      let changed = false;

      // 1. Enforce cross-layer birthOrderKnown left-to-right ordering
      for (const chain of orderedSiblingChains) {
        for (let i = 0; i < chain.length - 1; i++) {
          const left = chain[i].realNode;
          const right = chain[i + 1].realNode;
          const requiredRightX = left.x + minSiblingDelta;
          if (right.x < requiredRightX - eps) {
            right.x = requiredRightX;
            changed = true;
          }
          for (const dummy of chain[i + 1].dummyNodes) {
            if (dummy.x < requiredRightX - eps) {
              dummy.x = requiredRightX;
              changed = true;
            }
          }
        }
      }

      // 2. Enforce same-layer separation left-to-right
      for (const layer of layers) {
        for (let j = 1; j < layer.length; j++) {
          const prev = layer[j - 1];
          const curr = layer[j];
          const minCurrX = prev.x + sep(prev, curr);
          if (curr.x < minCurrX - eps) {
            curr.x = minCurrX;
            changed = true;
          }
        }
      }

      if (!changed) break;
    }

    // Final guarantee of same-layer separation
    for (const layer of layers) {
      for (let j = 1; j < layer.length; j++) {
        const prev = layer[j - 1];
        const curr = layer[j];
        const minCurrX = prev.x + sep(prev, curr);
        if (curr.x < minCurrX) {
          curr.x = minCurrX;
        }
      }
    }
  }

  // Re-normalize x so left edge starts at 0 and return total width
  let start = Infinity;
  let finish = -Infinity;
  for (const layer of layers) {
    if (layer.length === 0) continue;
    const first = layer[0];
    const last = layer[layer.length - 1];
    start = Math.min(start, first.x - sep(undefined, first));
    finish = Math.max(finish, last.x + sep(last, undefined));
  }
  if (!Number.isFinite(start) || !Number.isFinite(finish)) {
    return baseWidth;
  }
  for (const node of new Set(layers.flat())) {
    node.x -= start;
  }
  return finish - start;
};

function buildSmoothEdgePath(points: LayoutPoint[]): string {
  if (points.length === 0) return "";
  if (points.length === 1) {
    return `M ${points[0].x} ${points[0].y}`;
  }
  const segments: string[] = [`M ${points[0].x} ${points[0].y}`];
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i];
    const b = points[i + 1];
    const midY = round2((a.y + b.y) / 2);
    segments.push(`C ${a.x} ${midY}, ${b.x} ${midY}, ${b.x} ${b.y}`);
  }
  return segments.join(" ");
}

function buildCanonicalDag(familyGraph: FamilyGraph): {
  peopleSorted: Person[];
  unionsSorted: Union[];
  components: Array<{
    minEntityId: string;
    personIds: string[];
    unionIds: string[];
  }>;
  personById: Map<string, Person>;
  unionById: Map<string, Union>;
  parentUnionOfPerson: Map<string, { unionId: string; birthOrderIndex?: number }>;
  unionIdNeedsPrefix: boolean;
} {
  const peopleSorted = [...familyGraph.people].sort((a, b) =>
    compareIds(a.id, b.id),
  );
  const unionsSorted = [...familyGraph.unions].sort((a, b) =>
    compareIds(a.id, b.id),
  );

  const personById = new Map<string, Person>();
  for (const person of peopleSorted) {
    personById.set(person.id, person);
  }

  const unionById = new Map<string, Union>();
  let unionIdNeedsPrefix = false;
  for (const union of unionsSorted) {
    unionById.set(union.id, union);
    if (personById.has(union.id)) {
      unionIdNeedsPrefix = true;
    }
  }

  // Record parent union and birth order index per child
  const parentUnionOfPerson = new Map<
    string,
    { unionId: string; birthOrderIndex?: number }
  >();
  for (const union of unionsSorted) {
    const rawChildIds = union.childIds ?? [];
    const seenChildren = new Set<string>();
    const dedupedChildren: string[] = [];
    for (const cid of rawChildIds) {
      if (personById.has(cid) && !seenChildren.has(cid)) {
        seenChildren.add(cid);
        dedupedChildren.push(cid);
      }
    }

    const orderedChildren = union.birthOrderKnown
      ? dedupedChildren
      : [...dedupedChildren].sort(compareIds);

    for (let idx = 0; idx < orderedChildren.length; idx++) {
      const cid = orderedChildren[idx];
      if (!parentUnionOfPerson.has(cid)) {
        parentUnionOfPerson.set(cid, {
          unionId: union.id,
          birthOrderIndex: union.birthOrderKnown ? idx : undefined,
        });
      }
    }
  }

  // Build undirected adjacency for deterministic connected-component splitting
  const adj = new Map<string, string[]>();
  const addAdj = (a: string, b: string): void => {
    let listA = adj.get(a);
    if (!listA) {
      listA = [];
      adj.set(a, listA);
    }
    listA.push(b);

    let listB = adj.get(b);
    if (!listB) {
      listB = [];
      adj.set(b, listB);
    }
    listB.push(a);
  };

  for (const person of peopleSorted) {
    adj.set(`P:${person.id}`, []);
  }
  for (const union of unionsSorted) {
    const uKey = `U:${union.id}`;
    adj.set(uKey, []);
    for (const pid of union.partnerIds) {
      if (personById.has(pid)) {
        addAdj(`P:${pid}`, uKey);
      }
    }
    for (const cid of union.childIds ?? []) {
      if (personById.has(cid)) {
        addAdj(uKey, `P:${cid}`);
      }
    }
  }

  const visited = new Set<string>();
  const components: Array<{
    minEntityId: string;
    personIds: string[];
    unionIds: string[];
  }> = [];

  const allKeys = [
    ...peopleSorted.map((p) => `P:${p.id}`),
    ...unionsSorted.map((u) => `U:${u.id}`),
  ];

  for (const startKey of allKeys) {
    if (visited.has(startKey)) continue;
    const queue: string[] = [startKey];
    visited.add(startKey);
    const personIds: string[] = [];
    const unionIds: string[] = [];

    for (let head = 0; head < queue.length; head++) {
      const curr = queue[head];
      if (curr.startsWith("P:")) {
        personIds.push(curr.slice(2));
      } else {
        unionIds.push(curr.slice(2));
      }
      const neighbors = adj.get(curr) ?? [];
      for (const next of neighbors) {
        if (!visited.has(next)) {
          visited.add(next);
          queue.push(next);
        }
      }
    }

    personIds.sort(compareIds);
    unionIds.sort(compareIds);
    const minEntityId =
      personIds.length > 0 && unionIds.length > 0
        ? compareIds(personIds[0], unionIds[0]) <= 0
          ? personIds[0]
          : unionIds[0]
        : personIds[0] ?? unionIds[0] ?? "";

    components.push({ minEntityId, personIds, unionIds });
  }

  components.sort((a, b) => compareIds(a.minEntityId, b.minEntityId));

  return {
    peopleSorted,
    unionsSorted,
    components,
    personById,
    unionById,
    parentUnionOfPerson,
    unionIdNeedsPrefix,
  };
}

export function computeFamilyLayout(familyGraph: FamilyGraph): LayoutResult {
  if (familyGraph.people.length === 0 && familyGraph.unions.length === 0) {
    return {
      nodes: [],
      edges: [],
      bounds: {
        width: 0,
        height: 0,
        padding: LAYOUT_CONSTANTS.canvasPadding,
      },
    };
  }

  const {
    components,
    personById,
    unionById,
    parentUnionOfPerson,
    unionIdNeedsPrefix,
  } = buildCanonicalDag(familyGraph);

  if (components.length === 0) {
    return {
      nodes: [],
      edges: [],
      bounds: {
        width: 0,
        height: 0,
        padding: LAYOUT_CONSTANTS.canvasPadding,
      },
    };
  }

  const sugiLayout = sugiyama()
    .layering(pedigreeLayering)
    .decross(pedigreeDecross)
    .coord(pedigreeCoord)
    .nodeSize((node: PedigreeDagNode) => [
      node.data.width + LAYOUT_CONSTANTS.horizontalGutter,
      node.data.height + LAYOUT_CONSTANTS.verticalLayerGap,
    ])
    .gap([0, 0]);

  const outNodes: LayoutNode[] = [];
  const outEdges: LayoutEdge[] = [];

  let cursorX: number = LAYOUT_CONSTANTS.canvasPadding;
  let maxBottomY: number = LAYOUT_CONSTANTS.canvasPadding;

  for (let compIdx = 0; compIdx < components.length; compIdx++) {
    const comp = components[compIdx];

    // Fast path for single-node components (no simplex needed)
    if (comp.personIds.length === 1 && comp.unionIds.length === 0) {
      const person = personById.get(comp.personIds[0]);
      if (!person) continue;
      const isPlaceholder = Boolean(person.isPlaceholder);
      const width = isPlaceholder
        ? LAYOUT_CONSTANTS.placeholderWidth
        : LAYOUT_CONSTANTS.personWidth;
      const height = isPlaceholder
        ? LAYOUT_CONSTANTS.placeholderHeight
        : LAYOUT_CONSTANTS.personHeight;
      const x = round2(cursorX);
      const y = round2(LAYOUT_CONSTANTS.canvasPadding);

      outNodes.push({
        id: person.id,
        entityId: person.id,
        kind: isPlaceholder ? "placeholder" : "person",
        x,
        y,
        width,
        height,
        centerX: round2(x + width / 2),
        centerY: round2(y + height / 2),
        layer: 0,
        componentIndex: compIdx,
        person,
      });

      cursorX = round2(x + width + LAYOUT_CONSTANTS.componentGutter);
      maxBottomY = Math.max(maxBottomY, round2(y + height));
      continue;
    }

    // Build d3-dag MutGraph for this connected component in canonical ID order
    const dag = graph<DagNodeDatum, DagLinkDatum>();
    const dagPersonNodes = new Map<string, MutGraphNode<DagNodeDatum, DagLinkDatum>>();
    const dagUnionNodes = new Map<string, MutGraphNode<DagNodeDatum, DagLinkDatum>>();

    for (const pid of comp.personIds) {
      const person = personById.get(pid);
      if (!person) continue;
      const isPlaceholder = Boolean(person.isPlaceholder);
      const parentInfo = parentUnionOfPerson.get(pid);
      const node = dag.node({
        layoutId: person.id,
        entityId: person.id,
        kind: isPlaceholder ? "placeholder" : "person",
        width: isPlaceholder
          ? LAYOUT_CONSTANTS.placeholderWidth
          : LAYOUT_CONSTANTS.personWidth,
        height: isPlaceholder
          ? LAYOUT_CONSTANTS.placeholderHeight
          : LAYOUT_CONSTANTS.personHeight,
        person,
        parentUnionId: parentInfo?.unionId,
        birthOrderIndex: parentInfo?.birthOrderIndex,
      });
      dagPersonNodes.set(pid, node);
    }

    for (const uid of comp.unionIds) {
      const union = unionById.get(uid);
      if (!union) continue;
      const canonicalUnion: Union = {
        ...union,
        partnerIds: [...union.partnerIds].sort(compareIds),
        ...(union.childIds !== undefined
          ? {
              childIds: union.birthOrderKnown
                ? [...union.childIds]
                : [...union.childIds].sort(compareIds),
            }
          : {}),
      };
      const layoutId = unionIdNeedsPrefix ? `union:${union.id}` : union.id;
      const node = dag.node({
        layoutId,
        entityId: union.id,
        kind: "union",
        width: LAYOUT_CONSTANTS.unionHubSize,
        height: LAYOUT_CONSTANTS.unionHubSize,
        union: canonicalUnion,
      });
      dagUnionNodes.set(uid, node);
    }

    // Add edges deterministically: partner -> union, then union -> child
    for (const uid of comp.unionIds) {
      const union = unionById.get(uid);
      const uNode = dagUnionNodes.get(uid);
      if (!union || !uNode) continue;

      const seenPartners = new Set<string>();
      const partnerIds = [...union.partnerIds].sort(compareIds);
      for (const pid of partnerIds) {
        if (seenPartners.has(pid)) continue;
        seenPartners.add(pid);
        const pNode = dagPersonNodes.get(pid);
        if (pNode) {
          dag.link(pNode, uNode, {
            kind: "partner-to-union",
            unionId: union.id,
            personId: pid,
          });
        }
      }

      const rawChildren = union.childIds ?? [];
      const seenChildren = new Set<string>();
      const dedupedChildren: string[] = [];
      for (const cid of rawChildren) {
        if (dagPersonNodes.has(cid) && !seenChildren.has(cid)) {
          seenChildren.add(cid);
          dedupedChildren.push(cid);
        }
      }
      const orderedChildren = union.birthOrderKnown
        ? dedupedChildren
        : [...dedupedChildren].sort(compareIds);

      for (let idx = 0; idx < orderedChildren.length; idx++) {
        const cid = orderedChildren[idx];
        const cNode = dagPersonNodes.get(cid);
        if (cNode) {
          dag.link(uNode, cNode, {
            kind: "union-to-child",
            unionId: union.id,
            personId: cid,
            birthOrderIndex: union.birthOrderKnown ? idx : undefined,
          });
        }
      }
    }

    // Execute d3-dag Sugiyama with pedigreeLayering & pedigreeDecross
    sugiLayout(dag);

    // Compute tight bounding box of component cards/hubs
    const dagNodes = Array.from(dag.nodes());
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    const distinctCenterYs = new Set<number>();

    for (const dNode of dagNodes) {
      const left = dNode.x - dNode.data.width / 2;
      const top = dNode.y - dNode.data.height / 2;
      const right = left + dNode.data.width;
      const bottom = top + dNode.data.height;
      if (left < minX) minX = left;
      if (top < minY) minY = top;
      if (right > maxX) maxX = right;
      if (bottom > maxY) maxY = bottom;
      distinctCenterYs.add(round2(dNode.y));
    }

    const sortedRowYs = Array.from(distinctCenterYs).sort((a, b) => a - b);
    const rowLayerIndex = new Map<number, number>();
    for (let i = 0; i < sortedRowYs.length; i++) {
      rowLayerIndex.set(sortedRowYs[i], i);
    }

    const shiftX = cursorX - minX;
    const shiftY = LAYOUT_CONSTANTS.canvasPadding - minY;

    const compLayoutNodeByDagNode = new Map<PedigreeDagNode, LayoutNode>();
    const compNodes: LayoutNode[] = [];

    for (const dNode of dagNodes) {
      const x = round2(dNode.x - dNode.data.width / 2 + shiftX);
      const y = round2(dNode.y - dNode.data.height / 2 + shiftY);
      const layoutNode: LayoutNode = {
        id: dNode.data.layoutId,
        entityId: dNode.data.entityId,
        kind: dNode.data.kind,
        x,
        y,
        width: dNode.data.width,
        height: dNode.data.height,
        centerX: round2(x + dNode.data.width / 2),
        centerY: round2(y + dNode.data.height / 2),
        layer: rowLayerIndex.get(round2(dNode.y)) ?? 0,
        componentIndex: compIdx,
        ...(dNode.data.person ? { person: dNode.data.person } : {}),
        ...(dNode.data.union ? { union: dNode.data.union } : {}),
      };
      compNodes.push(layoutNode);
      compLayoutNodeByDagNode.set(dNode, layoutNode);
    }

    compNodes.sort((a, b) => compareIds(a.id, b.id));
    outNodes.push(...compNodes);

    // Track partner Ys per union to detect cross-row spouse edges (e.g., T7c)
    const partnerYsByUnion = new Map<string, Set<number>>();
    for (const link of dag.links()) {
      if (link.data.kind !== "partner-to-union") continue;
      const partnerLayout = compLayoutNodeByDagNode.get(link.source);
      if (!partnerLayout) continue;
      let ySet = partnerYsByUnion.get(link.data.unionId);
      if (!ySet) {
        ySet = new Set<number>();
        partnerYsByUnion.set(link.data.unionId, ySet);
      }
      ySet.add(partnerLayout.layer);
    }

    const compEdges: LayoutEdge[] = [];
    for (const link of dag.links()) {
      const srcLayout = compLayoutNodeByDagNode.get(link.source);
      const tgtLayout = compLayoutNodeByDagNode.get(link.target);
      if (!srcLayout || !tgtLayout) continue;

      const sourceAnchor: LayoutPoint = {
        x: srcLayout.centerX,
        y: round2(srcLayout.y + srcLayout.height),
      };
      const targetAnchor: LayoutPoint = {
        x: tgtLayout.centerX,
        y: tgtLayout.y,
      };

      const intermediatePoints: LayoutPoint[] = link.points
        .slice(1, -1)
        .map(([px, py]) => ({
          x: round2(px + shiftX),
          y: round2(py + shiftY),
        }));

      const points: LayoutPoint[] = [
        sourceAnchor,
        ...intermediatePoints,
        targetAnchor,
      ];

      const unionPartnerLayers = partnerYsByUnion.get(link.data.unionId);
      const partnersOnDifferentRows =
        unionPartnerLayers !== undefined && unionPartnerLayers.size > 1;
      const isCrossRow =
        link.data.kind === "partner-to-union" &&
        (partnersOnDifferentRows || intermediatePoints.length > 0);

      compEdges.push({
        id: `${link.data.kind}:${srcLayout.id}->${tgtLayout.id}`,
        kind: link.data.kind,
        unionId: link.data.unionId,
        personId: link.data.personId,
        sourceId: srcLayout.id,
        targetId: tgtLayout.id,
        source: sourceAnchor,
        target: targetAnchor,
        points,
        path: buildSmoothEdgePath(points),
        isCrossRow,
      });
    }

    compEdges.sort((a, b) => compareIds(a.id, b.id));
    outEdges.push(...compEdges);

    const compWidth = maxX - minX;
    const compHeight = maxY - minY;
    cursorX = round2(cursorX + compWidth + LAYOUT_CONSTANTS.componentGutter);
    maxBottomY = Math.max(
      maxBottomY,
      round2(LAYOUT_CONSTANTS.canvasPadding + compHeight),
    );
  }

  outNodes.sort(
    (a, b) => a.componentIndex - b.componentIndex || compareIds(a.id, b.id),
  );
  outEdges.sort((a, b) => compareIds(a.id, b.id));

  const totalWidth = round2(
    cursorX -
      LAYOUT_CONSTANTS.componentGutter +
      LAYOUT_CONSTANTS.canvasPadding,
  );
  const totalHeight = round2(maxBottomY + LAYOUT_CONSTANTS.canvasPadding);

  return {
    nodes: outNodes,
    edges: outEdges,
    bounds: {
      width: totalWidth,
      height: totalHeight,
      padding: LAYOUT_CONSTANTS.canvasPadding,
    },
  };
}
