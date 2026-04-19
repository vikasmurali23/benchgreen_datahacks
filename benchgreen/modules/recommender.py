"""
Recommendation generator.

Consumes OverlapWarning objects plus NormalizedProtocol data and emits
human-readable Recommendation objects that the UI can display as a
prioritised action list.

The recommendation logic is rule-based for the MVP. An LLM layer could
enhance or re-rank these suggestions in a future iteration.
"""

from __future__ import annotations

from dataclasses import dataclass

from .overlap_detector import OverlapWarning, run_all_detections
from .normalizer import NormalizedProtocol


@dataclass
class Recommendation:
    priority: int          # 1 = highest
    category: str          # "scheduling" | "safety" | "waste" | "efficiency"
    title: str
    detail: str
    source_warning: OverlapWarning | None = None


# ── Rule functions ────────────────────────────────────────────────────────────

def _rec_from_equipment_conflict(w: OverlapWarning) -> Recommendation:
    return Recommendation(
        priority=2,
        category="scheduling",
        title=f"Schedule '{w.item_name}' sequentially",
        detail=w.message + (
            " Consider booking the instrument in advance or staggering "
            "protocol start times by the step duration."
        ),
        source_warning=w,
    )


def _rec_from_hazard_hotspot(w: OverlapWarning) -> Recommendation:
    return Recommendation(
        priority=1,
        category="safety",
        title=f"Consolidate '{w.item_name}' waste handling",
        detail=w.message + (
            " Use a single labelled hazardous-waste container per waste stream "
            "and schedule disposal at the end of the combined workflow."
        ),
        source_warning=w,
    )


def _rec_from_incompatible_chemicals(w: OverlapWarning) -> Recommendation:
    return Recommendation(
        priority=1,
        category="safety",
        title=f"Chemical incompatibility: {w.item_name}",
        detail=w.message,
        source_warning=w,
    )


_WARNING_DISPATCH = {
    "equipment_conflict": _rec_from_equipment_conflict,
    "hazard_hotspot": _rec_from_hazard_hotspot,
    "incompatible_chemicals": _rec_from_incompatible_chemicals,
}


# ── Efficiency heuristics (independent of warnings) ──────────────────────────

def _efficiency_recommendations(protocols: list[NormalizedProtocol]) -> list[Recommendation]:
    """
    Simple protocol-agnostic efficiency tips.

    Checks:
    - If both dna_extraction and pcr are present, suggest running cleanup
      immediately after extraction to minimise idle time.
    - If bead_cleanup is present, remind the user to warm beads to room temp
      ahead of time.
    """
    recs: list[Recommendation] = []
    types = {p.protocol_type for p in protocols}

    if "dna_extraction" in types and "pcr" in types:
        recs.append(Recommendation(
            priority=3,
            category="efficiency",
            title="Chain extraction → PCR without pause",
            detail=(
                "DNA extraction output feeds directly into PCR. "
                "Schedule PCR master mix preparation during the extraction "
                "elution step to minimise total elapsed time."
            ),
        ))

    if "bead_cleanup" in types:
        recs.append(Recommendation(
            priority=3,
            category="efficiency",
            title="Pre-warm AMPure XP beads",
            detail=(
                "SPRI beads should equilibrate to room temperature for ≥30 min "
                "before use. Add a pre-warm block at the start of the schedule."
            ),
        ))

    if "dna_extraction" in types and "bead_cleanup" in types:
        recs.append(Recommendation(
            priority=4,
            category="waste",
            title="Batch ethanol waste disposal",
            detail=(
                "Both DNA extraction washes and bead cleanup ethanol washes "
                "produce ethanol waste. Use a single flammable-waste container "
                "and dispose of it once at the end of the workflow."
            ),
        ))

    return recs


# ── Public entry point ────────────────────────────────────────────────────────

def generate_recommendations(
    protocols: list[NormalizedProtocol],
    warnings: list[OverlapWarning] | None = None,
) -> list[Recommendation]:
    """
    Generate a prioritised list of recommendations.

    Args:
        protocols: Normalised protocols from normalize_protocol().
        warnings:  Pre-computed warnings (if None, detections are re-run).

    Returns:
        Sorted list of Recommendation objects (priority ascending).
    """
    if warnings is None:
        warnings = run_all_detections(protocols)

    recs: list[Recommendation] = []

    for w in warnings:
        handler = _WARNING_DISPATCH.get(w.warning_type)
        if handler:
            recs.append(handler(w))

    recs += _efficiency_recommendations(protocols)

    # Sort by priority (1 = most urgent) then category
    recs.sort(key=lambda r: (r.priority, r.category))
    return recs
