"""
Route Potential Score (0 - 100 punten)

Business-routes:
    Score = 0.431 x Demand + 0.397 x Connectivity + 0.172 x Market Headroom

Non-business-routes (geen Connectivity; wel vliegbelasting en afstand):
    Score = 0.303 x Demand + 0.121 x Market Headroom + 0.155 x Vliegbelasting + 0.421 x Afstand

Alle getallen staan in DEFAULT_SETTINGS hieronder en zijn in de app aan te passen
(pagina Instellingen). Per onderdeel:

- Catchment Demand: totaal 'PAX from catchment' uit Route Competitors voor alle routings naar de
  bestemming, genormaliseerd t.o.v. het hoogste voorstel (= 100).
- Transfer Connectivity (alleen business): gemiddelde 'Transfer Potential' over Mo-Su
  (zonder AverageDay) voor de voorgestelde carrier(s) op die bestemming.
- Market Headroom: min((100 - hoogste Airport Choice-kans) x factor, 100), met de kans voor het
  PAX-type van het voorstel.
- Vliegbelasting (alleen non-business): Nederlandse vliegbelasting per afstandsklasse.
  Laagste tarief = 100 punten, hoogste tarief = 0 punten. EU-bestemmingen vallen wettelijk altijd
  in het lage tarief; voor overige bestemmingen volgt de klasse uit de hemelsbrede afstand.
  Een eigen tarief in het tabblad Airports (kolom 'Tax EUR') gaat voor.
- Afstand (alleen non-business): hemelsbrede afstand vertrek-aankomst. 100 punten binnen de
  ideale bandbreedte, lineair aflopend tot 0 punten daarbuiten.

BRONNEN
-------
[1] Koma, S., Kusakci, A. O., & Haji Amiri, M. (2025). A hybridized Pythagorean fuzzy AHP and
    WASPAS method for airline new route selection: Case study of Turkish Airline.
    Journal of Modelling in Management. https://doi.org/10.1108/JM2-07-2024-0222
    Open access: https://hdl.handle.net/20.500.12154/3206
    Gewichten (globaal, AHP met negen experts van Turkish Airlines):
      Demand-gerelateerd:  bevolking/catchment 2,1% + inkomen 5,4% + toerisme 7,5%
                           + economy-passagiers 4,3% + business-passagiers 3,3%   = 22,6%
      Connectivity:        overstappende passagiers                                = 20,8%
      Headroom:            ticketprijs 1,2% + aantal concurrenten 2,3%
                           + frequentie concurrenten 5,6%                          =  9,0%
      Vliegbelasting:      routekosten                                             = 11,6%
      Afstand:             afstand x brandstof                                     = 31,4%
    Niet gebruikt: vracht (4,6%).
    Business: Demand, Connectivity en Headroom, genormaliseerd naar 100%:
      22,6 / 52,4 = 43,1%   20,8 / 52,4 = 39,7%   9,0 / 52,4 = 17,2%
    Non-business: zonder Connectivity, met routekosten (belasting) en afstand:
      22,6 / 74,6 = 30,3%   9,0 / 74,6 = 12,1%   11,6 / 74,6 = 15,5%   31,4 / 74,6 = 42,1%
    Let op: in [1] is afstand een kostenpost (korter = beter); in dit model geldt een ideale
    bandbreedte. Het gewicht komt uit [1], de vorm van de afstandsscore niet.

[2] Athab, M. (2024). Airline new route selection with Pythagorean fuzzy AHP and MOORA methods:
    An application for an airline [Masterscriptie, Ibn Haldun University].
    Ter controle: vraag t.o.v. concurrentie is ook hier circa 3 : 1 (45% : 15%).

REFERENTIEDATA KOMT UIT DE EXCEL
--------------------------------
De app bevat zelf geen referentiedata. Alles komt uit tabbladen in de geüploade Excel:
- Airports:           coördinaten en land per luchthaven (voor afstand en belastingtarief).
- Air Passenger Tax:  afstandsklassen en tarieven van de vliegbelasting.
- EU Countries:       landen die wettelijk altijd in het laagste tarief vallen.
Ontbreekt een tabblad of een luchthaven, dan wordt dat onderdeel niet berekend (telt als 0 punten)
en meldt de app dat. De bron van elke waarde staat in de kolom 'Source' van die tabbladen.

Geen externe bron (eigen aannames, aan te passen in Instellingen):
- Headroom-factor 2,5 (uit de oorspronkelijke opdracht).
- Ideale afstand 1.500 - 3.500 km, 0 punten bij 500 km en 7.000 km.
"""

import math
import re
from dataclasses import asdict, dataclass, field

import pandas as pd

WEEKDAYS = {"mo", "tu", "we", "th", "fr", "sa", "su"}


@dataclass
class Settings:
    # Gewichten (som = 1). Bron: [1], genormaliseerd.
    w_business: dict = field(default_factory=lambda: {
        "demand": 0.431, "connectivity": 0.397, "headroom": 0.172})
    w_non_business: dict = field(default_factory=lambda: {
        "demand": 0.303, "headroom": 0.121, "tax": 0.155, "distance": 0.421})
    # Headroom: min((100 - Max Choice Prob) x factor, 100). Uit de oorspronkelijke opdracht.
    headroom_factor: float = 2.5
    # Afstand: eigen aanname
    dist_ideal_min: float = 1500
    dist_ideal_max: float = 3500
    dist_zero_min: float = 500
    dist_zero_max: float = 7000
    # Haalbaarheid (feasibility.py): eigen aannames, aan te passen in Instellingen
    feas_score_good: float = 70      # Route Potential Score vanaf hier: voldoende
    feas_score_min: float = 50       # onder deze score: niet feasible
    feas_slf_good: float = 75        # MKmetric SLF % vanaf hier: voldoende
    feas_slf_min: float = 60         # onder deze SLF %: niet feasible met het huidige voorstel
    feas_hist_low: float = 50        # voorspelling t.o.v. historische piek: onder dit % = conservatief
    feas_hist_high: float = 150      # boven dit % = optimistisch
    feas_headroom_min: float = 40    # Headroom-score onder deze waarde: weinig marktruimte

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        base = asdict(cls())
        base.update({k: v for k, v in (d or {}).items() if k in base})
        return cls(**base)


DEFAULT_SETTINGS = Settings()



class Reference:
    """Referentiedata uit de Excel (tabbladen Airports, Air Passenger Tax, EU Countries)."""

    def __init__(self, airports=None, tax_bands=None, eu_countries=None):
        self.airports = None
        if airports is not None and len(airports):
            self.airports = airports.assign(iata_u=airports["iata"].astype("string").str.strip().str.upper())
        self.bands = []  # (bovengrens km, tarief, naam), oplopend
        if tax_bands is not None and len(tax_bands):
            tb = tax_bands.dropna(subset=["rate_eur"]).copy()
            tb["limit"] = tb["up_to_km"].fillna(math.inf)
            tb = tb.sort_values(["limit", "rate_eur"])
            self.bands = [(float(r["limit"]), float(r["rate_eur"]),
                           str(r["band"]).strip() if isinstance(r.get("band"), str) and r["band"].strip()
                           else f"klasse {i + 1}") for i, (_, r) in enumerate(tb.iterrows())]
        self.eu = None
        if eu_countries is not None and len(eu_countries):
            self.eu = set(eu_countries["country"].dropna().astype(str).str.strip().str.upper())
        years = []
        if tax_bands is not None and len(tax_bands) and "year" in tax_bands:
            years = sorted(tax_bands["year"].dropna().astype(int).unique())
        self.tax_year = years[-1] if years else None

    @property
    def tax_min(self):
        return min(r for _, r, _ in self.bands) if self.bands else None

    @property
    def tax_max(self):
        return max(r for _, r, _ in self.bands) if self.bands else None


def _destination(route) -> str | None:
    """Laatste 3-letterige luchthavencode in een routing ('AMS --- --- AGP' -> 'AGP')."""
    if not isinstance(route, str):
        return None
    codes = re.findall(r"\b[A-Z]{3}\b", route.upper())
    return codes[-1] if codes else None


def _carriers(value) -> list[str]:
    if not isinstance(value, str):
        return []
    return [c.strip().upper() for c in re.split(r"[,;/ ]+", value) if c.strip()]


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def airport_info(code: str, ref: Reference) -> dict:
    """Coördinaten, land en eventueel eigen tarief, uitsluitend uit het tabblad Airports."""
    code = (code or "").strip().upper()
    info = {"lat": None, "lon": None, "country": None, "tax": None, "source": None, "found": False}
    if ref.airports is not None:
        row = ref.airports[ref.airports["iata_u"] == code]
        if len(row):
            r = row.iloc[0]
            info["found"] = True
            if pd.notna(r["latitude"]) and pd.notna(r["longitude"]):
                info.update(lat=float(r["latitude"]), lon=float(r["longitude"]), source="Excel")
            if isinstance(r.get("country"), str) and r["country"].strip():
                info["country"] = r["country"].strip().upper()
            if pd.notna(r.get("tax_eur")):
                info["tax"] = float(r["tax_eur"])
    return info


def tax_for(distance_km, country, own_tax, ref: Reference) -> tuple[float | None, str]:
    if own_tax is not None:
        return own_tax, "eigen tarief (Excel)"
    if not ref.bands:
        return None, "geen tarieftabel"
    if ref.eu is not None and country in ref.eu:
        low = min(ref.bands, key=lambda b: b[1])
        return low[1], f"{low[2]} (EU)"
    if distance_km is None:
        return None, "onbekend"
    for limit, rate, name in ref.bands:
        if distance_km <= limit:
            return rate, f"{name} (afstand)"
    limit, rate, name = ref.bands[-1]
    return rate, f"{name} (afstand)"


def tax_score(tax, ref: Reference) -> float | None:
    if tax is None or not ref.bands:
        return None
    span = ref.tax_max - ref.tax_min
    if span <= 0:
        return 100.0
    return max(0.0, min(100.0, (ref.tax_max - tax) / span * 100))


def distance_score(km, st: Settings = DEFAULT_SETTINGS) -> float | None:
    if km is None:
        return None
    if st.dist_ideal_min <= km <= st.dist_ideal_max:
        return 100.0
    if km < st.dist_ideal_min:
        span = st.dist_ideal_min - st.dist_zero_min
        return 0.0 if span <= 0 else max(0.0, (km - st.dist_zero_min) / span * 100)
    span = st.dist_zero_max - st.dist_ideal_max
    return 0.0 if span <= 0 else max(0.0, (st.dist_zero_max - km) / span * 100)


def compute_scores(proposals: pd.DataFrame, competitors: pd.DataFrame,
                   connectivity: pd.DataFrame, choice: pd.DataFrame,
                   airports: pd.DataFrame | None = None,
                   settings: Settings | None = None,
                   tax_bands: pd.DataFrame | None = None,
                   eu_countries: pd.DataFrame | None = None) -> pd.DataFrame:
    st = settings or DEFAULT_SETTINGS
    ref = Reference(airports, tax_bands, eu_countries)
    missing_airports = set()
    rows = []
    comp = competitors.assign(dest=competitors["routing"].map(_destination))
    demand_pax = comp.groupby("dest")["pax_from_catchment"].sum(min_count=1)

    conn = connectivity.copy()
    conn = conn[conn["day_outbound"].astype("string").str.strip().str.lower().isin(WEEKDAYS)]
    conn["airline_u"] = conn["airline"].astype("string").str.strip().str.upper()
    conn["dest_u"] = conn["destination"].astype("string").str.strip().str.upper()

    ch = choice.assign(dest=choice["route"].map(_destination))

    for _, p in proposals.dropna(subset=["arrival"]).iterrows():
        dest = str(p["arrival"]).strip().upper()
        dep = str(p.get("departure") or "").strip().upper()
        carriers = _carriers(p.get("airline_icao_proposal"))
        business = str(p.get("pax_type", "")).strip().lower() == "business"

        # Demand
        pax = demand_pax.get(dest)
        pax = None if pax is None or pd.isna(pax) else float(pax)

        # Connectivity (alleen business)
        tp, tp_source = None, None
        if business:
            sel = conn[conn["airline_u"].isin(carriers)]
            if conn["dest_u"].notna().any():
                sel = sel[sel["dest_u"] == dest]
            if len(sel):
                m = sel["transfer_potential"].mean()
                tp = None if pd.isna(m) else float(m)
                tp_source = ", ".join(sorted((sel["airline"].fillna("") + " " + sel["fleet"].fillna("")).unique()))

        # Headroom
        prob_col = "probability_business" if business else "probability_non_business"
        probs = ch.loc[ch["dest"] == dest, prob_col].dropna()
        max_prob = float(probs.max()) if len(probs) else None
        max_route = ch.loc[probs.idxmax(), "route"] if len(probs) else None
        headroom = None if max_prob is None else max(0.0, min((100 - max_prob) * st.headroom_factor, 100.0))

        # Afstand en vliegbelasting
        a, b = airport_info(dep, ref), airport_info(dest, ref)
        if not business:
            for code, info in ((dep, a), (dest, b)):
                if not info["found"] or info["lat"] is None:
                    missing_airports.add(code)
        km = None
        if None not in (a["lat"], a["lon"], b["lat"], b["lon"]):
            km = haversine_km(a["lat"], a["lon"], b["lat"], b["lon"])
        coord_source = None
        if a["source"] and b["source"]:
            coord_source = a["source"] if a["source"] == b["source"] else f"{a['source']} / {b['source']}"
        tax, tax_class = tax_for(km, b["country"], b["tax"], ref)

        rows.append({
            "route": f"{dep}-{dest}",
            "city": p.get("city"),
            "pax_type": p.get("pax_type"),
            "segment": "Business" if business else "Non-business",
            "carriers": ", ".join(carriers),
            "catchment_pax": pax,
            "transfer_potential": tp,
            "connectivity_basis": tp_source,
            "max_choice_prob": max_prob,
            "dominant_route": max_route,
            "headroom": headroom,
            "distance_km": km,
            "coord_source": coord_source,
            "dest_country": b["country"],
            "tax_eur": tax,
            "tax_class": tax_class,
        })

    df = pd.DataFrame(rows)
    meta = {"missing_airports": sorted(c for c in missing_airports if c),
            "no_tax_table": not ref.bands, "no_eu_list": ref.eu is None, "tax_year": ref.tax_year,
            "tax_min": ref.tax_min, "tax_max": ref.tax_max, "bands": ref.bands,
            "has_non_business": bool(len(df)) and (df["segment"] == "Non-business").any()}
    if df.empty:
        df.attrs["reference"] = meta
        return df

    max_pax = df["catchment_pax"].max()
    df["demand"] = df["catchment_pax"] / max_pax * 100 if pd.notna(max_pax) and max_pax > 0 else None
    df["connectivity"] = df["transfer_potential"].clip(0, 100)
    df["tax_score"] = df["tax_eur"].map(lambda t: tax_score(None if pd.isna(t) else t, ref))
    df["distance_score"] = df["distance_km"].map(lambda k: distance_score(None if pd.isna(k) else k, st))

    is_bus = df["segment"] == "Business"
    wb, wn = st.w_business, st.w_non_business
    df["demand_pts"] = df["demand"].fillna(0) * is_bus.map({True: wb["demand"], False: wn["demand"]})
    df["headroom_pts"] = df["headroom"].fillna(0) * is_bus.map({True: wb["headroom"], False: wn["headroom"]})
    df["connectivity_pts"] = (df["connectivity"].fillna(0) * wb["connectivity"]).where(is_bus, 0.0)
    df["tax_pts"] = (df["tax_score"].fillna(0) * wn["tax"]).where(~is_bus, 0.0)
    df["distance_pts"] = (df["distance_score"].fillna(0) * wn["distance"]).where(~is_bus, 0.0)
    df["score"] = df[["demand_pts", "connectivity_pts", "headroom_pts", "tax_pts", "distance_pts"]].sum(axis=1)

    needed_bus = df[["demand", "connectivity", "headroom"]].isna().any(axis=1)
    needed_non = df[["demand", "headroom", "tax_score", "distance_score"]].isna().any(axis=1)
    df["incomplete"] = needed_bus.where(is_bus, needed_non)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    df.attrs["reference"] = meta
    return df
