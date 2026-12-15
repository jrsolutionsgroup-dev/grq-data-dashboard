"""
Schiphol-leakage: passagiers uit de catchment van Groningen Airport die via Schiphol vliegen
(Schiphol Continu Onderzoek, 'True OD', Europese bestemmingen; alleen voor intern gebruik).

- De bestemming komt uit de eerste kolom ('Airport of destination') van elk tabblad 'GRQ <jaar>'.
- Alleen bestemmingen uit Proposal Investigation worden meegenomen.
- Per bestemming en jaar: Total, Business en Leisure (one-way), letterlijk uit het bestand.
  2019/2022: Business = NL Business + non-NL Business, Leisure = NL Leisure + non-NL Leisure.
  2023: kolommen Total, Business, Leisure. 2024/2025: Total (OW), Business (ow), Leisure (ow).
- Ligt de bestemming in een stad met meerdere luchthavens (bijv. London), dan wordt standaard
  alleen de losse luchthaven gebruikt. Daarnaast wordt een rij 'stadsgebied' bewaard
  (bijv. 'LON-All airports'), die je in de app kunt aanzetten. Heeft een jaar geen rij voor het
  stadsgebied, dan is die berekend als som van de luchthavens in die stad.

Los te gebruiken om test.xlsx aan te vullen met een tabblad 'Schiphol Leakage':
    python leakage.py test.xlsx leakage.xlsx uitvoer.xlsx
"""

import re
import sys
import unicodedata

import pandas as pd


SHEET_NAME = "Schiphol Leakage"
COLUMNS = ["Destination", "Year", "Airport of destination", "Type", "Total (OW)", "Business (OW)",
           "Leisure (OW)", "Note"]
TYPE_AIRPORT, TYPE_AREA = "luchthaven", "stadsgebied"

# Stadsgebied-codes (bijv. 'LON-All airports') en luchthavennamen/-steden komen uit de Excel:
# tabbladen 'Metro Areas' en 'Airports'. De module bevat zelf geen referentiedata.


def norm(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _num(v) -> float:
    if v is None or (isinstance(v, str) and v.strip() in ("", "-")):
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _find(headers: list, *names) -> int | None:
    keys = [norm(h) for h in headers]
    for n in names:
        if norm(n) in keys:
            return keys.index(norm(n))
    return None


def parse_workbook(source) -> pd.DataFrame:
    """Alle rijen van alle 'GRQ <jaar>'-tabbladen, met berekende waarden."""
    import openpyxl
    wb = openpyxl.load_workbook(source, data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        m = re.search(r"(19|20)\d{2}", ws.title)
        if not m:
            continue
        year = int(m.group(0))
        rows = list(ws.iter_rows(values_only=True))
        if not rows or norm(rows[0][0]) != norm("Airport of destination"):
            continue
        h = list(rows[0])
        i_total = _find(h, "Total (OW)", "Total")
        i_bus = _find(h, "Business (ow)", "Business")
        i_lei = _find(h, "Leisure (ow)", "Leisure")
        parts_bus = [_find(h, "Residence NL Business", "NL Business (ow"),
                     _find(h, "Residence non-NL Business", "non-NL Business (ow)")]
        parts_lei = [_find(h, "Residence NL Leisure", "NL Leisure (ow)"),
                     _find(h, "Residence non-NL Leisure", "non-NL Leisure (ow)")]
        for r in rows[1:]:
            dest = r[0]
            if dest is None or norm(dest) in ("", "total"):
                continue
            get = lambda i: r[i] if i is not None and i < len(r) else None
            total = _num(get(i_total))
            if i_bus is not None:
                bus = _num(get(i_bus))
            else:
                bus = sum(_num(get(i)) for i in parts_bus if i is not None)
            if i_lei is not None:
                lei = _num(get(i_lei))
            else:
                lei = sum(_num(get(i)) for i in parts_lei if i is not None)
            out.append({"year": year, "dest": str(dest).strip(), "total": total, "business": bus,
                        "leisure": lei})
    return pd.DataFrame(out, columns=["year", "dest", "total", "business", "leisure"])


def _split(dest: str, metros: dict | None = None) -> dict:
    """'AGP-Malaga' -> code AGP; 'London/Heathrow' -> stad London, luchthaven Heathrow."""
    m = re.match(r"^([A-Z]{3})\s*-\s*(.*)$", dest)
    if m:
        code, rest = m.group(1), m.group(2)
        area = "all airports" in rest.lower()
        return {"code": code, "city": (metros or {}).get(code, rest) if area else rest,
                "airport": "", "area": area}
    city, _, airport = dest.partition("/")
    area = "all airports" in airport.lower()
    return {"code": None, "city": city.strip(), "airport": "" if area else airport.strip(), "area": area}


def _meta_lookup(airports: pd.DataFrame | None):
    """Naam en stad per IATA-code uit het tabblad Airports."""
    table = {}
    if airports is not None and len(airports):
        for _, r in airports.iterrows():
            code = str(r.get("iata") or "").strip().upper()
            if code:
                table[code] = {"municipality": r.get("city") if isinstance(r.get("city"), str) else "",
                               "name": r.get("name") if isinstance(r.get("name"), str) else ""}
    return lambda code: table.get(code, {"municipality": "", "name": ""})


def metros_dict(metro_areas: pd.DataFrame | None) -> dict:
    if metro_areas is None or not len(metro_areas):
        return {}
    return {str(r["code"]).strip().upper(): str(r["city"]).strip()
            for _, r in metro_areas.dropna(subset=["code", "city"]).iterrows()}


def _same_city(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    return a == b or (len(min(a, b, key=len)) >= 4 and (a.startswith(b) or b.startswith(a)))


def _matches_airport(row: dict, code: str, city: str, meta: dict) -> bool:
    if row["area"]:
        return False
    if row["code"]:
        return row["code"] == code
    if not (_same_city(row["city"], meta["municipality"]) or _same_city(row["city"], city)):
        return False
    if not row["airport"]:
        return True
    name = norm(meta["name"])
    tokens = [norm(t) for t in re.split(r"[\s/,'()-]+", row["airport"]) if len(norm(t)) >= 3]
    return any(t in name for t in tokens) if name else True


def _row_city(row: dict, meta_of) -> str:
    if row["code"] and not row["area"]:
        return meta_of(row["code"])["municipality"] or row["city"]
    return row["city"]


def extract_for_proposals(raw: pd.DataFrame, proposals: pd.DataFrame, airports: pd.DataFrame | None = None,
                          metro_areas: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Rijen voor de bestemmingen uit Proposal Investigation. Geeft ook een verslag per bestemming.
    Naam/stad van luchthavens komt uit 'Airports', stadsgebied-codes uit 'Metro Areas' (beide Excel)."""
    meta_of = _meta_lookup(airports)
    metros = metros_dict(metro_areas)
    out, report = [], {}
    if raw.empty or proposals.empty:
        return pd.DataFrame(columns=COLUMNS), report
    raw = raw.copy()
    parsed = raw["dest"].map(lambda d: _split(d, metros))
    years = sorted(raw["year"].unique())
    targets = proposals.dropna(subset=["arrival"]).drop_duplicates("arrival")
    for _, p in targets.iterrows():
        code = str(p["arrival"]).strip().upper()
        city = str(p.get("city") or "")
        meta = meta_of(code)
        metros = [m for m in (meta["municipality"], city) if m]
        metro = city or meta["municipality"]  # naam voor de berekende som
        in_metro = lambda c: any(_same_city(c, m) for m in metros)
        found_years = []
        for y in years:
            idx = raw.index[raw["year"] == y]
            hits = [i for i in idx if _matches_airport(parsed[i], code, city, meta)]
            if hits:
                r = raw.loc[hits[0]]
                out.append([code, int(y), r["dest"], TYPE_AIRPORT, r["total"], r["business"], r["leisure"], ""])
                found_years.append(int(y))
            # Stadsgebied: expliciete rij, of som van de luchthavens in dezelfde stad
            area = [i for i in idx if parsed[i]["area"] and in_metro(parsed[i]["city"])]
            if area:
                r = raw.loc[area[0]]
                out.append([code, int(y), r["dest"], TYPE_AREA, r["total"], r["business"], r["leisure"], ""])
            else:
                same = [i for i in idx if not parsed[i]["area"]
                        and (in_metro(_row_city(parsed[i], meta_of)) or in_metro(parsed[i]["city"]))]
                if len(same) >= 2:
                    s = raw.loc[same]
                    names = ", ".join(s["dest"])
                    out.append([code, int(y), f"{metro} (som luchthavens)", TYPE_AREA, s["total"].sum(),
                                s["business"].sum(), s["leisure"].sum(), f"berekend: {names}"])
        report[code] = {"years_found": found_years, "years_missing": [int(y) for y in years if y not in found_years]}
    return pd.DataFrame(out, columns=COLUMNS), report


def to_db_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Kolomnamen zoals in de database (zie schema.py)."""
    return df.rename(columns={"Destination": "destination", "Year": "year", "Airport of destination": "airport_of_destination",
                              "Type": "type", "Total (OW)": "total_ow", "Business (OW)": "business_ow",
                              "Leisure (OW)": "leisure_ow", "Note": "note"})


def add_sheet_to_test(test_xlsx, leakage_xlsx, out_xlsx) -> dict:
    """Voegt het tabblad 'Schiphol Leakage' toe aan (een kopie van) test.xlsx."""
    import openpyxl
    from build_db import clean
    props_raw = pd.read_excel(test_xlsx, sheet_name=None)
    key = {norm(k): v for k, v in props_raw.items()}
    proposals, _ = clean("proposal_investigation", key[norm("Proposal Investigation")])
    airports = clean("airports", key[norm("Airports")])[0] if norm("Airports") in key else None
    metros = clean("metro_areas", key[norm("Metro Areas")])[0] if norm("Metro Areas") in key else None
    df, report = extract_for_proposals(parse_workbook(leakage_xlsx), proposals, airports, metros)
    wb = openpyxl.load_workbook(test_xlsx)
    if SHEET_NAME in wb.sheetnames:
        del wb[SHEET_NAME]
    ws = wb.create_sheet(SHEET_NAME)
    ws.append(COLUMNS)
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
    for col, width in zip("ABCDEFGH", [12, 6, 34, 12, 14, 14, 14, 60]):
        ws.column_dimensions[col].width = width
    wb.save(out_xlsx)
    return report


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Gebruik: python leakage.py test.xlsx leakage.xlsx uitvoer.xlsx")
    rep = add_sheet_to_test(*sys.argv[1:])
    for code, r in rep.items():
        print(f"  {code}: gevonden {r['years_found']}" + (f", ontbreekt {r['years_missing']}" if r["years_missing"] else ""))
