"""
Smoke tests for the BenchGreen Orchestrator pipeline.
Run with: cd benchgreen && python -m pytest tests/ -v
"""

import sys
from pathlib import Path

# Ensure benchgreen/ is on the path when running directly
sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.lookup import (
    load_reagents, load_equipment, load_consumables,
    load_epa_chemicals, reagent_lookup, epa_lookup,
)
from modules.parser import parse_protocol
from modules.normalizer import normalize_protocol
from modules.overlap_detector import run_all_detections
from modules.recommender import generate_recommendations
from modules.scheduler import schedule_without_calendar
from modules.ics_exporter import build_ics
from modules.ics_parser import parse_ics, find_free_windows

from datetime import datetime, timezone
from pathlib import Path


DATA_DIR = Path(__file__).parent.parent / "data"


def test_lookup_tables_load():
    assert len(load_reagents()) > 0
    assert len(load_equipment()) > 0
    assert len(load_consumables()) > 0
    assert len(load_epa_chemicals()) > 0


def test_reagent_lookup_hit():
    result = reagent_lookup("ethanol")
    assert result is not None
    assert result["canonical_name"] == "Ethanol"


def test_reagent_lookup_miss():
    result = reagent_lookup("unicorn_reagent_xyz")
    assert result is None


def test_epa_lookup():
    result = epa_lookup("DTXSID8020273")  # Chloroform
    assert result is not None
    assert "Chloroform" in result["canonical_name"]


def test_mock_parser_dna():
    parsed = parse_protocol("dna_extraction", "mock text")
    assert parsed.protocol_type == "dna_extraction"
    assert len(parsed.steps) > 0


def test_mock_parser_pcr():
    parsed = parse_protocol("pcr", "mock text")
    assert len(parsed.steps) > 0


def test_normalizer():
    parsed = parse_protocol("bead_cleanup", "mock")
    norm = normalize_protocol(parsed)
    assert norm.protocol_type == "bead_cleanup"
    assert len(norm.steps) > 0
    # AMPure XP should resolve from the reagents.csv
    all_reagents = [r.canonical_name for s in norm.steps for r in s.reagents]
    assert "AMPure XP" in all_reagents


def test_overlap_detection():
    protocols = [
        normalize_protocol(parse_protocol(t, "mock"))
        for t in ["dna_extraction", "pcr", "bead_cleanup"]
    ]
    warnings = run_all_detections(protocols)
    # NanoDrop is shared; expect at least one equipment conflict
    assert any(w.warning_type == "equipment_conflict" for w in warnings)


def test_recommendations():
    protocols = [
        normalize_protocol(parse_protocol(t, "mock"))
        for t in ["dna_extraction", "pcr"]
    ]
    recs = generate_recommendations(protocols)
    assert len(recs) > 0
    titles = [r.title for r in recs]
    assert any("extraction" in t.lower() or "pcr" in t.lower() for t in titles)


def test_schedule_without_calendar():
    protocols = [
        normalize_protocol(parse_protocol(t, "mock"))
        for t in ["dna_extraction", "pcr"]
    ]
    start = datetime(2026, 4, 20, 8, 0, tzinfo=timezone.utc)
    blocks = schedule_without_calendar(protocols, start)
    assert len(blocks) > 0
    # Blocks should be ordered
    for i in range(1, len(blocks)):
        assert blocks[i].start >= blocks[i - 1].end


def test_ics_export():
    protocols = [normalize_protocol(parse_protocol("pcr", "mock"))]
    start = datetime(2026, 4, 20, 8, 0, tzinfo=timezone.utc)
    blocks = schedule_without_calendar(protocols, start)
    ics_bytes = build_ics(blocks)
    assert b"BEGIN:VCALENDAR" in ics_bytes
    assert b"VEVENT" in ics_bytes


def test_ics_parse_sample():
    sample = DATA_DIR / "sample_calendar.ics"
    events = parse_ics(str(sample))
    assert len(events) == 3
    assert events[0].summary == "Team Meeting"


def test_find_free_windows():
    sample = DATA_DIR / "sample_calendar.ics"
    events = parse_ics(str(sample))
    search_start = datetime(2026, 4, 20, 8, 0, tzinfo=timezone.utc)
    search_end = datetime(2026, 4, 20, 18, 0, tzinfo=timezone.utc)
    windows = find_free_windows(events, search_start, search_end)
    assert len(windows) > 0
    # First window should be from 08:00 to 09:00 (before Team Meeting)
    assert windows[0][0] == search_start
