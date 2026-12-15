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

OK, WARN, FAIL, NA = "ok", "let op", "niet ok", "n.v.t."
FEASIBLE, CONDITIONAL, NOT_FEASIBLE = "Feasible", "Voorwaardelijk", "Niet feasible"


def _codes(route) -> set:
    return set(re.findall(r"\b[A-Z]{3}\b", str(route or "").upper()))


def _num(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) or pd.isna(v) else float(v)


def nl(v, dec=0) -> str:
    if v is None:
        return "–"
    return f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def assess(scores: pd.DataFrame, loadfactors: pd.DataFrame, historic: pd.DataFrame,
           leak: pd.DataFrame, st) -> list[dict]:
    """Geeft per route een dict met oordeel, toetsen en kerncijfers."""
    out = []
    for _, s in scores.iterrows():
        dest = str(s["route"]).split("-")[-1].strip().upper()
        lf = loadfactors[loadfactors["route"].map(lambda r: dest in _codes(r))]
        f = lf.iloc[0] if len(lf) else None
        checks = []

        # 1. Bezettingsgraad
        slf = _num(f["slf_pct"]) if f is not None else None
        if slf is None:
            checks.append(("Bezettingsgraad (MKmetric)", NA, "Geen gegevens in Estimated Loadfactors."))
        elif slf > 100:
            checks.append(("Bezettingsgraad (MKmetric)", OK,
                           f"SLF {nl(slf, 1)}%: de vraag is groter dan de aangeboden capaciteit."))
        elif slf >= st.feas_slf_good:
            checks.append(("Bezettingsgraad (MKmetric)", OK, f"SLF {nl(slf, 1)}% ≥ {nl(st.feas_slf_good)}%."))
        elif slf >= st.feas_slf_min:
            checks.append(("Bezettingsgraad (MKmetric)", WARN,
                           f"SLF {nl(slf, 1)}% ligt tussen {nl(st.feas_slf_min)}% en {nl(st.feas_slf_good)}%."))
        else:
            checks.append(("Bezettingsgraad (MKmetric)", FAIL, f"SLF {nl(slf, 1)}% < {nl(st.feas_slf_min)}%."))

        # 2. Route Potential Score
        score = _num(s["score"])
        if score >= st.feas_score_good:
            checks.append(("Route Potential Score", OK, f"{nl(score, 1)} ≥ {nl(st.feas_score_good)}."))
        elif score >= st.feas_score_min:
            checks.append(("Route Potential Score", WARN,
                           f"{nl(score, 1)} ligt tussen {nl(st.feas_score_min)} en {nl(st.feas_score_good)}."))
        else:
            checks.append(("Route Potential Score", FAIL, f"{nl(score, 1)} < {nl(st.feas_score_min)}."))
        if bool(s.get("incomplete")):
            checks[-1] = (checks[-1][0], WARN if checks[-1][1] == OK else checks[-1][1],
                          checks[-1][2] + " Let op: score is berekend met ontbrekende gegevens.")

        # 3. Marktruimte
        head = _num(s.get("headroom"))
        if head is None:
            checks.append(("Marktruimte (Airport Choice)", NA, "Geen gegevens in Airport Choice."))
        elif head >= st.feas_headroom_min:
            checks.append(("Marktruimte (Airport Choice)", OK,
                           f"Headroom {nl(head, 1)}; dominante route: {s.get('dominant_route') or '–'}."))
        else:
            checks.append(("Marktruimte (Airport Choice)", WARN,
                           f"Headroom {nl(head, 1)} < {nl(st.feas_headroom_min)}: de concurrerende route "
                           f"{s.get('dominant_route') or ''} trekt het grootste deel van de markt."))

        # 4. Historische toets
        h = historic[historic["destination"] == dest].dropna(subset=["pax"]) if len(historic) else historic
        pax = _num(f["all_pax"]) if f is not None else None
        if h is None or len(h) == 0 or pax is None:
            checks.append(("Historische toets", NA, "Geen historische GRQ-data voor deze bestemming."))
        else:
            peak = h.loc[h["pax"].idxmax()]
            ratio = pax / peak["pax"] * 100
            txt = f"Voorspelling {nl(pax)} = {nl(ratio)}% van de historische piek ({nl(peak['pax'])} in {int(peak['year'])})."
            if ratio > st.feas_hist_high:
                checks.append(("Historische toets", WARN, txt + " Optimistisch t.o.v. de historie."))
            elif ratio < st.feas_hist_low:
                checks.append(("Historische toets", WARN, txt + " Conservatief t.o.v. de historie."))
            else:
                checks.append(("Historische toets", OK, txt + " In lijn met de historie."))

        # 5. Schiphol-markt
        lk = leak[(leak["destination"] == dest) & (leak["type"] == "luchthaven")].sort_values("year") \
            if len(leak) else leak
        if lk is None or len(lk) < 2:
            checks.append(("Schiphol-markt (leakage)", NA, "Geen of te weinig Schiphol-leakage-gegevens."))
        else:
            last, prev = lk.iloc[-1], lk.iloc[-2]
            growth = (last["total_ow"] / prev["total_ow"] - 1) * 100 if prev["total_ow"] else None
            txt = (f"{nl(last['total_ow'])} passagiers via Schiphol in {int(last['year'])} "
                   f"({'+' if (growth or 0) >= 0 else ''}{nl(growth)}% t.o.v. {int(prev['year'])}).")
            checks.append(("Schiphol-markt (leakage)", OK if (growth or 0) >= 0 else WARN,
                           txt + (" Groeiende markt." if (growth or 0) >= 0 else " Krimpende markt.")))

        # Oordeel
        status = {name: res for name, res, _ in checks}
        core = [status["Bezettingsgraad (MKmetric)"], status["Route Potential Score"]]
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
                advice = (f"De vraag ({nl(pax)} pax) is groter dan de capaciteit ({nl(cap)} stoelen). Bij "
                          f"{nl(st.feas_slf_good)}% bezetting zijn ca. {nl(need_flights)} vluchten nodig met "
                          f"{nl(seats)} stoelen (nu {nl(flights)}), of ca. {nl(need_seats)} stoelen per vlucht.")
            elif slf < st.feas_slf_good:
                advice = (f"Voor {nl(st.feas_slf_good)}% bezetting: ca. {nl(need_flights)} vluchten per jaar met "
                          f"het huidige toestel ({nl(seats)} stoelen, nu {nl(flights)} vluchten), of een toestel "
                          f"met ca. {nl(need_seats)} stoelen bij de huidige frequentie.")

        out.append({
            "route": s["route"], "city": s.get("city"), "segment": s.get("segment"), "verdict": verdict,
            "score": score, "slf": slf, "all_pax": pax,
            "flights": _num(f["flights"]) if f is not None else None,
            "capacity": _num(f["capacity"]) if f is not None else None,
            "aircraft": f["aircrafts"] if f is not None else None,
            "airline": f["airline"] if f is not None else None,
            "checks": checks, "advice": advice,
        })
    order = {FEASIBLE: 0, CONDITIONAL: 1, NOT_FEASIBLE: 2}
    return sorted(out, key=lambda r: (order[r["verdict"]], -r["score"]))
