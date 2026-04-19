# BenchGreen Orchestrator

A Streamlit MVP for orchestrating molecular biology protocol workflows. Accepts up to three protocols (DNA Extraction, PCR, Bead Cleanup) plus an optional ICS calendar file, and outputs a conflict-free, safety-annotated schedule you can import directly into any calendar app.

---

## Quick Start

```bash
cd benchgreen
pip install -r requirements.txt
streamlit run app.py
```

Then open `http://localhost:8501` in your browser.

---

## Repo Structure

```
benchgreen/
├── app.py                        # Streamlit UI shell
├── requirements.txt
├── README.md
│
├── modules/
│   ├── __init__.py
│   ├── lookup.py                 # CSV table loaders (cached)
│   ├── parser.py                 # Protocol parser interface + mock output
│   ├── normalizer.py             # Term normalisation (raw → canonical)
│   ├── overlap_detector.py       # Equipment conflicts, hazard hotspots, incompatible chemicals
│   ├── recommender.py            # Rule-based recommendation generator
│   ├── ics_parser.py             # ICS calendar parser + free-window finder
│   ├── ics_exporter.py           # Scheduled blocks → .ics file
│   └── scheduler.py              # Greedy first-fit scheduler
│
├── data/
│   ├── reagents.csv              # Raw → canonical reagent names + hazard/EPA data
│   ├── equipment.csv             # Raw → canonical equipment names + shared-resource flag
│   ├── consumables.csv           # Raw → canonical consumable names + waste stream
│   ├── epa_chemicals.csv         # EPA/DSSTox disposal guidance (DTXSID keyed)
│   ├── protocol_steps.csv        # Default step templates per protocol type
│   ├── sample_calendar.ics       # Demo ICS file for testing
│   ├── sample_dna_extraction.txt # Demo protocol text
│   ├── sample_pcr.txt
│   └── sample_bead_cleanup.txt
│
└── tests/
    └── test_pipeline.py          # Smoke tests (13 tests, all passing)
```

---

## Pipeline Overview

```
Upload (.txt / .ics)
        │
        ▼
  parse_protocol()          ← parser.py (mock; LLM stub ready)
        │
        ▼
  normalize_protocol()      ← normalizer.py + lookup tables
        │
        ├──► run_all_detections()   ← overlap_detector.py
        │          │
        │          ▼
        │    generate_recommendations()  ← recommender.py
        │
        ├──► parse_ics()          ← ics_parser.py
        │    find_free_windows()
        │
        ▼
  schedule_protocols()      ← scheduler.py (greedy first-fit)
        │
        ▼
  build_ics()               ← ics_exporter.py
        │
        ▼
  Download  benchgreen_schedule.ics
```

---

## CSV Lookup Tables

| File | Purpose | Key columns |
|------|---------|-------------|
| `reagents.csv` | Reagent normalisation + hazard flags | `raw_name`, `canonical_name`, `hazard_level`, `epa_chemical_id` |
| `equipment.csv` | Equipment normalisation + shared-resource flag | `raw_name`, `canonical_name`, `shared_resource` |
| `consumables.csv` | Consumable normalisation + waste stream | `raw_name`, `canonical_name`, `waste_stream` |
| `epa_chemicals.csv` | EPA/DSSTox disposal guidance | `epa_chemical_id`, `disposal_guidance`, `waste_category`, `regulatory_notes` |
| `protocol_steps.csv` | Default step templates | `protocol_type`, `step_name`, `default_duration_min` |

To extend coverage, add rows to any CSV. The loaders (`lookup.py`) are `lru_cache`-backed so they reload only once per process.

---

## LLM Parser Integration

The parser is fully stubbed. To wire in a real LLM:

1. Open `modules/parser.py`
2. Implement `_llm_parse()` (the TODO block shows the integration points)
3. Set `USE_LLM_PARSER = True`

Everything downstream (normaliser, detector, scheduler, exporter) is unchanged.

---

## Running Tests

```bash
cd benchgreen
python3 -m pytest tests/ -v
```

---

## Sample Files

Upload these from `data/` to demo the app without writing any new files:

- `sample_dna_extraction.txt`
- `sample_pcr.txt`
- `sample_bead_cleanup.txt`
- `sample_calendar.ics`
