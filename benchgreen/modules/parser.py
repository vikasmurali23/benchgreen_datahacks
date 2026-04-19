"""
Protocol parser interface.

Real implementation would call an LLM (e.g. GPT-4) to extract structured
data from free-text protocol documents. For the MVP we provide:
  1. A well-defined ParsedProtocol dataclass (the contract).
  2. A mock_parse() function that returns hard-coded example output.
  3. A parse_protocol() dispatcher that routes to the real or mock parser.

When the LLM integration is ready, replace _llm_parse() body and set
USE_LLM_PARSER = True.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ── Contract types ──────────────────────────────────────────────────────────

@dataclass
class ProtocolStep:
    step_name: str
    duration_min: int
    reagents: list[str] = field(default_factory=list)
    equipment: list[str] = field(default_factory=list)
    consumables: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class ParsedProtocol:
    protocol_type: str           # "dna_extraction" | "pcr" | "bead_cleanup"
    raw_text: str                # original upload text
    steps: list[ProtocolStep] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)  # e.g. {"source": "upload"}


# ── Configuration ────────────────────────────────────────────────────────────

USE_LLM_PARSER = False   # flip to True once LLM integration is wired up


# ── Mock outputs (one per supported protocol type) ──────────────────────────

_MOCK_OUTPUTS: dict[str, list[ProtocolStep]] = {
    "dna_extraction": [
        ProtocolStep("Sample Lysis", 30, ["Lysis Buffer", "Proteinase K"],
                     ["Heat Block"], ["1.5mL Tube", "Pipette Tip"],
                     "Incubate 56 °C for 30 min"),
        ProtocolStep("Binding", 10, ["Binding Buffer"],
                     [], ["Spin Column", "Pipette Tip"]),
        ProtocolStep("Wash 1", 5, ["Wash Buffer"], ["Centrifuge"], ["Spin Column"]),
        ProtocolStep("Wash 2", 5, ["Wash Buffer"], ["Centrifuge"], ["Spin Column"]),
        ProtocolStep("Elution", 10, ["Elution Buffer"],
                     ["Centrifuge"], ["Spin Column", "1.5mL Tube"]),
        ProtocolStep("Quantification", 15, [], ["NanoDrop"], ["Pipette Tip"]),
    ],
    "pcr": [
        ProtocolStep("Master Mix Preparation", 15,
                     ["Taq Polymerase", "dNTPs", "MgCl2", "Nuclease-Free Water"],
                     [], ["PCR Tube", "Pipette Tip"], "Keep on ice"),
        ProtocolStep("Primer Addition", 5, [], [], ["PCR Tube", "Pipette Tip"]),
        ProtocolStep("Template Addition", 5, [], [], ["PCR Tube", "Pipette Tip"]),
        ProtocolStep("Thermocycling", 90, [], ["Thermocycler"], ["PCR Tube"],
                     "35 cycles: 95 °C / 60 °C / 72 °C"),
        ProtocolStep("Gel Verification", 45, [], ["Gel System"], []),
    ],
    "bead_cleanup": [
        ProtocolStep("Bead Addition", 10, ["AMPure XP"],
                     ["Tube Rotator"], ["1.5mL Tube", "Pipette Tip"],
                     "0.8x bead ratio"),
        ProtocolStep("Binding Incubation", 5, ["SPRI Beads"], [], []),
        ProtocolStep("Magnetic Separation", 5, [], ["Magnetic Rack"], []),
        ProtocolStep("Ethanol Wash 1", 5, ["Ethanol"], ["Magnetic Rack"], []),
        ProtocolStep("Ethanol Wash 2", 5, ["Ethanol"], ["Magnetic Rack"], []),
        ProtocolStep("Drying", 10, [], ["Magnetic Rack"], []),
        ProtocolStep("Elution", 10, ["Nuclease-Free Water"],
                     ["Magnetic Rack"], ["1.5mL Tube", "Pipette Tip"]),
        ProtocolStep("Quantification", 15, [], ["NanoDrop"], ["Pipette Tip"]),
    ],
}


# ── Parser functions ─────────────────────────────────────────────────────────

def _mock_parse(protocol_type: str, raw_text: str) -> ParsedProtocol:
    """Return canned steps for the given protocol type."""
    steps = _MOCK_OUTPUTS.get(protocol_type, [])
    return ParsedProtocol(
        protocol_type=protocol_type,
        raw_text=raw_text,
        steps=steps,
        metadata={"source": "mock"},
    )


def _llm_parse(protocol_type: str, raw_text: str) -> ParsedProtocol:
    """
    LLM-backed parser (not yet implemented).

    TODO:
    1. Build a system prompt describing the ParsedProtocol JSON schema.
    2. Send raw_text to the LLM (e.g. OpenAI chat completion).
    3. Deserialise the JSON response into ProtocolStep objects.
    4. Return a ParsedProtocol.
    """
    raise NotImplementedError("LLM parser is not yet wired up. Set USE_LLM_PARSER=False.")


def parse_protocol(protocol_type: str, raw_text: str) -> ParsedProtocol:
    """
    Entry point for protocol parsing.

    Args:
        protocol_type: One of "dna_extraction", "pcr", "bead_cleanup".
        raw_text:      Plain-text content of the uploaded protocol file.

    Returns:
        A ParsedProtocol containing structured steps.
    """
    if USE_LLM_PARSER:
        return _llm_parse(protocol_type, raw_text)
    return _mock_parse(protocol_type, raw_text)
