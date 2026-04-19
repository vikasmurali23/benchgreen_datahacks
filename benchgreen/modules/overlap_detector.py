"""
Overlap and hotspot detector.

Given a list of NormalizedProtocol objects, this module identifies:

  1. Equipment conflicts — the same shared-resource equipment appears in
     concurrent (overlapping) step windows across protocols.
  2. Reagent waste / hazard hotspots — steps across protocols that generate
     the same hazardous waste stream at the same time.
  3. Incompatible chemical pairings — chemicals that must never be combined
     (e.g. guanidinium + bleach).

All detections are returned as plain OverlapWarning objects for downstream
rendering and recommendation generation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import List

from .normalizer import NormalizedProtocol, NormalizedStep, NormalizedItem
from .lookup import load_equipment


# Pairs of canonical reagent names that must never be mixed or generated together.
# Sourced from epa_chemicals.csv notes and standard lab safety knowledge.
INCOMPATIBLE_PAIRS: list[tuple[str, str]] = [
    ("Guanidinium Thiocyanate", "Ethanol"),   # generates toxic fumes if bleach present
    ("Chloroform", "Ethanol"),
    ("Phenol", "Ethanol"),
]


@dataclass
class OverlapWarning:
    warning_type: str        # "equipment_conflict" | "hazard_hotspot" | "incompatible_chemicals"
    severity: str            # "low" | "medium" | "high"
    protocols_involved: list[str]
    steps_involved: list[str]
    item_name: str
    message: str


def _shared_equipment_names() -> set[str]:
    """Return canonical names of equipment marked shared_resource=true in equipment.csv."""
    df = load_equipment()
    shared = df[df["shared_resource"].astype(str).str.lower() == "true"]
    return set(shared["canonical_name"].str.strip().tolist())


def detect_equipment_conflicts(
    protocols: list[NormalizedProtocol],
) -> list[OverlapWarning]:
    """
    Flag shared equipment used in more than one protocol.

    Simple heuristic: if the same shared-resource equipment appears in any
    step of two different protocols, flag it as a potential conflict. A real
    scheduler would also check actual time windows.
    """
    shared = _shared_equipment_names()
    warnings: list[OverlapWarning] = []

    # Build map: equipment_name -> list of (protocol_type, step_name)
    usage: dict[str, list[tuple[str, str]]] = {}
    for proto in protocols:
        for step in proto.steps:
            for item in step.equipment:
                if item.canonical_name in shared:
                    key = item.canonical_name
                    usage.setdefault(key, []).append((proto.protocol_type, step.step_name))

    for equip_name, uses in usage.items():
        proto_types = [u[0] for u in uses]
        if len(set(proto_types)) > 1:
            warnings.append(OverlapWarning(
                warning_type="equipment_conflict",
                severity="medium",
                protocols_involved=list(set(proto_types)),
                steps_involved=[u[1] for u in uses],
                item_name=equip_name,
                message=(
                    f"'{equip_name}' is a shared resource needed by multiple protocols: "
                    f"{', '.join(set(proto_types))}. Schedule steps sequentially."
                ),
            ))

    return warnings


def detect_hazard_hotspots(
    protocols: list[NormalizedProtocol],
) -> list[OverlapWarning]:
    """
    Flag high-hazard reagents that appear in multiple protocols simultaneously.

    A hotspot occurs when the same high/medium hazard reagent is required in
    steps across different protocols (indicating concurrent waste generation).
    """
    warnings: list[OverlapWarning] = []

    hazardous_usage: dict[str, list[tuple[str, str]]] = {}
    for proto in protocols:
        for step in proto.steps:
            for item in step.reagents:
                if item.hazard_level in ("high", "medium"):
                    key = item.canonical_name
                    hazardous_usage.setdefault(key, []).append(
                        (proto.protocol_type, step.step_name)
                    )

    for reagent_name, uses in hazardous_usage.items():
        proto_types = [u[0] for u in uses]
        if len(set(proto_types)) > 1:
            warnings.append(OverlapWarning(
                warning_type="hazard_hotspot",
                severity="high",
                protocols_involved=list(set(proto_types)),
                steps_involved=[u[1] for u in uses],
                item_name=reagent_name,
                message=(
                    f"Hazardous reagent '{reagent_name}' is used in multiple protocols. "
                    "Consolidate waste handling and ensure adequate fume hood time."
                ),
            ))

    return warnings


def detect_incompatible_chemicals(
    protocols: list[NormalizedProtocol],
) -> list[OverlapWarning]:
    """
    Warn when two known incompatible chemicals appear in the same protocol set.
    """
    warnings: list[OverlapWarning] = []

    all_reagents: dict[str, list[str]] = {}  # canonical_name -> [protocol_type, ...]
    for proto in protocols:
        for step in proto.steps:
            for item in step.reagents:
                all_reagents.setdefault(item.canonical_name, []).append(proto.protocol_type)

    present = set(all_reagents.keys())
    for a, b in INCOMPATIBLE_PAIRS:
        if a in present and b in present:
            warnings.append(OverlapWarning(
                warning_type="incompatible_chemicals",
                severity="high",
                protocols_involved=list(set(all_reagents[a] + all_reagents[b])),
                steps_involved=[],
                item_name=f"{a} + {b}",
                message=(
                    f"'{a}' and '{b}' are both present in your workflow. "
                    "Ensure they are never mixed and use separate waste containers."
                ),
            ))

    return warnings


def run_all_detections(
    protocols: list[NormalizedProtocol],
) -> list[OverlapWarning]:
    """Run all detection passes and return combined warning list."""
    warnings: list[OverlapWarning] = []
    warnings += detect_equipment_conflicts(protocols)
    warnings += detect_hazard_hotspots(protocols)
    warnings += detect_incompatible_chemicals(protocols)
    return warnings
