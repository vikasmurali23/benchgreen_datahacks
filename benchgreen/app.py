"""
BenchGreen Orchestrator — Streamlit MVP

Run with:
    cd benchgreen && streamlit run app.py
"""

from __future__ import annotations

import io
from datetime import datetime, timezone, timedelta

import pandas as pd
import streamlit as st

from modules.parser import parse_protocol, ParsedProtocol
from modules.normalizer import normalize_protocol, NormalizedProtocol
from modules.overlap_detector import run_all_detections, OverlapWarning
from modules.recommender import generate_recommendations, Recommendation
from modules.ics_parser import parse_ics, CalendarEvent
from modules.scheduler import schedule_protocols, schedule_without_calendar, ScheduledBlock
from modules.ics_exporter import build_ics
from modules.lookup import load_reagents, load_equipment, load_consumables, load_epa_chemicals


# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="BenchGreen Orchestrator",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ── Sidebar: Upload Panel ─────────────────────────────────────────────────────

with st.sidebar:
    st.title("🧬 BenchGreen")
    st.caption("Molecular Biology Protocol Orchestrator")
    st.divider()

    st.subheader("📄 Upload Protocols")
    st.caption("Plain-text (.txt) or Markdown (.md) protocol files.")

    uploaded_dna = st.file_uploader(
        "DNA Extraction protocol", type=["txt", "md"], key="dna"
    )
    uploaded_pcr = st.file_uploader(
        "PCR protocol", type=["txt", "md"], key="pcr"
    )
    uploaded_bead = st.file_uploader(
        "Bead Cleanup protocol", type=["txt", "md"], key="bead"
    )

    st.divider()
    st.subheader("📅 Upload Calendar (optional)")
    uploaded_ics = st.file_uploader(
        "Existing schedule (.ics)", type=["ics"], key="ics"
    )

    st.divider()
    st.subheader("⏱ Scheduling Window")
    sched_start = st.date_input("Start date", value=datetime.now().date())
    sched_days = st.number_input("Search window (days)", min_value=1, max_value=14, value=3)

    run_btn = st.button("▶  Run Orchestrator", type="primary", use_container_width=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

PROTOCOL_MAP = {
    "dna_extraction": uploaded_dna,
    "pcr": uploaded_pcr,
    "bead_cleanup": uploaded_bead,
}

SEVERITY_ICON = {"high": "🔴", "medium": "🟡", "low": "🟢"}
CATEGORY_ICON = {"safety": "⚠️", "scheduling": "📅", "waste": "♻️", "efficiency": "⚡"}


def _read_text(uploaded) -> str:
    return uploaded.read().decode("utf-8", errors="ignore")


# ── Main area ─────────────────────────────────────────────────────────────────

st.title("BenchGreen Orchestrator")
st.markdown(
    "Upload up to three molecular biology protocols and an optional calendar file. "
    "The orchestrator parses, normalises, checks for conflicts, and generates a "
    "suggested ICS schedule."
)

if not run_btn:
    # Landing state
    col1, col2, col3 = st.columns(3)
    with col1:
        st.info("**Step 1** — Upload protocols in the sidebar", icon="📄")
    with col2:
        st.info("**Step 2** — Optionally upload your .ics calendar", icon="📅")
    with col3:
        st.info("**Step 3** — Click **Run Orchestrator**", icon="▶")
    st.stop()


# ── Run pipeline ──────────────────────────────────────────────────────────────

parsed_protocols: list[ParsedProtocol] = []
for proto_type, upload in PROTOCOL_MAP.items():
    if upload is not None:
        raw_text = _read_text(upload)
        parsed_protocols.append(parse_protocol(proto_type, raw_text))

# If nothing uploaded, use all three mock protocols so the demo always works
if not parsed_protocols:
    st.warning(
        "No protocol files uploaded — using mock protocol data for demonstration.",
        icon="ℹ️",
    )
    for proto_type in ["dna_extraction", "pcr", "bead_cleanup"]:
        parsed_protocols.append(parse_protocol(proto_type, f"[mock {proto_type}]"))

# Normalise
norm_protocols: list[NormalizedProtocol] = [
    normalize_protocol(p) for p in parsed_protocols
]

# Detect
warnings: list[OverlapWarning] = run_all_detections(norm_protocols)

# Recommend
recommendations: list[Recommendation] = generate_recommendations(norm_protocols, warnings)

# Calendar
calendar_events: list[CalendarEvent] = []
if uploaded_ics is not None:
    try:
        calendar_events = parse_ics(uploaded_ics)
    except Exception as exc:
        st.error(f"Failed to parse ICS file: {exc}")

# Schedule
search_start = datetime(
    sched_start.year, sched_start.month, sched_start.day, 8, 0, tzinfo=timezone.utc
)
search_end = search_start + timedelta(days=int(sched_days))

if calendar_events:
    blocks: list[ScheduledBlock] = schedule_protocols(
        norm_protocols, calendar_events, search_start, search_end
    )
else:
    blocks = schedule_without_calendar(norm_protocols, search_start)


# ── Results tabs ──────────────────────────────────────────────────────────────

tab_overview, tab_warnings, tab_recs, tab_schedule, tab_lookup = st.tabs([
    "📋 Protocol Overview",
    "⚠️ Warnings",
    "💡 Recommendations",
    "📅 Schedule",
    "🔬 Lookup Tables",
])


# ── Tab 1: Protocol Overview ──────────────────────────────────────────────────

with tab_overview:
    st.subheader("Parsed & Normalised Protocols")

    for norm in norm_protocols:
        label = norm.protocol_type.replace("_", " ").title()
        with st.expander(f"**{label}** — {len(norm.steps)} steps", expanded=True):
            rows = []
            for step in norm.steps:
                rows.append({
                    "Step": step.step_name,
                    "Duration (min)": step.duration_min,
                    "Reagents": ", ".join(r.canonical_name for r in step.reagents),
                    "Equipment": ", ".join(e.canonical_name for e in step.equipment),
                    "Consumables": ", ".join(c.canonical_name for c in step.consumables),
                    "Notes": step.notes,
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            if norm.unmatched_terms:
                st.caption(
                    f"⚠ Unmatched terms (not found in lookup tables): "
                    f"{', '.join(norm.unmatched_terms)}"
                )

    # Hazard summary table
    st.subheader("Reagent Hazard Summary")
    hazard_rows = []
    seen = set()
    for norm in norm_protocols:
        for step in norm.steps:
            for r in step.reagents:
                if r.canonical_name not in seen:
                    seen.add(r.canonical_name)
                    row = {
                        "Canonical Name": r.canonical_name,
                        "Hazard": r.hazard_level,
                        "Waste Stream": r.waste_stream,
                    }
                    epa = r.epa_data
                    if epa:
                        row["EPA Disposal"] = epa.get("disposal_guidance", "—")
                        row["Regulatory"] = epa.get("regulatory_notes", "—")
                    hazard_rows.append(row)

    if hazard_rows:
        df_hazard = pd.DataFrame(hazard_rows).fillna("—")

        def _highlight_hazard(val):
            if val == "high":
                return "background-color: #ffcccc"
            if val == "medium":
                return "background-color: #fff3cc"
            return ""

        st.dataframe(
            df_hazard.style.applymap(_highlight_hazard, subset=["Hazard"]),
            use_container_width=True,
            hide_index=True,
        )


# ── Tab 2: Warnings ───────────────────────────────────────────────────────────

with tab_warnings:
    st.subheader(f"Detected Issues ({len(warnings)} total)")

    if not warnings:
        st.success("No conflicts or hazards detected across the selected protocols.")
    else:
        for w in sorted(warnings, key=lambda x: x.severity):
            icon = SEVERITY_ICON.get(w.severity, "⚪")
            sev_label = w.severity.upper()
            with st.container(border=True):
                st.markdown(f"{icon} **[{sev_label}]** `{w.warning_type}` — **{w.item_name}**")
                st.write(w.message)
                cols = st.columns(2)
                cols[0].caption(f"Protocols: {', '.join(w.protocols_involved)}")
                if w.steps_involved:
                    cols[1].caption(f"Steps: {', '.join(w.steps_involved)}")


# ── Tab 3: Recommendations ────────────────────────────────────────────────────

with tab_recs:
    st.subheader(f"Recommendations ({len(recommendations)} total)")

    if not recommendations:
        st.info("No recommendations generated.")
    else:
        for i, rec in enumerate(recommendations, 1):
            cat_icon = CATEGORY_ICON.get(rec.category, "📌")
            with st.container(border=True):
                st.markdown(f"**#{i} {cat_icon} {rec.title}**")
                st.write(rec.detail)
                st.caption(f"Category: {rec.category}  |  Priority: {rec.priority}")


# ── Tab 4: Schedule ───────────────────────────────────────────────────────────

with tab_schedule:
    st.subheader(f"Suggested Schedule ({len(blocks)} blocks)")

    if calendar_events:
        st.caption(f"Fitted into free windows from existing calendar ({len(calendar_events)} events loaded).")
    else:
        st.caption("No calendar uploaded — steps scheduled back-to-back.")

    sched_rows = []
    for b in blocks:
        row = {
            "Protocol": b.protocol_type.replace("_", " ").title(),
            "Step": b.step_name,
            "Start (UTC)": b.start.strftime("%Y-%m-%d %H:%M"),
            "End (UTC)": b.end.strftime("%Y-%m-%d %H:%M"),
            "Duration (min)": b.duration_min,
            "Equipment": ", ".join(b.equipment),
            "Reagents": ", ".join(b.reagents),
        }
        if b.warnings:
            row["⚠"] = " ".join(b.warnings)
        sched_rows.append(row)

    st.dataframe(pd.DataFrame(sched_rows), use_container_width=True, hide_index=True)

    # ICS download
    ics_bytes = build_ics(blocks)
    st.download_button(
        label="⬇ Download Schedule as .ics",
        data=ics_bytes,
        file_name="benchgreen_schedule.ics",
        mime="text/calendar",
        type="primary",
    )


# ── Tab 5: Lookup Tables ──────────────────────────────────────────────────────

with tab_lookup:
    st.subheader("Reference Data (CSV Lookup Tables)")
    st.caption(
        "These tables live in `benchgreen/data/` and drive normalisation, "
        "hazard detection, and EPA chemical lookups."
    )

    lk_tab1, lk_tab2, lk_tab3, lk_tab4 = st.tabs(
        ["Reagents", "Equipment", "Consumables", "EPA Chemicals"]
    )

    with lk_tab1:
        # reagents.csv
        st.dataframe(load_reagents(), use_container_width=True, hide_index=True)
    with lk_tab2:
        # equipment.csv
        st.dataframe(load_equipment(), use_container_width=True, hide_index=True)
    with lk_tab3:
        # consumables.csv
        st.dataframe(load_consumables(), use_container_width=True, hide_index=True)
    with lk_tab4:
        # epa_chemicals.csv
        st.dataframe(load_epa_chemicals(), use_container_width=True, hide_index=True)
