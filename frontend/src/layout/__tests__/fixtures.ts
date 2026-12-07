import type { FamilyGraph, Person, Union } from "../types";

function makePerson(
  id: string,
  displayName: string,
  opts: Partial<Person> = {},
): Person {
  return {
    id,
    displayName,
    aliases: [],
    isPlaceholder: false,
    gender: "unknown",
    ...opts,
  };
}

function makeUnion(
  id: string,
  partnerIds: string[],
  childIds: string[] = [],
  opts: Partial<Union> = {},
): Union {
  return {
    id,
    partnerIds,
    childIds,
    birthOrderKnown: false,
    unionType: "marriage",
    unionStatus: "active",
    ...opts,
  };
}

export const T1_empty: FamilyGraph = {
  schemaVersion: 1,
  people: [],
  unions: [],
};

export const T1_single: FamilyGraph = {
  schemaVersion: 1,
  people: [makePerson("p1", "Person One", { gender: "female" })],
  unions: [],
};

export const T2_couple: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("p1", "Partner One", { gender: "male" }),
    makePerson("p2", "Partner Two", { gender: "female" }),
  ],
  unions: [makeUnion("u1", ["p1", "p2"])],
};

export const T2_trio: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("p1", "Parent One", { gender: "male" }),
    makePerson("p2", "Parent Two", { gender: "female" }),
    makePerson("p3", "Child One", { gender: "female" }),
  ],
  unions: [
    makeUnion("u1", ["p1", "p2"], ["p3"], { birthOrderKnown: true }),
  ],
};

// Deliberate non-alphabetical childIds to test birthOrderKnown preservation
export const T3_three_gen: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("gp1", "Grandfather", { gender: "male" }),
    makePerson("gp2", "Grandmother", { gender: "female" }),
    makePerson("z_first", "Eldest Child", { gender: "female" }),
    makePerson("a_second", "Middle Child", { gender: "male" }),
    makePerson("m_third", "Youngest Child", { gender: "male" }),
    makePerson("sp_z", "Spouse of Eldest", { gender: "male" }),
    makePerson("sp_m", "Spouse of Youngest", { gender: "female" }),
    makePerson("gc_z", "Grandchild One", { gender: "male" }),
    makePerson("gc_a", "Grandchild Two", { gender: "female" }),
    makePerson("gc_m", "Grandchild Three", { gender: "female" }),
  ],
  unions: [
    makeUnion("u_gp", ["gp1", "gp2"], ["z_first", "a_second", "m_third"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_z", ["z_first", "sp_z"], ["gc_z", "gc_a"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_m", ["m_third", "sp_m"], ["gc_m"], {
      birthOrderKnown: true,
    }),
  ],
};

// 8 ordered siblings (non-alphabetical IDs), 3 married with children
export const T4_large_siblings: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("p_father", "Father", { gender: "male" }),
    makePerson("p_mother", "Mother", { gender: "female" }),
    makePerson("sib_8", "Sibling 1 (Oldest)", { gender: "female" }),
    makePerson("sib_1", "Sibling 2", { gender: "male" }),
    makePerson("sib_7", "Sibling 3", { gender: "female" }),
    makePerson("sib_2", "Sibling 4", { gender: "male" }),
    makePerson("sib_6", "Sibling 5", { gender: "female" }),
    makePerson("sib_3", "Sibling 6", { gender: "male" }),
    makePerson("sib_5", "Sibling 7", { gender: "female" }),
    makePerson("sib_4", "Sibling 8 (Youngest)", { gender: "male" }),
    makePerson("sp_8", "Spouse of Sib 1", { gender: "male" }),
    makePerson("sp_2", "Spouse of Sib 4", { gender: "female" }),
    makePerson("sp_5", "Spouse of Sib 7", { gender: "male" }),
    makePerson("c_8a", "Child 8A", { gender: "female" }),
    makePerson("c_8b", "Child 8B", { gender: "male" }),
    makePerson("c_2a", "Child 2A", { gender: "male" }),
    makePerson("c_5a", "Child 5A", { gender: "female" }),
    makePerson("c_5b", "Child 5B", { gender: "male" }),
  ],
  unions: [
    makeUnion(
      "u_root",
      ["p_father", "p_mother"],
      [
        "sib_8",
        "sib_1",
        "sib_7",
        "sib_2",
        "sib_6",
        "sib_3",
        "sib_5",
        "sib_4",
      ],
      { birthOrderKnown: true },
    ),
    makeUnion("u_s8", ["sib_8", "sp_8"], ["c_8a", "c_8b"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_s2", ["sib_2", "sp_2"], ["c_2a"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_s5", ["sib_5", "sp_5"], ["c_5a", "c_5b"], {
      birthOrderKnown: true,
    }),
  ],
};

// Concurrent active unions + divorced -> remarried same couple + half-siblings
export const T5_remarriage_concurrent: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("anchor", "Anchor Person", { gender: "male" }),
    makePerson("spouse_a", "First Spouse", { gender: "female" }),
    makePerson("spouse_b", "Second Spouse", { gender: "female" }),
    makePerson("c_div", "Child From First Marriage", { gender: "female" }),
    makePerson("c_rem", "Child From Remarriage", { gender: "male" }),
    makePerson("c_con1", "Concurrent Child 1", { gender: "female" }),
    makePerson("c_con2", "Concurrent Child 2", { gender: "male" }),
  ],
  unions: [
    makeUnion("u_divorced", ["anchor", "spouse_a"], ["c_div"], {
      unionStatus: "divorced",
      birthOrderKnown: true,
    }),
    makeUnion("u_remarried", ["anchor", "spouse_a"], ["c_rem"], {
      unionStatus: "active",
      birthOrderKnown: true,
    }),
    makeUnion("u_concurrent", ["anchor", "spouse_b"], ["c_con1", "c_con2"], {
      unionStatus: "active",
      birthOrderKnown: true,
    }),
  ],
};

// Same-generation cross-cousin diamond
export const T6_cross_cousin_diamond: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("gp_m", "Grandfather", { gender: "male" }),
    makePerson("gp_f", "Grandmother", { gender: "female" }),
    makePerson("father", "Father", { gender: "male" }),
    makePerson("aunt", "Paternal Aunt", { gender: "female" }),
    makePerson("mother", "Mother", { gender: "female" }),
    makePerson("uncle_in", "Aunt Husband", { gender: "male" }),
    makePerson("cousin_son", "Cross-Cousin Son", { gender: "male" }),
    makePerson("cousin_dau", "Cross-Cousin Daughter", { gender: "female" }),
    makePerson("cc_child", "Great-Grandchild", { gender: "female" }),
  ],
  unions: [
    makeUnion("u_gp", ["gp_m", "gp_f"], ["father", "aunt"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_f", ["father", "mother"], ["cousin_son"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_a", ["aunt", "uncle_in"], ["cousin_dau"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_cc", ["cousin_son", "cousin_dau"], ["cc_child"], {
      birthOrderKnown: true,
    }),
  ],
};

// Single maternal uncle-niece marriage
export const T7a_uncle_niece: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("gp_m", "Maternal Grandfather", { gender: "male" }),
    makePerson("gp_f", "Maternal Grandmother", { gender: "female" }),
    makePerson("sis", "Elder Sister", { gender: "female" }),
    makePerson("uncle", "Younger Maternal Uncle", { gender: "male" }),
    makePerson("bil", "Sister Husband", { gender: "male" }),
    makePerson("niece", "Niece", { gender: "female" }),
    makePerson("un_child", "Child of Uncle-Niece", { gender: "male" }),
  ],
  unions: [
    makeUnion("u_gp", ["gp_m", "gp_f"], ["sis", "uncle"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_sis", ["sis", "bil"], ["niece"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_un", ["uncle", "niece"], ["un_child"], {
      birthOrderKnown: true,
    }),
  ],
};

// Two consecutive generations of maternal uncle-niece marriages
export const T7b_consecutive_collateral: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("gp0_m", "Gen 0 Grandfather", { gender: "male" }),
    makePerson("gp0_f", "Gen 0 Grandmother", { gender: "female" }),
    makePerson("g1_sis", "Gen 1 Elder Sister", { gender: "female" }),
    makePerson("g1_uncle", "Gen 1 Maternal Uncle", { gender: "male" }),
    makePerson("g1_husb", "Gen 1 Husband", { gender: "male" }),
    makePerson("g2_sis", "Gen 2 Elder Niece", { gender: "female" }),
    makePerson("g2_uncle", "Gen 2 Younger Uncle", { gender: "male" }),
    makePerson("g3_niece", "Gen 3 Niece", { gender: "female" }),
    makePerson("g4_child", "Gen 4 Child", { gender: "male" }),
  ],
  unions: [
    makeUnion("u0", ["gp0_m", "gp0_f"], ["g1_sis", "g1_uncle"], {
      birthOrderKnown: true,
    }),
    makeUnion("u1", ["g1_sis", "g1_husb"], ["g2_sis", "g2_uncle"], {
      birthOrderKnown: true,
    }),
    makeUnion("u2", ["g1_uncle", "g2_sis"], ["g3_niece"], {
      birthOrderKnown: true,
    }),
    makeUnion("u3", ["g2_uncle", "g3_niece"], ["g4_child"], {
      birthOrderKnown: true,
    }),
  ],
};

// Reciprocal inter-generational collateral diamond where exact same-row alignment
// for both reciprocal unions is mathematically impossible
export const T7c_reciprocal_collateral: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("a_gp1", "Family A Ancestor 1", { gender: "male" }),
    makePerson("a_gp2", "Family A Ancestor 2", { gender: "female" }),
    makePerson("b_gp1", "Family B Ancestor 1", { gender: "male" }),
    makePerson("b_gp2", "Family B Ancestor 2", { gender: "female" }),
    makePerson("a_par", "Family A Parent", { gender: "male" }),
    makePerson("a_sib", "Family A Sibling", { gender: "female" }),
    makePerson("b_par", "Family B Parent", { gender: "male" }),
    makePerson("b_sib", "Family B Sibling", { gender: "female" }),
    makePerson("a_sp", "Family A First Spouse", { gender: "female" }),
    makePerson("b_sp", "Family B First Spouse", { gender: "female" }),
    makePerson("a_child", "Family A Child", { gender: "female" }),
    makePerson("b_child", "Family B Child", { gender: "female" }),
    makePerson("r_child1", "Reciprocal Child 1", { gender: "male" }),
    makePerson("r_child2", "Reciprocal Child 2", { gender: "female" }),
  ],
  unions: [
    makeUnion("u_agp", ["a_gp1", "a_gp2"], ["a_par", "a_sib"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_bgp", ["b_gp1", "b_gp2"], ["b_par", "b_sib"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_a", ["a_par", "a_sp"], ["a_child"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_b", ["b_par", "b_sp"], ["b_child"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_recip1", ["a_par", "b_child"], ["r_child1"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_recip2", ["b_par", "a_child"], ["r_child2"], {
      birthOrderKnown: true,
    }),
  ],
};

// Disconnected forest with placeholder parent, single-parent union, and detached individual
export const T8_forest_placeholders: FamilyGraph = {
  schemaVersion: 1,
  people: [
    makePerson("ph_father", "Unknown Father", {
      isPlaceholder: true,
      gender: "male",
    }),
    makePerson("known_mother", "Known Mother", { gender: "female" }),
    makePerson("f_c1", "Forest Child 1", { gender: "female" }),
    makePerson("f_c2", "Forest Child 2", { gender: "male" }),
    makePerson("solo_parent", "Solo Parent", { gender: "female" }),
    makePerson("solo_child", "Solo Child", { gender: "unknown" }),
    makePerson("detached", "Detached Individual", { gender: "non_binary" }),
  ],
  unions: [
    makeUnion("u_ph", ["ph_father", "known_mother"], ["f_c1", "f_c2"], {
      birthOrderKnown: true,
    }),
    makeUnion("u_solo", ["solo_parent"], ["solo_child"], {
      birthOrderKnown: true,
    }),
  ],
};

// Deterministic 180-person multi-generation synthetic tree
function buildB180Scale(): FamilyGraph {
  const people: Person[] = [];
  const unions: Union[] = [];

  let pSeq = 1;
  let uSeq = 1;
  const addP = (label: string, opts: Partial<Person> = {}): string => {
    const id = `b180_p_${String(pSeq++).padStart(3, "0")}`;
    people.push(makePerson(id, label, opts));
    return id;
  };
  const addU = (
    partnerIds: string[],
    childIds: string[] = [],
    opts: Partial<Union> = {},
  ): string => {
    const id = `b180_u_${String(uSeq++).padStart(3, "0")}`;
    unions.push(makeUnion(id, partnerIds, childIds, opts));
    return id;
  };

  // Main Tree: 5 generations with Tamil topologies + ordered siblings + placeholders + remarriages
  const rootM = addP("Root Grandfather", { gender: "male" });
  const rootF = addP("Root Grandmother", { gender: "female" });

  // Gen 1: 6 ordered children
  const g1 = Array.from({ length: 6 }, (_, i) =>
    addP(`G1 Child ${i + 1}`, { gender: i % 2 === 0 ? "female" : "male" }),
  );
  addU([rootM, rootF], g1, { birthOrderKnown: true });

  // G1[0] (elder sis) + spouse -> G2 branch with uncle-niece link to G1[5]
  const g1Sp0 = addP("G1 Spouse 0", { gender: "male" });
  const g2Niece = addP("G2 Niece", { gender: "female" });
  const g2Bro = addP("G2 Brother", { gender: "male" });
  addU([g1[0], g1Sp0], [g2Niece, g2Bro], { birthOrderKnown: true });

  // Maternal uncle G1[5] marries G2 Niece
  const g3UnChildren = [
    addP("G3 UN Child 1", { gender: "female" }),
    addP("G3 UN Child 2", { gender: "male" }),
  ];
  addU([g1[5], g2Niece], g3UnChildren, { birthOrderKnown: true });

  // G1[1] and G1[2] form cross-cousin diamond
  const g1Sp1 = addP("G1 Spouse 1", { gender: "female" });
  const g1Sp2 = addP("G1 Spouse 2", { gender: "male" });
  const ccBoy = addP("CC Boy", { gender: "male" });
  const ccGirl = addP("CC Girl", { gender: "female" });
  const ccExtra = Array.from({ length: 4 }, (_, i) =>
    addP(`G2 CC Sibling ${i + 1}`, { gender: i % 2 === 0 ? "male" : "female" }),
  );
  addU([g1[1], g1Sp1], [ccBoy, ccExtra[0], ccExtra[1]], {
    birthOrderKnown: true,
  });
  addU([g1[2], g1Sp2], [ccExtra[2], ccGirl, ccExtra[3]], {
    birthOrderKnown: true,
  });
  const ccOffspring = Array.from({ length: 3 }, (_, i) =>
    addP(`G3 CC Offspring ${i + 1}`, {
      gender: i % 2 === 0 ? "female" : "male",
    }),
  );
  addU([ccBoy, ccGirl], ccOffspring, { birthOrderKnown: true });

  // G1[3] remarriage + concurrent active union
  const g1Sp3a = addP("G1 Spouse 3A", { gender: "female" });
  const g1Sp3b = addP("G1 Spouse 3B", { gender: "female" });
  const g2Half1 = [
    addP("G2 Half 1A", { gender: "male" }),
    addP("G2 Half 1B", { gender: "female" }),
  ];
  const g2Half2 = [
    addP("G2 Half 2A", { gender: "female" }),
    addP("G2 Half 2B", { gender: "male" }),
  ];
  addU([g1[3], g1Sp3a], g2Half1, {
    unionStatus: "divorced",
    birthOrderKnown: true,
  });
  addU([g1[3], g1Sp3b], g2Half2, {
    unionStatus: "active",
    birthOrderKnown: true,
  });

  // G1[4] with placeholder spouse
  const g1Ph4 = addP("Unknown Spouse of G1-4", {
    isPlaceholder: true,
    gender: "female",
  });
  const g2PhKids = Array.from({ length: 5 }, (_, i) =>
    addP(`G2 PH Kid ${i + 1}`, { gender: i % 2 === 0 ? "male" : "female" }),
  );
  addU([g1[4], g1Ph4], g2PhKids, { birthOrderKnown: true });

  // Expand branches down to reach ~180 people deterministically
  const g2Expandable = [
    g2Bro,
    ...ccExtra,
    ...g2Half1,
    ...g2Half2,
    ...g2PhKids,
  ];
  const g3Pool: string[] = [...g3UnChildren, ...ccOffspring];

  for (let i = 0; i < g2Expandable.length && people.length < 155; i++) {
    const parent = g2Expandable[i];
    const spouse = addP(`G2 Spouse ${i + 1}`, {
      isPlaceholder: i % 7 === 0,
      gender: i % 2 === 0 ? "female" : "male",
    });
    const childCount = i % 3 === 0 ? 4 : 3;
    const kids: string[] = [];
    for (let c = 0; c < childCount && people.length < 160; c++) {
      const child = addP(`G3 Kid ${i + 1}-${c + 1}`, {
        gender: c % 2 === 0 ? "male" : "female",
      });
      kids.push(child);
      g3Pool.push(child);
    }
    if (kids.length > 0) {
      addU([parent, spouse], kids, { birthOrderKnown: i % 2 === 0 });
    }
  }

  // Disconnected Branch 1 (8 people)
  const d1A = addP("Disconnected 1A", { gender: "male" });
  const d1B = addP("Unknown Mother D1", {
    isPlaceholder: true,
    gender: "female",
  });
  const d1Kids = [
    addP("D1 Child 1", { gender: "female" }),
    addP("D1 Child 2", { gender: "male" }),
    addP("D1 Child 3", { gender: "female" }),
  ];
  addU([d1A, d1B], d1Kids, { birthOrderKnown: true });
  const d1Sp = addP("D1 Child 1 Spouse", { gender: "male" });
  const d1Grand = addP("D1 Grandchild", { gender: "female" });
  addU([d1Kids[0], d1Sp], [d1Grand], { birthOrderKnown: true });

  // Disconnected Branch 2 (single detached person)
  addP("Disconnected Solo", { gender: "unknown" });

  // Top off remaining people into Gen 4 under g3Pool up to exact 180 people
  let idx = 0;
  while (people.length < 180 && idx < g3Pool.length) {
    const parent = g3Pool[idx++];
    if (people.length === 179) {
      // Single-parent union with 1 child would add 1 -> wait, spouse + child = 2,
      // so single-parent union adds exactly 1 person cleanly!
      const leaf = addP(`G4 Leaf ${idx}`, { gender: "unknown" });
      addU([parent], [leaf], { birthOrderKnown: true });
      break;
    }
    const spouse = addP(`G3 Spouse ${idx}`, { gender: "unknown" });
    const remaining = 180 - people.length;
    const nKids = Math.min(2, remaining);
    const kids: string[] = [];
    for (let k = 0; k < nKids; k++) {
      kids.push(addP(`G4 Leaf ${idx}-${k + 1}`, { gender: "unknown" }));
    }
    addU([parent, spouse], kids, { birthOrderKnown: true });
  }

  return {
    schemaVersion: 1,
    people,
    unions,
  };
}

export const B180_scale: FamilyGraph = buildB180Scale();

export const ALL_CANONICAL_FIXTURES = [
  { name: "T1_empty", graph: T1_empty },
  { name: "T1_single", graph: T1_single },
  { name: "T2_couple", graph: T2_couple },
  { name: "T2_trio", graph: T2_trio },
  { name: "T3_three_gen", graph: T3_three_gen },
  { name: "T4_large_siblings", graph: T4_large_siblings },
  { name: "T5_remarriage_concurrent", graph: T5_remarriage_concurrent },
  { name: "T6_cross_cousin_diamond", graph: T6_cross_cousin_diamond },
  { name: "T7a_uncle_niece", graph: T7a_uncle_niece },
  { name: "T7b_consecutive_collateral", graph: T7b_consecutive_collateral },
  { name: "T7c_reciprocal_collateral", graph: T7c_reciprocal_collateral },
  { name: "T8_forest_placeholders", graph: T8_forest_placeholders },
  { name: "B180_scale", graph: B180_scale },
] as const;
