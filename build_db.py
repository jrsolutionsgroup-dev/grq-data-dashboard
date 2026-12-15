"""
Bouwt een SQLite-database op uit een Excel-bestand.
De app gebruikt dit bij elke upload. Ook los te gebruiken:

    python build_db.py bestand.xlsx uitvoer.db
"""

import datetime as dt
import re
import sys
from pathlib import Path

import pandas as pd

from db import connect, create_table, write_table
from schema import TABLES

# Kolommen die mogen ontbreken (per tabel; zie ook 'optional_columns' in schema.py)
OPTIONAL_COLUMNS = {
    "weighted_connectivity": {"destination"},  # wordt dan afgeleid
    "schiphol_leakage": {"note"},
    "historic_grq": {"flights", "load_factor", "sheet"},
}


def _key(name) -> str:
    """Naam vergelijkbaar maken: kleine letters, zonder spaties en leestekens."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def to_hhmm(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (dt.time, dt.datetime)):
        return value.strftime("%H:%M")
    if isinstance(value, dt.timedelta):
        minutes = int(value.total_seconds() // 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    if isinstance(value, (int, float)) and 0 <= value < 1:  # Excel-tijd als fractie van een dag
        minutes = round(value * 24 * 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    return str(value)[:5]


def clean(table: str, raw: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    raw = raw.dropna(how="all")
    by_key = {_key(c): c for c in raw.columns}
    out, missing = pd.DataFrame(index=range(len(raw))), []
    for excel_name, col, label, kind in TABLES[table]["columns"]:
        src = by_key.get(_key(excel_name)) or by_key.get(_key(label)) or by_key.get(_key(col))
        if src is None:
            if col not in OPTIONAL_COLUMNS.get(table, set()) | TABLES[table].get("optional_columns", set()):
                missing.append(excel_name)
            out[col] = None
            continue
        s = raw[src]
        if kind == "time":
            s = s.map(to_hhmm)
        elif kind in ("int", "real"):
            s = pd.to_numeric(s, errors="coerce")
            if kind == "int":
                s = s.round().astype("Int64")
        else:
            s = s.astype("string").str.strip()
        out[col] = s.values
    return out, missing


def fix_known_issues(table: str, df: pd.DataFrame) -> pd.DataFrame:
    # Kansen boven 100% zijn met een punt als duizendtal ingevoerd (87633 = 87,633).
    if table == "airport_choice":
        for col in ("probability_business", "probability_non_business"):
            mask = df[col] > 100
            df.loc[mask, col] = df.loc[mask, col] / 1000
    return df


def infer_connectivity_destination(wc: pd.DataFrame, proposals: pd.DataFrame) -> pd.DataFrame:
    """
    Weighted Connectivity heeft in het origineel geen bestemmingskolom. Als die leeg is,
    begint bij elke 'AverageDay' een nieuw blok; blok 1 hoort bij voorstel 1, enz.
    """
    if wc["destination"].notna().any() or proposals.empty:
        return wc
    arrivals = proposals["arrival"].dropna().tolist()
    block = (wc["day_outbound"].astype("string").str.lower() == "averageday").fillna(False).astype(int).cumsum() - 1
    wc["destination"] = [arrivals[i] if 0 <= i < len(arrivals) else None for i in block]
    return wc


def build(xlsx, out_path: Path) -> dict:
    """Bouwt de database. Geeft per tabel een verslag terug: rijen en ontbrekende kolommen."""
    sheets = pd.read_excel(xlsx, sheet_name=None)
    sheets_by_key = {_key(name): df for name, df in sheets.items()}
    report, frames = {}, {}
    for table, spec in TABLES.items():
        raw = sheets_by_key.get(_key(spec["sheet"]))
        if raw is None:
            with connect(out_path) as con:
                create_table(con, table)
            report[table] = {"rows": 0, "sheet_found": bool(spec.get("optional")), "missing": []}
            continue
        df, missing = clean(table, raw)
        df = fix_known_issues(table, df)
        if table == "weighted_connectivity" and "proposal_investigation" in frames:
            df = infer_connectivity_destination(df, frames["proposal_investigation"])
        frames[table] = df
        write_table(table, df, out_path)
        report[table] = {"rows": len(df), "sheet_found": True, "missing": missing}
    return report


def build_table(xlsx, out_path: Path, table: str) -> int:
    """Bouwt één tabel opnieuw op uit de Excel (leeg als het tabblad ontbreekt)."""
    sheets = pd.read_excel(xlsx, sheet_name=None)
    raw = {_key(n): df for n, df in sheets.items()}.get(_key(TABLES[table]["sheet"]))
    if raw is None:
        with connect(out_path) as con:
            create_table(con, table)
        return 0
    df, _ = clean(table, raw)
    write_table(table, df, out_path)
    return len(df)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Gebruik: python build_db.py bestand.xlsx uitvoer.db")
    out = Path(sys.argv[2])
    rep = build(Path(sys.argv[1]), out)
    for t, r in rep.items():
        note = "" if r["sheet_found"] else "  (tabblad niet gevonden)"
        if r["missing"]:
            note += f"  ontbrekende kolommen: {', '.join(r['missing'])}"
        print(f"  {t:<24} {r['rows']:>4} rijen{note}")
    print(f"Klaar: {out}")
