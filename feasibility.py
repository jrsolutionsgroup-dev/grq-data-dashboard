"""
Haalbaarheid per voorgestelde route, alleen op basis van de gegevens in het dashboard.

Per route worden vijf toetsen gedaan. Elke toets geeft 'ok', 'let op', 'niet ok' of 'n.v.t.':

1. Bezettingsgraad   - SLF % uit Estimated Loadfactors (MKmetric)
2. Route Potential Score - zie scoring.py
3. Marktruimte       - Headroom-onderdeel van de score (Airport Choice)
4. Historische toets - voorspelling (All pax) t.o.v. de historische piek van GRQ
5. Schiphol-markt    - trend van de Schiphol-leakage (laatste jaar t.o.v. het jaar ervoor)

Oordeel:
- Niet feasible:  bezettingsgraad of score 'niet ok'.
- Feasible:       bezettingsgraad en score 'ok', en geen enkele toets 'niet ok' of 'let op'.
- Voorwaardelijk: alle andere gevallen.

Daarnaast berekent de module wat nodig is om de doel-bezettingsgraad te halen (aantal vluchten
bij het huidige toestel, of stoelen per vlucht bij de huidige frequentie).

De drempels zijn eigen aannames (zie Settings in scoring.py) en aan te passen in Instellingen.
"""

import re

import pandas as pd

from i18n import L, num as nl

OK, WARN, FAIL, NA = "ok", "let op", "niet ok", "n.v.t."
FEASIBLE, CONDITIONAL, NOT_FEASIBLE = "Feasible", "Voorwaardelijk", "Niet feasible"


def verdict_label(v: str) -> str:
    return {FEASIBLE: "Feasible", CONDITIONAL: L("Voorwaardelijk", "Conditional"),
            NOT_FEASIBLE: L("Niet feasible", "Not feasible")}[v]


def result_label(r: str) -> str:
    return {OK: "ok", WARN: L("let op", "warning"), FAIL: L("niet ok", "fail"), NA: L("n.v.t.", "n/a")}[r]


def check_label(key: str) -> str:
    return {"slf": L("Bezettingsgraad (MKmetric)", "Load factor (MKmetric)"),
            "score": "Route Potential Score",
            "headroom": L("Marktruimte (Airport Choice)", "Market headroom (Airport Choice)"),
            "history": L("Historische toets", "Historical check"),
            "leakage": L("Schiphol-markt (leakage)", "Schiphol market (leakage)")}[key]


def _codes(route) -> set:
    return set(re.findall(r"\b[A-Z]{3}\b", str(route or "").upper()))


def _num(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) or pd.isna(v) else float(v)


def assess(scores: pd.DataFrame, loadfactors: pd.DataFrame, historic: pd.DataFrame,
           leak: pd.DataFrame, st) -> list[dict]:
    """Geeft per route een dict met oordeel, toetsen en kerncijfers (teksten in de gekozen taal)."""
    out = []
    for _, s in scores.iterrows():
        dest = str(s["route"]).split("-")[-1].strip().upper()
        lf = loadfactors[loadfactors["route"].map(lambda r: dest in _codes(r))]
        f = lf.iloc[0] if len(lf) else None
        checks = []  # (sleutel, resultaat, toelichting)

        # 1. Bezettingsgraad
        slf = _num(f["slf_pct"]) if f is not None else None
        if slf is None:
            checks.append(("slf", NA, L("Geen gegevens in Estimated Loadfactors.", "No data in Estimated Loadfactors.")))
        elif slf > 100:
            checks.append(("slf", OK, L(f"SLF {nl(slf, 1)}%: de vraag is groter dan de aangeboden capaciteit.",
                                        f"SLF {nl(slf, 1)}%: demand exceeds the capacity offered.")))
        elif slf >= st.feas_slf_good:
            checks.append(("slf", OK, f"SLF {nl(slf, 1)}% ≥ {nl(st.feas_slf_good)}%."))
        elif slf >= st.feas_slf_min:
            checks.append(("slf", WARN, L(f"SLF {nl(slf, 1)}% ligt tussen {nl(st.feas_slf_min)}% en {nl(st.feas_slf_good)}%.",
                                          f"SLF {nl(slf, 1)}% is between {nl(st.feas_slf_min)}% and {nl(st.feas_slf_good)}%.")))
        else:
            checks.append(("slf", FAIL, f"SLF {nl(slf, 1)}% < {nl(st.feas_slf_min)}%."))

        # 2. Route Potential Score
        score = _num(s["score"])
        if score >= st.feas_score_good:
            checks.append(("score", OK, f"{nl(score, 1)} ≥ {nl(st.feas_score_good)}."))
        elif score >= st.feas_score_min:
            checks.append(("score", WARN, L(f"{nl(score, 1)} ligt tussen {nl(st.feas_score_min)} en {nl(st.feas_score_good)}.",
                                            f"{nl(score, 1)} is between {nl(st.feas_score_min)} and {nl(st.feas_score_good)}.")))
        else:
            checks.append(("score", FAIL, f"{nl(score, 1)} < {nl(st.feas_score_min)}."))
        if bool(s.get("incomplete")):
            k, r, t = checks[-1]
            checks[-1] = (k, WARN if r == OK else r, t + L(" Let op: score is berekend met ontbrekende gegevens.",
                                                           " Note: the score was calculated with missing data."))

        # 3. Marktruimte
        head = _num(s.get("headroom"))
        dom = s.get("dominant_route") or "–"
        if head is None:
            checks.append(("headroom", NA, L("Geen gegevens in Airport Choice.", "No data in Airport Choice.")))
        elif head >= st.feas_headroom_min:
            checks.append(("headroom", OK, L(f"Headroom {nl(head, 1)}; dominante route: {dom}.",
                                             f"Headroom {nl(head, 1)}; dominant route: {dom}.")))
        else:
            checks.append(("headroom", WARN, L(
                f"Headroom {nl(head, 1)} < {nl(st.feas_headroom_min)}: de concurrerende route {dom} trekt het "
                "grootste deel van de markt.",
                f"Headroom {nl(head, 1)} < {nl(st.feas_headroom_min)}: the competing route {dom} captures most of "
                "the market.")))

        # 4. Historische toets
        h = historic[historic["destination"] == dest].dropna(subset=["pax"]) if len(historic) else historic
        pax = _num(f["all_pax"]) if f is not None else None
        if h is None or len(h) == 0 or pax is None:
            checks.append(("history", NA, L("Geen historische GRQ-data voor deze bestemming.",
                                            "No historical GRQ data for this destination.")))
        else:
            peak = h.loc[h["pax"].idxmax()]
            ratio = pax / peak["pax"] * 100
            txt = L(f"Voorspelling {nl(pax)} = {nl(ratio)}% van de historische piek ({nl(peak['pax'])} in {int(peak['year'])}).",
                    f"Forecast {nl(pax)} = {nl(ratio)}% of the historical peak ({nl(peak['pax'])} in {int(peak['year'])}).")
            if ratio > st.feas_hist_high:
                checks.append(("history", WARN, txt + L(" Optimistisch t.o.v. de historie.", " Optimistic compared with history.")))
            elif ratio < st.feas_hist_low:
                checks.append(("history", WARN, txt + L(" Conservatief t.o.v. de historie.", " Conservative compared with history.")))
            else:
                checks.append(("history", OK, txt + L(" In lijn met de historie.", " In line with history.")))

        # 5. Schiphol-markt
        lk = leak[(leak["destination"] == dest) & (leak["type"] == "luchthaven")].sort_values("year") \
            if len(leak) else leak
        if lk is None or len(lk) < 2:
            checks.append(("leakage", NA, L("Geen of te weinig Schiphol-leakage-gegevens.",
                                            "No or too little Schiphol leakage data.")))
        else:
            last, prev = lk.iloc[-1], lk.iloc[-2]
            growth = (last["total_ow"] / prev["total_ow"] - 1) * 100 if prev["total_ow"] else None
            sign = "+" if (growth or 0) >= 0 else ""
            txt = L(f"{nl(last['total_ow'])} passagiers via Schiphol in {int(last['year'])} "
                    f"({sign}{nl(growth)}% t.o.v. {int(prev['year'])}).",
                    f"{nl(last['total_ow'])} passengers via Schiphol in {int(last['year'])} "
                    f"({sign}{nl(growth)}% vs {int(prev['year'])}).")
            grow = (growth or 0) >= 0
            checks.append(("leakage", OK if grow else WARN,
                           txt + (L(" Groeiende markt.", " Growing market.") if grow else L(" Krimpende markt.", " Shrinking market."))))

        # Oordeel
        status = {k: r for k, r, _ in checks}
        core = [status["slf"], status["score"]]
        if FAIL in core:
            verdict = NOT_FEASIBLE
        elif all(c == OK for c in core) and not any(r in (WARN, FAIL) for r in status.values()):
            verdict = FEASIBLE
        else:
            verdict = CONDITIONAL

        # Wat is nodig voor de doel-bezettingsgraad?
        advice = None
        if f is not None and slf is not None and _num(f["flights"]) and _num(f["capacity"]):
            flights, cap = _num(f["flights"]), _num(f["capacity"])
            seats = cap / flights
            target = st.feas_slf_good / 100
            need_flights = pax / (seats * target) if pax else None
            need_seats = pax / flights / target if pax else None
            if slf > 100:
                advice = L(f"De vraag ({nl(pax)} pax) is groter dan de capaciteit ({nl(cap)} stoelen). Bij "
                           f"{nl(st.feas_slf_good)}% bezetting zijn ca. {nl(need_flights)} vluchten nodig met "
                           f"{nl(seats)} stoelen (nu {nl(flights)}), of ca. {nl(need_seats)} stoelen per vlucht.",
                           f"Demand ({nl(pax)} pax) exceeds capacity ({nl(cap)} seats). At {nl(st.feas_slf_good)}% "
                           f"load factor about {nl(need_flights)} flights with {nl(seats)} seats are needed (now "
                           f"{nl(flights)}), or about {nl(need_seats)} seats per flight.")
            elif slf < st.feas_slf_good:
                advice = L(f"Voor {nl(st.feas_slf_good)}% bezetting: ca. {nl(need_flights)} vluchten per jaar met "
                           f"het huidige toestel ({nl(seats)} stoelen, nu {nl(flights)} vluchten), of een toestel "
                           f"met ca. {nl(need_seats)} stoelen bij de huidige frequentie.",
                           f"For a {nl(st.feas_slf_good)}% load factor: about {nl(need_flights)} flights per year with "
                           f"the current aircraft ({nl(seats)} seats, now {nl(flights)} flights), or an aircraft with "
                           f"about {nl(need_seats)} seats at the current frequency.")

        # Minimale bezettingsgraad
        cap = _num(f["capacity"]) if f is not None else None
        blockers = [check_label(k) for k, r in status.items() if k != "slf" and r in (WARN, FAIL)]
        score_fail = status["score"] == FAIL
        min_lf = {
            "conditional": None if score_fail else st.feas_slf_min,
            "feasible": None if blockers else st.feas_slf_good,
            "blockers": blockers,
            "pax_conditional": None if score_fail or not cap else cap * st.feas_slf_min / 100,
            "pax_feasible": None if blockers or not cap else cap * st.feas_slf_good / 100,
        }

        # Historische bezettingsgraad (heads-up)
        hist_lf = None
        if historic is not None and len(historic):
            hl = historic[(historic["destination"] == dest) & historic["load_factor"].notna()].sort_values("year")
            if len(hl):
                vals = hl["load_factor"].astype(float)
                vals = vals * 100 if vals.max() <= 1.5 else vals  # fractie -> %
                hist_lf = {"years": hl["year"].astype(int).tolist(), "values": vals.round(1).tolist(),
                           "avg": float(vals.mean()), "min": float(vals.min()), "max": float(vals.max()),
                           "last": float(vals.iloc[-1]), "last_year": int(hl["year"].iloc[-1])}

        out.append({
            "min_lf": min_lf, "hist_lf": hist_lf,
            "route": s["route"], "city": s.get("city"), "segment": s.get("segment"), "verdict": verdict,
            "score": score, "slf": slf, "all_pax": pax,
            "flights": _num(f["flights"]) if f is not None else None,
            "capacity": _num(f["capacity"]) if f is not None else None,
            "aircraft": f["aircrafts"] if f is not None else None,
            "airline": f["airline"] if f is not None else None,
            "checks": [(check_label(k), r, t) for k, r, t in checks], "advice": advice,
        })
    order = {FEASIBLE: 0, CONDITIONAL: 1, NOT_FEASIBLE: 2}
    return sorted(out, key=lambda r: (order[r["verdict"]], -r["score"]))
