"""
Term normalizer.

Maps raw reagent/equipment/consumable names from parsed protocols to their
canonical forms using the CSV lookup tables in benchgreen/data/.

Returns NormalizedItem objects that also carry hazard and waste metadata
pulled from the lookup tables and, where available, from the EPA chemicals
table (epa_chemicals.csv).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .lookup import (
    reagent_lookup,
    equipment_lookup,
    consumable_lookup,
    epa_lookup,
)
from .parser import ParsedProtocol, ProtocolStep


@dataclass
class NormalizedItem:
    raw_name: str
    canonical_name: str
    category: str               # "reagent" | "equipment" | "consumable" | "unknown"
    hazard_level: str = "unknown"
    waste_stream: str = "unknown"
    epa_data: dict = field(default_factory=dict)
    matched: bool = True


@dataclass
class NormalizedStep:
    step_name: str
    duration_min: int
    reagents: list[NormalizedItem] = field(default_factory=list)
    equipment: list[NormalizedItem] = field(default_factory=list)
    consumables: list[NormalizedItem] = field(default_factory=list)
    notes: str = ""


@dataclass
class NormalizedProtocol:
    protocol_type: str
    steps: list[NormalizedStep] = field(default_factory=list)
    unmatched_terms: list[str] = field(default_factory=list)


def _normalize_reagent(raw: str) -> NormalizedItem:
    """Resolve a reagent name to its canonical form and pull EPA data."""
    record = reagent_lookup(raw)
    if record is None:
        return NormalizedItem(raw, raw, "reagent", matched=False)

    epa_info: dict = {}
    epa_id = record.get("epa_chemical_id", "")
    if epa_id and isinstance(epa_id, str) and epa_id.startswith("DTXSID"):
        # epa_chemicals.csv provides disposal guidance for mapped chemicals
        epa_info = epa_lookup(epa_id) or {}

    return NormalizedItem(
        raw_name=raw,
        canonical_name=record["canonical_name"],
        category="reagent",
        hazard_level=record.get("hazard_level", "unknown"),
        waste_stream=epa_info.get("waste_category", "unknown"),
        epa_data=epa_info,
        matched=True,
    )


def _normalize_equipment(raw: str) -> NormalizedItem:
    record = equipment_lookup(raw)
    if record is None:
        return NormalizedItem(raw, raw, "equipment", matched=False)
    return NormalizedItem(
        raw_name=raw,
        canonical_name=record["canonical_name"],
        category="equipment",
        matched=True,
    )


def _normalize_consumable(raw: str) -> NormalizedItem:
    record = consumable_lookup(raw)
    if record is None:
        return NormalizedItem(raw, raw, "consumable", matched=False)
    return NormalizedItem(
        raw_name=raw,
        canonical_name=record["canonical_name"],
        category="consumable",
        waste_stream=record.get("waste_stream", "unknown"),
        matched=True,
    )


def normalize_protocol(parsed: ParsedProtocol) -> NormalizedProtocol:
    """
    Walk every step of a ParsedProtocol and normalize all terms.

    Returns a NormalizedProtocol with canonical names and enriched metadata.
    """
    unmatched: list[str] = []
    norm_steps: list[NormalizedStep] = []

    for step in parsed.steps:
        reagents = [_normalize_reagent(r) for r in step.reagents]
        equipment = [_normalize_equipment(e) for e in step.equipment]
        consumables = [_normalize_consumable(c) for c in step.consumables]

        for item in reagents + equipment + consumables:
            if not item.matched:
                unmatched.append(item.raw_name)

        norm_steps.append(NormalizedStep(
            step_name=step.step_name,
            duration_min=step.duration_min,
            reagents=reagents,
            equipment=equipment,
            consumables=consumables,
            notes=step.notes,
        ))

    return NormalizedProtocol(
        protocol_type=parsed.protocol_type,
        steps=norm_steps,
        unmatched_terms=list(set(unmatched)),
    )
