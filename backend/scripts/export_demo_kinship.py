from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from familytree.graph_engine import validate_graph  # noqa: E402
from familytree.kinship import (  # noqa: E402
    format_kinship_path,
    format_kinship_path_summaries,
    solve_kinship_paths,
    solve_primary_paths_from_ego,
)
from familytree.models import FamilyGraph, LanguagePack  # noqa: E402

_PACKS: tuple[LanguagePack, ...] = ("en-generic", "ta-IN")
_PRESET_IDS: tuple[str, ...] = ("simple", "tamil")

LabelTuple = tuple[str, str | None, str | None, str, int, int, bool, bool]


def build_demo_kinship_payload(presets_path: Path) -> dict[str, Any]:
    raw_presets = json.loads(presets_path.read_text(encoding="utf-8"))
    if not isinstance(raw_presets, dict):
        raise ValueError(f"Expected JSON object in {presets_path}")

    labels: list[list[Any]] = []
    label_to_idx: dict[LabelTuple, int] = {}

    def _intern_label(entry: LabelTuple) -> int:
        idx = label_to_idx.get(entry)
        if idx is None:
            idx = len(labels)
            label_to_idx[entry] = idx
            labels.append(list(entry))
        return idx

    presets_out: dict[str, Any] = {}
    for preset_id in _PRESET_IDS:
        if preset_id not in raw_presets:
            raise ValueError(f"Missing preset '{preset_id}' in {presets_path}")
        graph = FamilyGraph.model_validate(raw_presets[preset_id])
        validate_graph(graph)

        sorted_people = sorted(graph.people, key=lambda person: str(person.id))
        pack_out: dict[str, Any] = {}
        for pack in _PACKS:
            ego_out: dict[str, dict[str, list[int]]] = {}
            for ego in sorted_people:
                primary_paths = solve_primary_paths_from_ego(graph, ego.id)
                target_out: dict[str, list[int]] = {}
                for target in sorted_people:
                    if target.id == ego.id:
                        continue
                    paths = solve_kinship_paths(graph, ego.id, target.id)
                    if not paths:
                        if target.id in primary_paths:
                            raise AssertionError(
                                f"Solver parity mismatch ({preset_id}): primary_paths has "
                                f"{target.id} for {ego.id} but solve_kinship_paths returned empty"
                            )
                        continue

                    if target.id not in primary_paths or primary_paths[target.id] != paths[0]:
                        raise AssertionError(
                            f"Solver parity mismatch ({preset_id}): batch primary != pairwise[0] "
                            f"for {ego.id} -> {target.id}"
                        )

                    summaries = format_kinship_path_summaries(paths, pack=pack)
                    from_resolved = format_kinship_path(primary_paths[target.id], pack=pack)
                    if (
                        summaries[0].primaryLabel != from_resolved.primaryLabel
                        or summaries[0].englishGloss != from_resolved.englishGloss
                    ):
                        raise AssertionError(
                            f"Formatter parity mismatch ({preset_id}/{pack}) "
                            f"for {ego.id} -> {target.id}"
                        )

                    indices = [
                        _intern_label(
                            (
                                summary.primaryLabel,
                                summary.romanized,
                                summary.tamilScript,
                                summary.englishGloss,
                                summary.hopCount,
                                summary.affinalHopCount,
                                summary.isConsanguineal,
                                summary.fallbackApplied,
                            )
                        )
                        for summary in summaries
                    ]
                    target_out[str(target.id)] = indices
                ego_out[str(ego.id)] = target_out
            pack_out[pack] = ego_out
        presets_out[preset_id] = pack_out

    return {
        "schemaVersion": 1,
        "labels": labels,
        "presets": presets_out,
    }


def serialize_demo_kinship(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def export_demo_kinship(presets_path: Path, output_path: Path) -> None:
    payload = build_demo_kinship_payload(presets_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(serialize_demo_kinship(payload), encoding="utf-8")


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    demo_dir = repo_root / "frontend" / "src" / "demo"
    export_demo_kinship(demo_dir / "presets.json", demo_dir / "kinship.json")


if __name__ == "__main__":
    main()
