"""
Historische passagiersdata van Groningen Airport Eelde (GAE), per bestemming en jaar.

Het bronbestand bestaat uit blokken: een titel met de IATA-code ('Malaga (AGP)' of
'Antalya - AYT'), daaronder een kopregel ('Jaar', 'Pax', ...) en per jaar een rij. Blokken zonder
eigen kopregel gebruiken de kopregel van het blok erboven. Maandtabellen worden overgeslagen.

Alleen bestemmingen uit Proposal Investigation worden meegenomen.

Los te gebruiken om test.xlsx aan te vullen met een tabblad 'Historic GRQ':
    python historic.py test.xlsx historisch.xlsx uitvoer.xlsx
"""

import re
import sys

import pandas as pd

from leakage import norm

SHEET_NAME = "Historic GRQ"
COLUMNS = ["Destination", "Year", "Name", "Pax incl. transit", "Pax ex transit", "Transit", "Flights",
           "Load factor", "Sheet"]
TITLE_RE = re.compile(r"\(([A-Z]{3})\)|-\s*\(?([A-Z]{3})\)?\s*$")

FIELDS = {  # kolom in COLUMNS -> mogelijke kopnamen in het bronbestand
    "Pax incl. transit": ["Pax incl. transit", "Pax"],
    "Pax ex transit": ["Pax ex transit"],
    "Transit": ["Transit"],
    "Flights": ["Vluchten", "Flights"],
    "Load factor": ["Load Factor", "SLF (c)"],
}


def _code(title) -> str | None:
    if not isinstance(title, str):
        return None
    m = TITLE_RE.search(title.strip())
    return (m.group(1) or m.group(2)) if m else None


def _year(v) -> int | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and float(v).is_integer() and 1950 <= v <= 2100:
        return int(v)
    return None


def _cell(rows, r, c):
    return rows[r][c] if 0 <= r < len(rows) and 0 <= c < len(rows[r]) else None


def _header(rows, r, c) -> dict:
    """Kopregel vanaf kolom c: naam -> kolomindex (tot de eerste lege cel)."""
    out, j = {}, c
    while _cell(rows, r, j) not in (None, ""):
        out[norm(_cell(rows, r, j))] = j
        j += 1
    return out


def parse_workbook(source) -> pd.DataFrame:
    import openpyxl
    wb = openpyxl.load_workbook(source, data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        headers = []  # (rij, kolom) van alle 'Jaar'-kopregels
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                if isinstance(v, str) and norm(v) == "jaar":
                    headers.append((r, c))
        for r, row in enumerate(rows):
            for c, title in enumerate(row):
                code = _code(title)
                if not code:
                    continue
                # Kopregel direct eronder (zelfde kolom of één naar links), anders de laatste erboven
                if norm(_cell(rows, r + 1, c)) == "jaar":
                    hr, hc = r + 1, c
                elif norm(_cell(rows, r + 1, c - 1)) == "jaar":
                    hr, hc = r + 1, c - 1
                else:
                    above = [h for h in headers if h[0] < r and h[1] in (c, c - 1)]
                    if not above:
                        continue
                    hr, hc = max(above)
                    hr_start = r + 1
                head = _header(rows, hr, hc)
                start = hr + 1 if hr == r + 1 else r + 1
                i = start
                while i < len(rows):
                    v = _cell(rows, i, hc)
                    if v is None or v == "":
                        i += 1
                        if all(_cell(rows, k, hc) in (None, "") for k in range(i, min(i + 3, len(rows)))):
                            break
                        continue
                    y = _year(v)
                    if y is None:  # volgende titel, kopregel, totaal of maanddatum
                        break
                    rec = {"Destination": code, "Year": y, "Name": str(title).strip(), "Sheet": ws.title}
                    for field, names in FIELDS.items():
                        col = next((head[norm(n)] for n in names if norm(n) in head), None)
                        val = _cell(rows, i, col) if col is not None else None
                        rec[field] = float(val) if isinstance(val, (int, float)) and not isinstance(val, bool) else None
                    if any(rec[f] is not None for f in FIELDS):
                        out.append(rec)
                    i += 1
    df = pd.DataFrame(out, columns=COLUMNS)
    return df.drop_duplicates(subset=["Destination", "Year", "Name"])


def extract_for_proposals(raw: pd.DataFrame, proposals: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    codes = proposals["arrival"].dropna().astype(str).str.strip().str.upper().unique()
    df = raw[raw["Destination"].isin(codes)].sort_values(["Destination", "Year"]).reset_index(drop=True)
    report = {c: sorted(df.loc[df["Destination"] == c, "Year"].astype(int).tolist()) for c in codes}
    return df, report


def to_db_frame(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={"Destination": "destination", "Year": "year", "Name": "name",
                              "Pax incl. transit": "pax", "Pax ex transit": "pax_ex_transit",
                              "Transit": "transit", "Flights": "flights", "Load factor": "load_factor",
                              "Sheet": "sheet"})


def add_sheet_to_test(test_xlsx, hist_xlsx, out_xlsx) -> dict:
    import openpyxl
    from build_db import clean
    sheets = {norm(k): v for k, v in pd.read_excel(test_xlsx, sheet_name=None).items()}
    proposals, _ = clean("proposal_investigation", sheets[norm("Proposal Investigation")])
    df, report = extract_for_proposals(parse_workbook(hist_xlsx), proposals)
    wb = openpyxl.load_workbook(test_xlsx)
    if SHEET_NAME in wb.sheetnames:
        del wb[SHEET_NAME]
    ws = wb.create_sheet(SHEET_NAME)
    ws.append(COLUMNS)
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
    wb.save(out_xlsx)
    return report


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Gebruik: python historic.py test.xlsx historisch.xlsx uitvoer.xlsx")
    for code, years in add_sheet_to_test(*sys.argv[1:]).items():
        print(f"  {code}: {years if years else 'geen historische data'}")
