"""
Lookup table loader.

CSV files live in benchgreen/data/:
  - reagents.csv        -> reagent canonical names, hazard levels, EPA IDs
  - equipment.csv       -> equipment canonical names, shared-resource flag
  - consumables.csv     -> consumable canonical names, waste stream
  - epa_chemicals.csv   -> EPA/DSSTox hazard and disposal data keyed by DTXSID
  - protocol_steps.csv  -> default step templates per protocol type
"""

from __future__ import annotations

import functools
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent.parent / "data"


@functools.lru_cache(maxsize=None)
def load_reagents() -> pd.DataFrame:
    """Load reagents.csv. raw_name is lowercased for fuzzy matching."""
    df = pd.read_csv(DATA_DIR / "reagents.csv")
    df["raw_name"] = df["raw_name"].str.lower().str.strip()
    return df


@functools.lru_cache(maxsize=None)
def load_equipment() -> pd.DataFrame:
    """Load equipment.csv."""
    df = pd.read_csv(DATA_DIR / "equipment.csv")
    df["raw_name"] = df["raw_name"].str.lower().str.strip()
    return df


@functools.lru_cache(maxsize=None)
def load_consumables() -> pd.DataFrame:
    """Load consumables.csv."""
    df = pd.read_csv(DATA_DIR / "consumables.csv")
    df["raw_name"] = df["raw_name"].str.lower().str.strip()
    return df


@functools.lru_cache(maxsize=None)
def load_epa_chemicals() -> pd.DataFrame:
    """Load epa_chemicals.csv. Keyed by epa_chemical_id (DTXSID)."""
    return pd.read_csv(DATA_DIR / "epa_chemicals.csv")


@functools.lru_cache(maxsize=None)
def load_protocol_steps() -> pd.DataFrame:
    """Load protocol_steps.csv with default step templates."""
    return pd.read_csv(DATA_DIR / "protocol_steps.csv")


def reagent_lookup(raw: str) -> dict | None:
    """Return the first matching reagent row as a dict, or None."""
    key = raw.lower().strip()
    df = load_reagents()
    match = df[df["raw_name"] == key]
    if match.empty:
        return None
    return match.iloc[0].to_dict()


def equipment_lookup(raw: str) -> dict | None:
    """Return the first matching equipment row as a dict, or None."""
    key = raw.lower().strip()
    df = load_equipment()
    match = df[df["raw_name"] == key]
    if match.empty:
        return None
    return match.iloc[0].to_dict()


def consumable_lookup(raw: str) -> dict | None:
    """Return the first matching consumable row as a dict, or None."""
    key = raw.lower().strip()
    df = load_consumables()
    match = df[df["raw_name"] == key]
    if match.empty:
        return None
    return match.iloc[0].to_dict()


def epa_lookup(epa_id: str) -> dict | None:
    """Return EPA chemical record by DTXSID, or None."""
    df = load_epa_chemicals()
    match = df[df["epa_chemical_id"] == epa_id]
    if match.empty:
        return None
    return match.iloc[0].to_dict()
