"""
Route Potential Score (0 - 100 punten)

    Score = 0.45 x Demand + 0.35 x Connectivity + 0.20 x Market Headroom

- Catchment Demand (45%): totaal 'PAX from catchment' uit Route Competitors voor alle
  routings naar de bestemming, genormaliseerd t.o.v. het hoogste voorstel (= 100).
- Transfer Connectivity (35%): gemiddelde 'Transfer Potential' over de losse weekdagen
  (Mo-Su, zonder AverageDay) voor de voorgestelde carrier(s) op die bestemming.
- Market Headroom (20%): min((100 - hoogste Airport Choice-kans) x 2.5, 100), met de kans
  voor het PAX-type van het voorstel (Business of Non-Business).
"""

import re

import pandas as pd

WEIGHTS = {"demand": 0.45, "connectivity": 0.35, "headroom": 0.20}
HEADROOM_FACTOR = 2.5
WEEKDAYS = {"mo", "tu", "we", "th", "fr", "sa", "su"}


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


def compute_scores(proposals: pd.DataFrame, competitors: pd.DataFrame,
                   connectivity: pd.DataFrame, choice: pd.DataFrame) -> pd.DataFrame:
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
        carriers = _carriers(p.get("airline_icao_proposal"))
        business = str(p.get("pax_type", "")).strip().lower() == "business"

        # Demand
        pax = demand_pax.get(dest)
        pax = None if pd.isna(pax) else float(pax)

        # Connectivity: eerst op bestemming + carrier; zonder bestemmingskolom alleen op carrier
        sel = conn[conn["airline_u"].isin(carriers)]
        if conn["dest_u"].notna().any():
            sel = sel[sel["dest_u"] == dest]
        tp = sel["transfer_potential"].mean() if len(sel) else None
        tp = None if tp is None or pd.isna(tp) else float(tp)
        tp_source = ", ".join(sorted((sel["airline"].fillna("") + " " + sel["fleet"].fillna("")).unique()))

        # Headroom
        prob_col = "probability_business" if business else "probability_non_business"
        probs = ch.loc[ch["dest"] == dest, prob_col].dropna()
        max_prob = float(probs.max()) if len(probs) else None
        max_route = ch.loc[probs.idxmax(), "route"] if len(probs) else None
        headroom = None if max_prob is None else min((100 - max_prob) * HEADROOM_FACTOR, 100.0)
        if headroom is not None:
            headroom = max(headroom, 0.0)

        rows.append({
            "route": f"{p.get('departure', '')}-{dest}",
            "city": p.get("city"),
            "pax_type": p.get("pax_type"),
            "carriers": ", ".join(carriers),
            "catchment_pax": pax,
            "transfer_potential": tp,
            "connectivity_basis": tp_source or None,
            "max_choice_prob": max_prob,
            "dominant_route": max_route,
            "headroom": headroom,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    max_pax = df["catchment_pax"].max()
    df["demand"] = df["catchment_pax"] / max_pax * 100 if max_pax and max_pax > 0 else None
    df["connectivity"] = df["transfer_potential"].clip(0, 100)
    df["demand_pts"] = WEIGHTS["demand"] * df["demand"].fillna(0)
    df["connectivity_pts"] = WEIGHTS["connectivity"] * df["connectivity"].fillna(0)
    df["headroom_pts"] = WEIGHTS["headroom"] * df["headroom"].fillna(0)
    df["score"] = df["demand_pts"] + df["connectivity_pts"] + df["headroom_pts"]
    df["incomplete"] = df[["demand", "connectivity", "headroom"]].isna().any(axis=1)
    return df.sort_values("score", ascending=False).reset_index(drop=True)
