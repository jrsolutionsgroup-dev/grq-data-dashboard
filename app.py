"""
GRQ Route Database - Streamlit-app in HvA-huisstijl

Start lokaal met:  streamlit run app.py
"""

import io
import re
import tempfile
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

import build_db
from db import ensure_tables, read_table, run_select, write_table
from schema import TABLES, col_types, labels
import feasibility
import historic
import leakage
from scoring import DEFAULT_SETTINGS, TAX_YEAR, Settings, builtin_available, compute_scores

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"

HVA_PAARS = "#25167A"
HVA_GRIJS = "#808080"


def is_dark() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False

st.set_page_config(page_title="GRQ Route Database | HvA", page_icon=str(ASSETS / "hva-logo-paars.png"),
                   layout="wide")

# ---------- huisstijl ----------

DARK = is_dark()
CHART = "#A99BFF" if DARK else HVA_PAARS
LINE_PALETTE = (["#A99BFF", "#6FD3C1", "#F2B36F", "#E58FB5", "#C9C5DD"] if DARK
                else [HVA_PAARS, "#7A6FC0", HVA_GRIJS, "#B9B3E0", "#3D3D3D"])

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Open+Sans:wght@400;600;700&display=swap');
html, body, [class*="st-"], .stMarkdown, button, input, textarea {{
    font-family: 'Open Sans', Arial, sans-serif !important;
}}
.material-symbols-rounded, [data-testid="stIconMaterial"] {{ font-family: 'Material Symbols Rounded' !important; }}
h1, h2, h3 {{ color: light-dark({HVA_PAARS}, #CFC8FF); font-weight: 700; letter-spacing: -0.01em; }}
[data-testid="stSidebarUserContent"] {{ padding-top: 1.5rem; }}
.block-container {{ padding-top: 2rem; padding-bottom: 5rem; }}

.hva-banner {{
    position: relative; overflow: hidden;
    background: {HVA_PAARS}; color: #fff;
    border: 1px solid light-dark({HVA_PAARS}, #3A2F86);
    padding: 1.6rem 2rem; margin-bottom: 1.5rem;
}}
.hva-banner h1 {{ color: #fff; margin: 0; padding: 0; font-size: 2rem; }}
.hva-banner p {{ margin: .3rem 0 0; opacity: .85; font-size: 1rem; }}
.hva-banner .tri {{
    position: absolute; right: 0; top: 0; height: 100%; aspect-ratio: 1;
    background: #fff; opacity: .12; clip-path: polygon(100% 0, 100% 100%, 0 0);
}}
.hva-banner .tri2 {{
    position: absolute; right: 6%; bottom: 0; height: 60%; aspect-ratio: 1;
    background: #fff; opacity: .08; clip-path: polygon(0 100%, 100% 100%, 50% 0);
}}

[data-testid="stMetric"] {{
    background: light-dark(#F4F3F9, #1E1844); border-left: 4px solid light-dark({HVA_PAARS}, #A99BFF); padding: .8rem 1rem;
}}
[data-testid="stMetricLabel"] p {{ color: light-dark(#444, #C9C5DD); font-weight: 600; }}
[data-testid="stMetricValue"] {{ color: light-dark({HVA_PAARS}, #CFC8FF); }}

.stTabs [aria-selected="true"] {{ color: light-dark({HVA_PAARS}, #CFC8FF); }}

.jr-footer {{
    position: fixed; left: 0; right: 0; bottom: 0; z-index: 999;
    background: light-dark(#fff, #110D26); border-top: 1px solid light-dark(#E3E1EE, #2E2760);
    text-align: center; padding: .5rem; font-size: .85rem; color: light-dark({HVA_GRIJS}, #A39FBF);
}}
.jr-footer b {{ color: light-dark({HVA_PAARS}, #CFC8FF); font-weight: 700; }}
</style>
<div class="jr-footer">by <b>JR Aviation Solutions</b></div>
""", unsafe_allow_html=True)

st.sidebar.image(str(ASSETS / "hva-logo-wit.png"), width=230)


def banner(title: str, subtitle: str = "") -> None:
    st.markdown(f'<div class="hva-banner"><div class="tri"></div><div class="tri2"></div>'
                f'<h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


# ---------- gegevensbron: alleen een geüploade Excel ----------

def template_bytes() -> bytes:
    """Leeg sjabloon: de juiste tabbladen en kolomkoppen, zonder gegevens."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for spec in TABLES.values():
            pd.DataFrame(columns=[c[0] for c in spec["columns"]]).to_excel(
                xw, sheet_name=spec["sheet"][:31], index=False)
    return buf.getvalue()


for key, default in {"db_path": None, "source": None, "report": None, "upload_id": None}.items():
    st.session_state.setdefault(key, default)

st.sidebar.markdown("### Gegevensbron")
uploaded = st.sidebar.file_uploader("Upload je Excel-bestand", type=["xlsx"], key="upload")

if uploaded is None and st.session_state.db_path is not None:
    # Bestand verwijderd uit de uploader: alle gegevens wissen
    old = Path(st.session_state.db_path)
    old.unlink(missing_ok=True)
    st.session_state.update(db_path=None, source=None, report=None, upload_id=None)
elif uploaded is not None and st.session_state.upload_id != uploaded.file_id:
    try:
        tmp_dir = Path(tempfile.gettempdir()) / "grq_sessions"
        tmp_dir.mkdir(exist_ok=True)
        session_db = tmp_dir / f"{uuid.uuid4().hex}.db"
        report = build_db.build(io.BytesIO(uploaded.getvalue()), session_db)
        if st.session_state.db_path:
            Path(st.session_state.db_path).unlink(missing_ok=True)
        st.session_state.update(db_path=session_db, source=uploaded.name, report=report,
                                upload_id=uploaded.file_id)
    except Exception as e:
        st.session_state.update(db_path=None, source=None, report=None, upload_id=uploaded.file_id)
        st.sidebar.error(f"Kon het bestand niet inlezen: {e}")

st.sidebar.download_button("Download leeg sjabloon", template_bytes(), file_name="sjabloon-grq.xlsx",
                           help="Excel met de juiste tabbladen en kolomkoppen, zonder gegevens.")

DB = st.session_state.db_path

# Geen upload: geen gegevens tonen
if DB is None:
    st.sidebar.caption("Licht of donker: menu ⋮ rechtsboven › Settings › Theme")
    banner("GRQ Route Database", "Upload een Excel-bestand om te beginnen")
    st.markdown("""
Er zijn nog geen gegevens geladen. Alle cijfers, tabellen, grafieken en scores in dit dashboard
komen uit het Excel-bestand dat je uploadt.

1. Klik in de zijbalk op **Upload** en kies je Excel-bestand (.xlsx).
2. Het bestand moet deze tabbladen hebben (hoofdletters en spaties maken niet uit):
""" + "\n".join(f"   - **{spec['sheet']}**" + (" (optioneel)" if spec.get("optional") else "")
                for spec in TABLES.values()) + """

Twijfel je over de kolomkoppen? Download dan het **lege sjabloon** in de zijbalk.

Je gegevens blijven alleen in jouw sessie. Verwijder je het bestand uit de uploader of sluit je
het tabblad, dan is alles weer leeg.
""")
    st.stop()

DB = Path(DB)
ensure_tables(DB)  # database van een eerdere versie van de app aanvullen

# Optionele losse bestanden. Vervangen het bijbehorende tabblad uit de test-Excel zolang ze in de
# uploader staan; alleen bestemmingen uit Proposal Investigation worden overgenomen.
EXTRA_UPLOADS = {
    "leak": {"label": "Schiphol leakage-Excel (optioneel)", "table": "schiphol_leakage", "module": leakage,
             "help": "Schiphol Continu Onderzoek (True OD). Zonder dit bestand gebruikt de app het tabblad "
                     "Schiphol Leakage uit je test-Excel, als dat er is."},
    "hist": {"label": "Historische GRQ-data (optioneel)", "table": "historic_grq", "module": historic,
             "help": "Historische passagiersdata van Groningen Airport. Zonder dit bestand gebruikt de app het "
                     "tabblad Historic GRQ uit je test-Excel, als dat er is."},
}


def handle_extra_upload(key: str, cfg: dict) -> None:
    up = st.sidebar.file_uploader(cfg["label"], type=["xlsx"], key=f"{key}_upload", help=cfg["help"])
    state_key = (str(DB), up.file_id if up is not None else None)
    if up is not None and st.session_state.get(f"{key}_key") != state_key:
        try:
            props = read_table("proposal_investigation", DB)
            mod = cfg["module"]
            df, report = mod.extract_for_proposals(mod.parse_workbook(io.BytesIO(up.getvalue())), props)
            write_table(cfg["table"], mod.to_db_frame(df), DB)
            st.session_state.update({f"{key}_key": state_key, f"{key}_report": report, f"{key}_source": up.name})
        except Exception as e:
            st.session_state.update({f"{key}_key": state_key, f"{key}_report": None, f"{key}_source": None})
            st.sidebar.error(f"Kon {up.name} niet inlezen: {e}")
    elif up is None and st.session_state.get(f"{key}_source"):
        # Bestand verwijderd: terug naar het tabblad uit de test-Excel
        try:
            build_db.build_table(io.BytesIO(uploaded.getvalue()), DB, cfg["table"])
        except Exception:
            write_table(cfg["table"], pd.DataFrame(), DB)
        st.session_state.update({f"{key}_key": None, f"{key}_report": None, f"{key}_source": None})


for _key, _cfg in EXTRA_UPLOADS.items():
    handle_extra_upload(_key, _cfg)


# ---------- hulpfuncties ----------

def column_config(table: str) -> dict:
    cfg = {"id": None}
    types = col_types(table)
    for col, label in labels(table).items():
        kind = types[col]
        if kind == "int":
            cfg[col] = st.column_config.NumberColumn(label, step=1, format="%d")
        elif kind == "real":
            cfg[col] = st.column_config.NumberColumn(label, format="%.3f")
        elif kind == "time":
            cfg[col] = st.column_config.TextColumn(label, help="Tijd als HH:MM", validate=r"^\d{2}:\d{2}$")
        else:
            cfg[col] = st.column_config.TextColumn(label)
    return cfg


def to_excel_bytes(frames: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in frames.items():
            df.drop(columns=["id"], errors="ignore").rename(columns=labels(name)).to_excel(
                xw, sheet_name=TABLES[name]["sheet"][:31], index=False
            )
    return buf.getvalue()


def filter_frame(table: str, df: pd.DataFrame, key: str) -> pd.DataFrame:
    types, lab = col_types(table), labels(table)
    c1, c2 = st.columns([2, 3])
    query = c1.text_input("Zoeken in alle kolommen", key=f"{key}_q")
    if query:
        mask = df.astype(str).apply(lambda s: s.str.contains(query, case=False, na=False)).any(axis=1)
        df = df[mask]
    cat_cols = [c for c, t in types.items() if t == "text" and 1 < df[c].nunique() <= 30]
    if cat_cols:
        with c2.expander("Filters", expanded=False):
            for c in cat_cols:
                opts = sorted(df[c].dropna().unique().tolist())
                chosen = st.multiselect(lab[c], opts, key=f"{key}_{c}")
                if chosen:
                    df = df[df[c].isin(chosen)]
    return df


def current_settings() -> Settings:
    return Settings.from_dict(st.session_state.get("settings"))


def get_scores(data: dict) -> pd.DataFrame:
    return compute_scores(data["proposal_investigation"], data["route_competitors"],
                          data["weighted_connectivity"], data["airport_choice"], data.get("airports"),
                          current_settings())


def weight_warnings(S: Settings) -> list[str]:
    """Meldingen als de gewichten van een formule samen niet 100% zijn."""
    msgs = []
    for name, w in (("business", S.w_business), ("non-business", S.w_non_business)):
        total = sum(w.values()) * 100
        if abs(total - 100) > 0.05:
            richting = "meer dan" if total > 100 else "minder dan"
            msgs.append(f"De gewichten voor **{name}** tellen op tot **{total:.1f}%**, {richting} 100%. "
                        "De uitkomst kan daardoor afwijken van een realistische score"
                        + (" en boven de 100 punten uitkomen." if total > 100 else "."))
    return msgs


def show_weight_warnings() -> None:
    for m in weight_warnings(current_settings()):
        st.warning(m, icon="⚠️")


SOURCES_MD = """
**Bronnen**

1. Koma, Ş., Kuşakcı, A. O., & Haji Amiri, M. (2025). A hybridized Pythagorean fuzzy AHP and WASPAS
   method for airline new route selection: Case study of Turkish Airline. *Journal of Modelling in
   Management*. [doi.org/10.1108/JM2-07-2024-0222](https://doi.org/10.1108/JM2-07-2024-0222) ·
   [open access](https://hdl.handle.net/20.500.12154/3206)
2. Athab, M. (2024). *Airline new route selection with Pythagorean fuzzy AHP and MOORA methods: An
   application for an airline* [Masterscriptie, Ibn Haldun University]. Ter controle.
3. Ondernemersplein (Rijksoverheid). [Hoge tarief vliegbelasting stijgt minder hard](https://ondernemersplein.overheid.nl/wetswijzigingen/hoge-tarief-vliegbelasting-stijgt-minder-hard/).
4. [OurAirports](https://ourairports.com/data/) (public domain): luchthavencoördinaten.
"""
SCORE_PARTS = {  # kolom -> legenda
    "demand_pts": "Demand",
    "connectivity_pts": "Connectivity",
    "headroom_pts": "Headroom",
    "tax_pts": "Vliegbelasting",
    "distance_pts": "Afstand",
}
SCORE_COLORS = (["#A99BFF", "#6E5FD0", "#3B2F8A", "#6FD3C1", "#F2B36F"] if DARK
                else [HVA_PAARS, "#7A6FC0", "#B9B3E0", "#2E8B7A", "#D9822B"])
SCORE_LABELS = {"route": "Route", "city": "City", "pax_type": "PAX Type", "segment": "Formule",
                "carriers": "Carrier(s)", "score": "Score", "demand": "Demand (0-100)",
                "connectivity": "Connectivity (0-100)", "headroom": "Headroom (0-100)",
                "tax_score": "Belasting (0-100)", "distance_score": "Afstand (0-100)",
                "catchment_pax": "PAX from catchment", "transfer_potential": "Gem. Transfer Potential",
                "connectivity_basis": "Op basis van", "max_choice_prob": "Max Choice Prob %",
                "dominant_route": "Dominante route", "distance_km": "Afstand (km)",
                "coord_source": "Coördinaten", "dest_country": "Land", "tax_eur": "Vliegbelasting (EUR)",
                "tax_class": "Tariefklasse", "demand_pts": "Demand-punten",
                "connectivity_pts": "Connectivity-punten", "headroom_pts": "Headroom-punten",
                "tax_pts": "Belasting-punten", "distance_pts": "Afstand-punten"}


def fmt(v, spec=".1f", empty="–") -> str:
    return empty if v is None or pd.isna(v) else format(v, spec)


def score_chart(scores: pd.DataFrame) -> None:
    chart = scores.set_index("route")[list(SCORE_PARTS)].rename(columns=SCORE_PARTS)
    st.bar_chart(chart, horizontal=True, stack=True, color=SCORE_COLORS, x_label="",
                 y_label="Punten (max 100)", height=80 + 60 * len(chart))


# ---------- navigatie ----------

st.sidebar.markdown("### Navigatie")
page = st.sidebar.radio("Pagina", ["Overzicht", "Haalbaarheid", "Route Potential Score", "Schiphol Leakage", "Historische vergelijking", "Tabellen", "SQL-query", "Export", "Instellingen"],
                        label_visibility="collapsed")
st.sidebar.caption("Licht of donker: menu ⋮ rechtsboven › Settings › Theme")

# Verslag van de laatste upload
rep = st.session_state.get("report")
if rep and page == "Overzicht":
    not_found = [TABLES[t]["sheet"] for t, r in rep.items() if not r["sheet_found"]]
    missing = {TABLES[t]["sheet"]: r["missing"] for t, r in rep.items() if r["missing"] and r["sheet_found"]}
    if not_found or missing:
        msg = ""
        if not_found:
            msg += "**Tabbladen niet gevonden:** " + ", ".join(not_found) + "  \n"
        for sheet, cols in missing.items():
            msg += f"**{sheet}**, ontbrekende kolommen: " + ", ".join(cols) + "  \n"
        st.warning(msg + "Deze onderdelen blijven leeg. Vergelijk je bestand met het lege sjabloon.")
    else:
        st.success(f"{st.session_state.source} is ingelezen.")


# ---------- pagina's ----------

if page == "Overzicht":
    banner("GRQ Route Database", f"Route-analyse · {st.session_state.source}")
    data = {t: read_table(t, DB) for t in TABLES}

    shown_tables = [(t, df) for t, df in data.items() if not (TABLES[t].get("optional") and df.empty)]
    with st.expander(f"Ingelezen gegevens ({len(shown_tables)} tabellen, "
                     f"{sum(len(df) for _, df in shown_tables)} rijen)", expanded=False):
        cols = st.columns(3)
        for i, (t, df) in enumerate(shown_tables):
            cols[i % 3].metric(TABLES[t]["title"], f"{len(df)} rijen")

    scores = get_scores(data)
    if len(scores):
        st.subheader("Route Potential Score")
        show_weight_warnings()
        score_cols = st.columns(min(len(scores), 4))
        for i, r in scores.head(4).iterrows():
            score_cols[i].metric(f"#{i + 1} {r['route']} · {r['city'] or ''}", f"{r['score']:.1f} pts")
        st.caption("Uitleg en onderbouwing op de pagina Route Potential Score.")

    st.subheader("Voorgestelde routes")
    st.dataframe(data["proposal_investigation"], column_config=column_config("proposal_investigation"),
                 hide_index=True, width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader("Geschatte bezettingsgraad")
        lf = data["estimated_loadfactors"].dropna(subset=["route"])
        if len(lf):
            st.bar_chart(lf.set_index("route")[["slf_pct"]], y_label="SLF %", x_label="", color=CHART)
        else:
            st.caption("Geen gegevens.")
    with right:
        st.subheader("PAX uit catchment (top 10)")
        rc = data["route_competitors"].dropna(subset=["routing", "pax_from_catchment"])
        if len(rc):
            rc = rc.nlargest(10, "pax_from_catchment").set_index("routing")[["pax_from_catchment"]]
            st.bar_chart(rc, horizontal=True, x_label="", y_label="PAX", color=CHART)
        else:
            st.caption("Geen gegevens.")

    st.subheader("Transfer potential per dag")
    wc = data["weighted_connectivity"]
    wc = wc[wc["day_outbound"].notna() & (wc["day_outbound"] != "AverageDay")].copy()
    if len(wc):
        days = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
        wc["serie"] = wc["airline"].fillna("") + " " + wc["fleet"].fillna("")
        pivot = wc.pivot_table(index="day_outbound", columns="serie", values="transfer_potential")
        pivot = pivot.reindex([d for d in days if d in pivot.index] +
                              [d for d in pivot.index if d not in days])
        st.line_chart(pivot, y_label="Transfer potential", x_label="",
                      color=LINE_PALETTE[: len(pivot.columns)])
    else:
        st.caption("Geen gegevens.")

elif page == "Haalbaarheid":
    banner("Haalbaarheid", "Alle gegevens per route samengebracht in één oordeel")
    data = {t: read_table(t, DB) for t in TABLES}
    scores = get_scores(data)
    S = current_settings()
    show_weight_warnings()
    if scores.empty:
        st.info("Geen voorstellen gevonden in Proposal Investigation.")
    else:
        results = feasibility.assess(scores, data["estimated_loadfactors"], data["historic_grq"],
                                     data["schiphol_leakage"], S)
        ICON = {feasibility.OK: "✅", feasibility.WARN: "⚠️", feasibility.FAIL: "❌", feasibility.NA: "➖"}
        BOX = {feasibility.FEASIBLE: st.success, feasibility.CONDITIONAL: st.warning,
               feasibility.NOT_FEASIBLE: st.error}

        st.subheader("Samenvatting")
        summary = pd.DataFrame([{
            "Route": r["route"], "City": r["city"], "Segment": r["segment"], "Oordeel": r["verdict"],
            "Score": r["score"], "SLF %": r["slf"], "Pax (MKmetric)": r["all_pax"],
            **{name: ICON[res] for name, res, _ in r["checks"]},
        } for r in results])
        st.dataframe(summary, hide_index=True, width="stretch", column_config={
            "Score": st.column_config.NumberColumn(format="%.1f"),
            "SLF %": st.column_config.NumberColumn(format="%.1f"),
            "Pax (MKmetric)": st.column_config.NumberColumn(format="%d"),
        })
        st.download_button("Download samenvatting (CSV)", summary.to_csv(index=False).encode("utf-8"),
                           file_name="haalbaarheid.csv", mime="text/csv")

        for r in results:
            with st.container(border=True):
                head = f"**{r['route']} · {r['city'] or ''}** ({r['segment']}): **{r['verdict']}**"
                BOX[r["verdict"]](head)
                c = st.columns(5)
                c[0].metric("Score", feasibility.nl(r["score"], 1))
                c[1].metric("SLF", "–" if r["slf"] is None else feasibility.nl(r["slf"], 1) + "%")
                c[2].metric("Passagiers", feasibility.nl(r["all_pax"]))
                c[3].metric("Vluchten", feasibility.nl(r["flights"]))
                c[4].metric("Stoelen", feasibility.nl(r["capacity"]))
                st.markdown("\n".join(f"- {ICON[res]} **{name}**: {txt}" for name, res, txt in r["checks"]))
                if r["advice"]:
                    st.markdown(f"**Wat is nodig:** {r['advice']}")

        with st.expander("Hoe wordt het oordeel bepaald?"):
            st.markdown(f"""
Het oordeel gebruikt **alleen gegevens uit het dashboard**: Estimated Loadfactors (MKmetric), de Route
Potential Score, Airport Choice, de historische GRQ-data en de Schiphol-leakage.

| Toets | ✅ ok | ⚠️ let op | ❌ niet ok |
|---|---|---|---|
| Bezettingsgraad (SLF) | ≥ {feasibility.nl(S.feas_slf_good)}% (of > 100%) | {feasibility.nl(S.feas_slf_min)}–{feasibility.nl(S.feas_slf_good)}% | < {feasibility.nl(S.feas_slf_min)}% |
| Route Potential Score | ≥ {feasibility.nl(S.feas_score_good)} | {feasibility.nl(S.feas_score_min)}–{feasibility.nl(S.feas_score_good)} | < {feasibility.nl(S.feas_score_min)} |
| Marktruimte (Headroom) | ≥ {feasibility.nl(S.feas_headroom_min)} | < {feasibility.nl(S.feas_headroom_min)} | – |
| Historische toets | voorspelling {feasibility.nl(S.feas_hist_low)}–{feasibility.nl(S.feas_hist_high)}% van de piek | daarbuiten | – |
| Schiphol-markt | leakage groeit | leakage krimpt | – |

- **Niet feasible:** bezettingsgraad of score is ❌.
- **Feasible:** bezettingsgraad en score zijn ✅ en geen enkele toets is ⚠️ of ❌.
- **Voorwaardelijk:** alle andere gevallen.
- ➖ betekent dat er geen gegevens zijn; dat telt niet mee.

**Wat is nodig** rekent terug hoeveel vluchten (met het huidige toestel) of hoeveel stoelen per vlucht
(bij de huidige frequentie) nodig zijn om {feasibility.nl(S.feas_slf_good)}% bezetting te halen.

De drempels zijn eigen aannames, geen externe norm. Je kunt ze aanpassen via **Instellingen**.
""")

elif page == "Route Potential Score":
    banner("Route Potential Score", "Business: Demand, Connectivity en Headroom · "
                                    "Non-business: Demand, Headroom, Vliegbelasting en Afstand")
    data = {t: read_table(t, DB) for t in TABLES}
    scores = get_scores(data)
    S = current_settings()
    WB, WN = S.w_business, S.w_non_business
    if S.to_dict() != DEFAULT_SETTINGS.to_dict():
        st.info("Je gebruikt aangepaste instellingen. Terug naar de bronwaarden kan via **Instellingen**.")
    show_weight_warnings()
    if scores.empty:
        st.info("Geen voorstellen gevonden in Proposal Investigation.")
    else:
        cols = st.columns(min(len(scores), 4))
        for i, r in scores.head(4).iterrows():
            cols[i].metric(f"#{i + 1} {r['route']} · {r['city'] or ''} · {r['segment']}",
                           f"{r['score']:.1f} / 100")

        st.subheader("Opbouw van de score")
        score_chart(scores)

        if not builtin_available():
            st.warning("De ingebouwde luchthavenlijst (assets/airports.csv) ontbreekt. Afstand en "
                       "vliegbelasting worden alleen berekend voor luchthavens in het tabblad Airports.")
        if scores["incomplete"].any():
            routes = ", ".join(scores.loc[scores["incomplete"], "route"])
            st.warning(f"Onvolledige gegevens voor {routes}: een ontbrekend onderdeel telt als 0 punten.")
        if scores["segment"].nunique() > 1:
            st.caption("Business- en non-business-routes worden met een andere formule berekend. "
                       "Vergelijk scores vooral binnen hetzelfde segment.")

        st.subheader("Details per route")
        show = scores[["route", "city", "segment", "carriers", "score", "demand", "connectivity", "headroom",
                       "tax_score", "distance_score", "catchment_pax", "transfer_potential",
                       "connectivity_basis", "max_choice_prob", "dominant_route", "distance_km",
                       "tax_eur", "tax_class", "dest_country", "coord_source"]]
        num = lambda k, f="%.1f": st.column_config.NumberColumn(SCORE_LABELS[k], format=f)
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            **SCORE_LABELS,
            "score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f"),
            "demand": num("demand"), "connectivity": num("connectivity"), "headroom": num("headroom"),
            "tax_score": num("tax_score"), "distance_score": num("distance_score"),
            "catchment_pax": num("catchment_pax", "%d"), "transfer_potential": num("transfer_potential", "%.2f"),
            "max_choice_prob": num("max_choice_prob", "%.2f"), "distance_km": num("distance_km", "%d"),
            "tax_eur": num("tax_eur", "€ %.2f"),
        })
        st.download_button("Download scores (CSV)",
                           scores.drop(columns="incomplete").rename(columns=SCORE_LABELS)
                           .to_csv(index=False).encode("utf-8"),
                           file_name="route_potential_score.csv", mime="text/csv")

        with st.expander("Hoe wordt de score berekend?", expanded=True):
            nl = lambda n: f"{n:,.0f}".replace(",", ".")
            bands = (f"t/m {nl(S.tax_limit_low)} km: € {S.tax_low:.2f} · t/m {nl(S.tax_limit_mid)} km: "
                     f"€ {S.tax_mid:.2f} · daarboven: € {S.tax_high:.2f}")
            st.markdown(f"""
De formule hangt af van het **PAX Type** in Proposal Investigation. De gewichten zijn afgeleid uit
de AHP-analyse van Koma e.a. (2025) [1]: de criteria die bij elk onderdeel horen zijn opgeteld en
daarna geschaald naar 100%. Aanpassen kan via **Instellingen**.

**Business:** Score = {WB['demand']:.3f} × Demand + {WB['connectivity']:.3f} × Connectivity + {WB['headroom']:.3f} × Market Headroom

**Non-business:** Score = {WN['demand']:.3f} × Demand + {WN['headroom']:.3f} × Market Headroom + {WN['tax']:.3f} × Vliegbelasting + {WN['distance']:.3f} × Afstand

- **Catchment Demand**: de som van *PAX from catchment* in Route Competitors voor alle routings naar de
  bestemming, gedeeld door die van het hoogste voorstel (dat krijgt 100).
- **Transfer Connectivity** (alleen business): het gemiddelde *Transfer Potential* over Mo t/m Su
  (zonder *AverageDay*) in Weighted Connectivity, voor de voorgestelde carrier(s) op die bestemming.
- **Market Headroom**: `min((100% − Max Choice Prob) × {S.headroom_factor:g}, 100)`. *Max Choice Prob* is de
  hoogste kans in Airport Choice voor routes naar de bestemming, voor het PAX-type van het voorstel.
- **Vliegbelasting** (alleen non-business): Nederlandse vliegbelasting {TAX_YEAR} per vertrekkende
  passagier ({bands}). € {S.tax_low:.2f} = 100 punten, € {S.tax_high:.2f} = 0 punten. EU-bestemmingen vallen
  wettelijk altijd in het lage tarief; voor andere landen bepaalt de berekende afstand de klasse.
- **Afstand** (alleen non-business): hemelsbrede afstand tussen vertrek- en aankomstluchthaven.
  {nl(S.dist_ideal_min)}–{nl(S.dist_ideal_max)} km = 100 punten; daarbuiten lineair aflopend tot 0 punten bij
  {nl(S.dist_zero_min)} km en {nl(S.dist_zero_max)} km.

Coördinaten komen uit het optionele tabblad *Airports* in je Excel (kolommen IATA, Latitude,
Longitude, en eventueel Country en Tax EUR). Staat een luchthaven daar niet in, dan gebruikt de app
een ingebouwde openbare luchthavenlijst (OurAirports).

Weighted Connectivity koppelt via de kolom *Destination*. Ontbreekt die in je Excel, dan hoort elk
blok dat met *AverageDay* begint bij het voorstel op dezelfde plek in Proposal Investigation.
""")
            for _, r in scores.iterrows():
                demand = f"Demand {fmt(r['catchment_pax'], ',.0f')} PAX → {fmt(r['demand'])}"
                head = (f"Headroom (100 − {fmt(r['max_choice_prob'], '.2f')}) × {S.headroom_factor:g} "
                        f"= {fmt(r['headroom'])}")
                if r["segment"] == "Business":
                    mid = (f"Connectivity {fmt(r['transfer_potential'], '.2f')} "
                           f"({r['connectivity_basis'] or 'geen data'})")
                    parts = f"{r['demand_pts']:.2f} + {r['connectivity_pts']:.2f} + {r['headroom_pts']:.2f}"
                    line = f"{demand} · {mid} · {head}"
                else:
                    extra = (f"Afstand {fmt(r['distance_km'], ',.0f')} km → {fmt(r['distance_score'])} · "
                             f"Belasting € {fmt(r['tax_eur'], '.2f')} ({r['tax_class']}) → {fmt(r['tax_score'])}")
                    parts = (f"{r['demand_pts']:.2f} + {r['headroom_pts']:.2f} + {r['tax_pts']:.2f} + "
                             f"{r['distance_pts']:.2f}")
                    line = f"{demand} · {head} · {extra}"
                st.markdown(f"**{r['route']}** ({r['segment']}): {line} → **{parts} = {r['score']:.1f}**")
            st.markdown(SOURCES_MD)

elif page == "Schiphol Leakage":
    banner("Schiphol Leakage", "Passagiers uit de GRQ-catchment die via Schiphol vliegen (True OD, one-way)")
    leak = read_table("schiphol_leakage", DB)
    source = st.session_state.get("leak_source") or "tabblad Schiphol Leakage in " + st.session_state.source
    if leak.empty:
        st.info("Er is geen leakage-data. Upload het Schiphol leakage-bestand in de zijbalk, of voeg een tabblad "
                "**Schiphol Leakage** toe aan je Excel.")
    else:
        st.caption(f"Bron: {source}. Schiphol Continu Onderzoek, alleen voor intern gebruik. Alleen bestemmingen "
                   "uit Proposal Investigation.")
        has_area = (leak["type"] == leakage.TYPE_AREA).any()
        use_area = st.toggle("Stadsgebied meenemen (bijv. LON-All airports) in plaats van de losse luchthaven",
                             value=st.session_state.get("leak_area", False), disabled=not has_area,
                             help="Standaard telt alleen de luchthaven zelf. Aan: voor bestemmingen in een stad "
                                  "met meerdere luchthavens telt het hele stadsgebied.")
        st.session_state.leak_area = use_area
        if not has_area:
            st.caption("Geen van de bestemmingen ligt in een stad met meerdere luchthavens in de data.")

        # Per bestemming en jaar één rij: stadsgebied als dat aan staat en bestaat, anders de luchthaven
        leak = leak.sort_values(["destination", "year", "type"])
        if use_area:
            area_keys = set(zip(leak.loc[leak["type"] == leakage.TYPE_AREA, "destination"],
                                leak.loc[leak["type"] == leakage.TYPE_AREA, "year"]))
            keep = leak.apply(lambda r: (r["type"] == leakage.TYPE_AREA) == ((r["destination"], r["year"]) in area_keys),
                              axis=1)
        else:
            keep = leak["type"] == leakage.TYPE_AIRPORT
        view = leak[keep].copy()

        years = sorted(view["year"].dropna().astype(int).unique())
        latest = years[-1] if years else None
        if latest:
            last = view[view["year"] == latest].set_index("destination")
            cols = st.columns(min(len(last), 4) or 1)
            for i, (code, r) in enumerate(last.head(4).iterrows()):
                prev = view[(view["destination"] == code) & (view["year"] < latest)].sort_values("year").tail(1)
                delta = None
                if len(prev) and prev["total_ow"].iloc[0]:
                    delta = f"{(r['total_ow'] / prev['total_ow'].iloc[0] - 1) * 100:+.0f}% t.o.v. {int(prev['year'].iloc[0])}"
                cols[i].metric(f"{code} · {latest}", f"{r['total_ow']:,.0f}".replace(",", "."), delta=delta)

        st.subheader("Totaal per jaar (one-way)")
        pivot = view.pivot_table(index="year", columns="destination", values="total_ow", aggfunc="sum")
        pivot.index = pivot.index.astype(str)
        st.line_chart(pivot, x_label="", y_label="Passagiers (one-way)",
                      color=LINE_PALETTE[: len(pivot.columns)])

        left, right = st.columns(2)
        with left:
            st.subheader("Business en leisure")
            year = st.selectbox("Jaar", years[::-1], key="leak_year")
            yv = view[view["year"] == year].set_index("destination")[["business_ow", "leisure_ow"]]
            st.bar_chart(yv.rename(columns={"business_ow": "Business", "leisure_ow": "Leisure"}),
                         stack=True, color=[CHART, "#B9B3E0" if not DARK else "#6E5FD0"], x_label="",
                         y_label="Passagiers (one-way)")
        with right:
            st.subheader("Aandeel business")
            share = (view.assign(share=view["business_ow"] / view["total_ow"] * 100)
                     .pivot_table(index="year", columns="destination", values="share"))
            share.index = share.index.astype(str)
            st.line_chart(share, x_label="", y_label="% business", color=LINE_PALETTE[: len(share.columns)])

        st.subheader("Gegevens")
        table_view = view.drop(columns="id")
        if table_view["note"].fillna("").astype(str).str.strip().eq("").all():
            table_view = table_view.drop(columns="note")
        st.dataframe(table_view, hide_index=True, width="stretch", column_config={
            **{k: v for k, v in labels("schiphol_leakage").items()},
            "year": st.column_config.NumberColumn("Year", format="%d"),
            "total_ow": st.column_config.NumberColumn("Total (OW)", format="%.0f"),
            "business_ow": st.column_config.NumberColumn("Business (OW)", format="%.0f"),
            "leisure_ow": st.column_config.NumberColumn("Leisure (OW)", format="%.0f"),
        })

        rep = st.session_state.get("leak_report")
        if rep:
            missing = {c: r["years_missing"] for c, r in rep.items() if r["years_missing"]}
            if missing:
                st.warning("Niet gevonden in het leakage-bestand: " + "; ".join(
                    f"{c} ({', '.join(map(str, y))})" for c, y in missing.items()))
        props = read_table("proposal_investigation", DB)["arrival"].dropna().str.upper().unique()
        absent = sorted(set(props) - set(view["destination"]))
        if absent:
            st.caption("Geen leakage-data voor: " + ", ".join(absent))

elif page == "Historische vergelijking":
    import altair as alt
    banner("Historische vergelijking", "MKmetric-voorspelling naast de werkelijke passagiersaantallen van GRQ")
    hist = read_table("historic_grq", DB)
    props = read_table("proposal_investigation", DB).dropna(subset=["arrival"])
    lf = read_table("estimated_loadfactors", DB)
    leak = read_table("schiphol_leakage", DB)
    source = st.session_state.get("hist_source") or "tabblad Historic GRQ in " + st.session_state.source
    if hist.empty:
        st.info("Er is geen historische data. Upload de historische GRQ-data in de zijbalk, of voeg een tabblad "
                "**Historic GRQ** toe aan je Excel.")
    else:
        st.caption(f"Bron historisch: {source}. Alleen bestemmingen uit Proposal Investigation. "
                   "Voorspelling: tabblad Estimated Loadfactors (MKmetric).")

        def codes_in(route) -> set:
            return set(re.findall(r"\b[A-Z]{3}\b", str(route or "").upper()))

        rows = []
        for _, p in props.drop_duplicates("arrival").iterrows():
            code = str(p["arrival"]).strip().upper()
            h = hist[hist["destination"] == code].dropna(subset=["pax"]).sort_values("year")
            f = lf[lf["route"].map(lambda r: code in codes_in(r))]
            fr = f.iloc[0] if len(f) else None
            pre = h[h["year"] <= 2019]
            peak = h.loc[h["pax"].idxmax()] if len(h) else None
            lk = leak[(leak["destination"] == code) & (leak["type"] == leakage.TYPE_AIRPORT)].sort_values("year")
            rows.append({
                "destination": code, "city": p.get("city"), "pax_type": p.get("pax_type"),
                "forecast_pax": None if fr is None else fr["all_pax"],
                "forecast_local": None if fr is None else fr["local_pax"],
                "forecast_slf": None if fr is None else fr["slf_pct"],
                "forecast_flights": None if fr is None else fr["flights"],
                "hist_years": f"{int(h['year'].min())}–{int(h['year'].max())} ({len(h)} jaar)" if len(h) else None,
                "hist_peak": None if peak is None else peak["pax"],
                "hist_peak_year": None if peak is None else int(peak["year"]),
                "hist_avg": h["pax"].mean() if len(h) else None,
                "hist_last_pre_covid": pre["pax"].iloc[-1] if len(pre) else None,
                "hist_ex_transit_peak": h["pax_ex_transit"].max() if len(h) else None,
                "hist_lf": (h["load_factor"].dropna() * 100).mean() if h["load_factor"].notna().any() else None,
                "leak_latest": lk["total_ow"].iloc[-1] if len(lk) else None,
                "leak_year": int(lk["year"].iloc[-1]) if len(lk) else None,
            })
        comp = pd.DataFrame(rows)
        comp["ratio_peak"] = comp["forecast_pax"] / comp["hist_peak"] * 100

        cols = st.columns(min(len(comp), 4) or 1)
        for i, r in comp.head(4).iterrows():
            if pd.notna(r["hist_peak"]) and pd.notna(r["forecast_pax"]):
                delta = f"{r['forecast_pax'] / r['hist_peak'] * 100 - 100:+.0f}% t.o.v. piek {int(r['hist_peak_year'])}"
                cols[i].metric(f"{r['destination']} · voorspelling", f"{r['forecast_pax']:,.0f}".replace(",", "."),
                               delta=delta, delta_color="off")
            elif pd.notna(r["forecast_pax"]):
                cols[i].metric(f"{r['destination']} · voorspelling (geen historische data)",
                               f"{r['forecast_pax']:,.0f}".replace(",", "."))

        st.subheader("Passagiers per jaar: historisch en voorspeld")
        h_plot = hist[hist["destination"].isin(comp["destination"])].dropna(subset=["pax"])
        if len(h_plot):
            colors = LINE_PALETTE[: comp["destination"].nunique()]
            scale = alt.Scale(domain=list(comp["destination"]), range=colors)
            lines = alt.Chart(h_plot).mark_line(point=True).encode(
                x=alt.X("year:Q", title=None, axis=alt.Axis(format="d", tickMinStep=1),
                        scale=alt.Scale(zero=False)), y=alt.Y("pax:Q", title="Passagiers per jaar"),
                color=alt.Color("destination:N", scale=scale, title="Bestemming"),
                tooltip=["destination", "year", alt.Tooltip("pax:Q", format=",.0f", title="Pax incl. transit")])
            fc = comp.dropna(subset=["forecast_pax"])
            rules = alt.Chart(fc).mark_rule(strokeDash=[6, 4], strokeWidth=2).encode(
                y="forecast_pax:Q", color=alt.Color("destination:N", scale=scale),
                tooltip=["destination", alt.Tooltip("forecast_pax:Q", format=",.0f", title="Voorspelling MKmetric")])
            st.altair_chart((lines + rules).properties(height=360), use_container_width=True)
            st.caption("Doorgetrokken lijn: werkelijke passagiers GRQ (incl. transit). "
                       "Stippellijn: voorspelling MKmetric (All pax, Estimated Loadfactors).")

        st.subheader("Vergelijking per bestemming")
        st.dataframe(comp.dropna(axis=1, how="all"), hide_index=True, width="stretch", column_config={
            "destination": "Bestemming", "city": "City", "pax_type": "PAX Type",
            "forecast_pax": st.column_config.NumberColumn("Voorspelling pax", format="%d"),
            "forecast_local": st.column_config.NumberColumn("Voorspelling local", format="%d"),
            "forecast_slf": st.column_config.NumberColumn("Voorspelling SLF %", format="%.1f"),
            "forecast_flights": st.column_config.NumberColumn("Voorspelling vluchten", format="%d"),
            "hist_years": "Historische jaren",
            "hist_peak": st.column_config.NumberColumn("Historisch piek", format="%d"),
            "hist_peak_year": st.column_config.NumberColumn("Piekjaar", format="%d"),
            "hist_avg": st.column_config.NumberColumn("Historisch gemiddeld", format="%d"),
            "hist_last_pre_covid": st.column_config.NumberColumn("Laatste t/m 2019", format="%d"),
            "hist_ex_transit_peak": st.column_config.NumberColumn("Piek ex transit", format="%d"),
            "hist_lf": st.column_config.NumberColumn("Historisch LF %", format="%.1f"),
            "leak_latest": st.column_config.NumberColumn("Schiphol-leakage", format="%d"),
            "leak_year": st.column_config.NumberColumn("Leakage-jaar", format="%d"),
            "ratio_peak": st.column_config.NumberColumn("Voorspelling / piek %", format="%.0f"),
        })
        no_hist = comp.loc[comp["hist_peak"].isna(), "destination"].tolist()
        if no_hist:
            st.info("Geen historische data voor: " + ", ".join(no_hist) + ".")

        with st.expander("Waar moet je op letten bij deze vergelijking?"):
            st.markdown("""
- **Definities verschillen.** Historisch zijn de werkelijke passagiers van GRQ op de route
  (*Pax incl. transit*, alle richtingen samen). De voorspelling is *All pax* uit MKmetric
  (Estimated Loadfactors). Controleer of beide over dezelfde periode en dezelfde richtingen gaan.
- **Transit is iets anders dan transfer.** Transit-passagiers blijven aan boord bij een tussenstop.
  MKmetric's *Transfer pax* stappen over op een andere vlucht. Vergelijk daarom *Piek ex transit*
  met *Voorspelling local*.
- **Andere omstandigheden.** De historische cijfers horen bij een andere maatschappij, een ander
  toestel, een andere frequentie en een ander seizoen. 2020 en 2021 zijn door COVID niet representatief.
- **Schiphol-leakage** laat zien hoeveel passagiers uit de catchment nu via Schiphol naar deze
  bestemming vliegen (one-way). Dat is de markt die GRQ zou kunnen terugwinnen.
""")

        st.subheader("Historische gegevens")
        hist_view = hist[hist["destination"].isin(comp["destination"])].drop(columns="id").dropna(axis=1, how="all")
        st.dataframe(hist_view, hide_index=True,
                     width="stretch", column_config={
                         **labels("historic_grq"),
                         "year": st.column_config.NumberColumn("Year", format="%d"),
                         "pax": st.column_config.NumberColumn("Pax incl. transit", format="%d"),
                         "pax_ex_transit": st.column_config.NumberColumn("Pax ex transit", format="%d"),
                         "transit": st.column_config.NumberColumn("Transit", format="%d"),
                         "flights": st.column_config.NumberColumn("Flights", format="%d"),
                         "load_factor": st.column_config.NumberColumn("Load factor", format="%.3f"),
                     })

elif page == "Tabellen":
    table = st.sidebar.selectbox("Tabel", list(TABLES), format_func=lambda t: TABLES[t]["title"])
    banner(TABLES[table]["title"], st.session_state.source)
    df = read_table(table, DB)

    tab_view, tab_edit = st.tabs(["Bekijken", "Bewerken"])

    with tab_view:
        shown = filter_frame(table, df, key=table)
        st.caption(f"{len(shown)} van {len(df)} rijen")
        st.dataframe(shown, column_config=column_config(table), hide_index=True, width="stretch")
        st.download_button("Download als CSV", shown.drop(columns="id").to_csv(index=False).encode("utf-8"),
                           file_name=f"{table}.csv", mime="text/csv")
        num_cols = [c for c, t in col_types(table).items() if t in ("int", "real")]
        if num_cols and len(shown):
            with st.expander("Statistieken"):
                st.dataframe(shown[num_cols].rename(columns=labels(table)).describe().T, width="stretch")

    with tab_edit:
        st.caption("Je bewerkt de gegevens uit je upload. Wijzigingen zijn alleen voor jou zichtbaar; "
                   "download ze via Export.")
        st.caption("Klik in een cel om te wijzigen. Rijen toevoegen kan onderaan; "
                   "verwijderen door rijen te selecteren en op het prullenbakje te klikken.")
        edited = st.data_editor(df, column_config=column_config(table), num_rows="dynamic",
                                hide_index=True, width="stretch", key=f"editor_{table}_{DB.name}")
        if st.button("Wijzigingen opslaan", type="primary"):
            write_table(table, edited.drop(columns="id", errors="ignore"), DB)
            st.toast("Opgeslagen")
            st.rerun()

elif page == "SQL-query":
    banner("SQL-query", "Alleen-lezen query's op de actieve gegevens")
    st.caption("Tabellen: " + ", ".join(f"`{t}`" for t in TABLES))
    with st.expander("Kolommen per tabel"):
        for t, spec in TABLES.items():
            st.markdown(f"**{t}**: " + ", ".join(f"`{c[1]}`" for c in spec["columns"]))
    example = ("SELECT routing, frequency_per_week, pax_from_catchment\n"
               "FROM route_competitors\nWHERE routing LIKE '%AGP%'\n"
               "ORDER BY pax_from_catchment DESC\nLIMIT 10;")
    sql = st.text_area("Query", example, height=160)
    if st.button("Uitvoeren", type="primary"):
        try:
            result = run_select(sql, DB)
            st.caption(f"{len(result)} rijen")
            st.dataframe(result, hide_index=True, width="stretch")
            st.download_button("Download resultaat (CSV)", result.to_csv(index=False).encode("utf-8"),
                               file_name="query.csv", mime="text/csv")
        except Exception as e:
            st.error(f"Fout in query: {e}")

elif page == "Instellingen":
    banner("Instellingen", "Gewichten en parameters van de Route Potential Score")
    S = current_settings()
    D = DEFAULT_SETTINGS
    st.write("Standaard staan hier de waarden uit de bronnen. Wijzigingen gelden alleen in jouw sessie; "
             "na het sluiten van het tabblad staan de bronwaarden weer klaar.")
    show_weight_warnings()

    def pct(label, value, default, key, help_text=None):
        return st.number_input(label, 0.0, 100.0, round(value * 100, 1), 0.1, format="%.1f", key=key,
                               help=(help_text + " · " if help_text else "") + f"Bronwaarde: {default * 100:.1f}%")

    with st.form("settings_form"):
        st.subheader("Gewichten business")
        st.caption("Bron: Koma e.a. (2025) [1]. Demand 22,6 · Connectivity 20,8 · Headroom 9,0 → gedeeld door 52,4.")
        c = st.columns(3)
        with c[0]:
            b_dem = pct("Demand (%)", S.w_business["demand"], D.w_business["demand"], "b_dem",
                        "bevolking, inkomen, toerisme, economy- en business-passagiers")
        with c[1]:
            b_con = pct("Connectivity (%)", S.w_business["connectivity"], D.w_business["connectivity"], "b_con",
                        "overstappende passagiers")
        with c[2]:
            b_hea = pct("Headroom (%)", S.w_business["headroom"], D.w_business["headroom"], "b_hea",
                        "ticketprijs, aantal en frequentie van concurrenten")
        st.caption(f"Totaal: **{b_dem + b_con + b_hea:.1f}%**")

        st.subheader("Gewichten non-business")
        st.caption("Bron: Koma e.a. (2025) [1]. Demand 22,6 · Headroom 9,0 · Routekosten 11,6 · "
                   "Afstand × brandstof 31,4 → gedeeld door 74,6.")
        c = st.columns(4)
        with c[0]:
            n_dem = pct("Demand (%)", S.w_non_business["demand"], D.w_non_business["demand"], "n_dem")
        with c[1]:
            n_hea = pct("Headroom (%)", S.w_non_business["headroom"], D.w_non_business["headroom"], "n_hea")
        with c[2]:
            n_tax = pct("Vliegbelasting (%)", S.w_non_business["tax"], D.w_non_business["tax"], "n_tax",
                        "routekosten in [1]")
        with c[3]:
            n_dis = pct("Afstand (%)", S.w_non_business["distance"], D.w_non_business["distance"], "n_dis",
                        "afstand × brandstof in [1]")
        st.caption(f"Totaal: **{n_dem + n_hea + n_tax + n_dis:.1f}%**")

        st.subheader("Market Headroom")
        h_fac = st.number_input("Factor in min((100% − Max Choice Prob) × factor, 100)", 0.1, 20.0,
                                float(S.headroom_factor), 0.1, help=f"Bronwaarde: {D.headroom_factor:g} "
                                "(uit de oorspronkelijke opdracht, geen externe bron)")

        st.subheader(f"Vliegbelasting ({TAX_YEAR})")
        st.caption("Bron: Ondernemersplein (Rijksoverheid) [3].")
        c = st.columns(5)
        t_l1 = c[0].number_input("Grens laag (km)", 0.0, 20000.0, float(S.tax_limit_low), 100.0, format="%.0f")
        t_l2 = c[1].number_input("Grens midden (km)", 0.0, 20000.0, float(S.tax_limit_mid), 100.0, format="%.0f")
        t_lo = c[2].number_input("Tarief laag (€)", 0.0, 500.0, float(S.tax_low), 0.01, format="%.2f")
        t_mi = c[3].number_input("Tarief midden (€)", 0.0, 500.0, float(S.tax_mid), 0.01, format="%.2f")
        t_hi = c[4].number_input("Tarief hoog (€)", 0.0, 500.0, float(S.tax_high), 0.01, format="%.2f")

        st.subheader("Afstand (non-business)")
        st.caption("Eigen aanname, geen externe bron. Tussen de ideale grenzen 100 punten, daarbuiten "
                   "lineair aflopend tot 0 punten.")
        c = st.columns(4)
        d_z1 = c[0].number_input("0 punten onder (km)", 0.0, 20000.0, float(S.dist_zero_min), 100.0, format="%.0f")
        d_i1 = c[1].number_input("Ideaal vanaf (km)", 0.0, 20000.0, float(S.dist_ideal_min), 100.0, format="%.0f")
        d_i2 = c[2].number_input("Ideaal tot (km)", 0.0, 20000.0, float(S.dist_ideal_max), 100.0, format="%.0f")
        d_z2 = c[3].number_input("0 punten boven (km)", 0.0, 20000.0, float(S.dist_zero_max), 100.0, format="%.0f")

        st.subheader("Haalbaarheid (drempels)")
        st.caption("Eigen aannames, geen externe bron. Bepalen het oordeel op de pagina Haalbaarheid.")
        c = st.columns(4)
        f_sg = c[0].number_input("Score voldoende vanaf", 0.0, 100.0, float(S.feas_score_good), 1.0, format="%.0f")
        f_sm = c[1].number_input("Score niet feasible onder", 0.0, 100.0, float(S.feas_score_min), 1.0, format="%.0f")
        f_lg = c[2].number_input("SLF voldoende vanaf (%)", 0.0, 200.0, float(S.feas_slf_good), 1.0, format="%.0f")
        f_lm = c[3].number_input("SLF niet feasible onder (%)", 0.0, 200.0, float(S.feas_slf_min), 1.0, format="%.0f")
        c = st.columns(4)
        f_hl = c[0].number_input("Historisch conservatief onder (%)", 0.0, 1000.0, float(S.feas_hist_low), 5.0, format="%.0f")
        f_hh = c[1].number_input("Historisch optimistisch boven (%)", 0.0, 1000.0, float(S.feas_hist_high), 5.0, format="%.0f")
        f_hm = c[2].number_input("Headroom minimaal", 0.0, 100.0, float(S.feas_headroom_min), 1.0, format="%.0f")

        c = st.columns([1, 2, 3])
        save = c[0].form_submit_button("Opslaan", type="primary")
        save_scaled = c[1].form_submit_button("Opslaan en schalen naar 100%")

    if save or save_scaled:
        errors = []
        bw = {"demand": b_dem, "connectivity": b_con, "headroom": b_hea}
        nw = {"demand": n_dem, "headroom": n_hea, "tax": n_tax, "distance": n_dis}
        for name, w in (("Business", bw), ("Non-business", nw)):
            total = sum(w.values())
            if total <= 0:
                errors.append(f"{name}: de gewichten zijn samen 0%.")
        if not t_l1 < t_l2:
            errors.append("Vliegbelasting: de grens voor laag moet kleiner zijn dan de grens voor midden.")
        if not t_lo <= t_mi <= t_hi:
            errors.append("Vliegbelasting: de tarieven moeten oplopen (laag ≤ midden ≤ hoog).")
        if not f_sm <= f_sg:
            errors.append("Haalbaarheid: 'score niet feasible onder' moet ≤ 'score voldoende vanaf' zijn.")
        if not f_lm <= f_lg:
            errors.append("Haalbaarheid: 'SLF niet feasible onder' moet ≤ 'SLF voldoende vanaf' zijn.")
        if not f_hl <= f_hh:
            errors.append("Haalbaarheid: de historische ondergrens moet ≤ de bovengrens zijn.")
        if not d_z1 < d_i1 <= d_i2 < d_z2:
            errors.append("Afstand: de grenzen moeten oplopen (0 punten onder < ideaal vanaf ≤ ideaal tot "
                          "< 0 punten boven).")
        if errors:
            for e in errors:
                st.error(e)
        else:
            if save_scaled:
                norm = lambda w: {k: v / sum(w.values()) for k, v in w.items()}
            else:  # precies zo opslaan als ingevuld, ook als het totaal geen 100% is
                norm = lambda w: {k: v / 100 for k, v in w.items()}
            st.session_state.settings = Settings(
                w_business=norm(bw), w_non_business=norm(nw), headroom_factor=h_fac,
                tax_limit_low=t_l1, tax_limit_mid=t_l2, tax_low=t_lo, tax_mid=t_mi, tax_high=t_hi,
                dist_ideal_min=d_i1, dist_ideal_max=d_i2, dist_zero_min=d_z1, dist_zero_max=d_z2,
                feas_score_good=f_sg, feas_score_min=f_sm, feas_slf_good=f_lg, feas_slf_min=f_lm,
                feas_hist_low=f_hl, feas_hist_high=f_hh, feas_headroom_min=f_hm,
            ).to_dict()
            st.toast("Instellingen opgeslagen")
            st.rerun()

    if st.button("Terug naar bronwaarden"):
        st.session_state.settings = DEFAULT_SETTINGS.to_dict()
        for k in ["b_dem", "b_con", "b_hea", "n_dem", "n_hea", "n_tax", "n_dis"]:
            st.session_state.pop(k, None)
        st.rerun()

    with st.expander("Hoe zijn de gewichten afgeleid?"):
        st.markdown("""
Koma e.a. (2025) lieten negen experts van Turkish Airlines criteria voor nieuwe routes paarsgewijs
vergelijken (AHP). De globale gewichten die bij de onderdelen van dit model horen:

| Onderdeel | Criteria in de bron | Gewicht |
|---|---|---|
| Demand | bevolking 2,1 + inkomen 5,4 + toerisme 7,5 + economy 4,3 + business 3,3 | 22,6% |
| Connectivity | overstappende passagiers | 20,8% |
| Headroom | ticketprijs 1,2 + aantal concurrenten 2,3 + frequentie concurrenten 5,6 | 9,0% |
| Vliegbelasting | routekosten | 11,6% |
| Afstand | afstand × brandstof | 31,4% |

Criteria die niet in de formule zitten (vracht 4,6%) vallen weg. De rest wordt per formule gedeeld
door het totaal, zodat de gewichten samen 100% zijn.

**Kanttekeningen:** de bron gaat over een netwerkmaatschappij met een hub, waar overstappers
zwaarder wegen dan op een regionale luchthaven. Afstand is in de bron een kostenpost (korter is
goedkoper); in dit model geldt een ideale bandbreedte.
""")
        st.markdown(SOURCES_MD)

elif page == "Export":
    banner("Export", st.session_state.source)
    data = {t: read_table(t, DB) for t in TABLES}
    st.write("Download de actieve gegevens, inclusief je wijzigingen.")
    c1, c2 = st.columns(2)
    excel = to_excel_bytes(data)
    scores = get_scores(data)
    if len(scores):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(excel))
        ws = wb.create_sheet("Route Potential Score")
        out = scores.drop(columns="incomplete").rename(columns=SCORE_LABELS)
        ws.append(list(out.columns))
        for row in out.itertuples(index=False):
            ws.append([None if pd.isna(v) else v for v in row])
        ws3 = wb.create_sheet("Haalbaarheid")
        ws3.append(["Route", "City", "Segment", "Oordeel", "Score", "SLF %", "Pax (MKmetric)", "Toets",
                    "Resultaat", "Toelichting", "Wat is nodig"])
        for r in feasibility.assess(scores, data["estimated_loadfactors"], data["historic_grq"],
                                    data["schiphol_leakage"], current_settings()):
            for j, (name, res, txt) in enumerate(r["checks"]):
                ws3.append([r["route"], r["city"], r["segment"], r["verdict"], r["score"], r["slf"], r["all_pax"],
                            name, res, txt, r["advice"] if j == 0 else None])
        ws2 = wb.create_sheet("Instellingen score")
        S = current_settings()
        ws2.append(["Instelling", "Waarde", "Bron"])
        src1, src3 = "Koma e.a. (2025), doi.org/10.1108/JM2-07-2024-0222", "Ondernemersplein, vliegbelasting 2027"
        for k, v in S.w_business.items():
            ws2.append([f"Gewicht business: {k} (%)", round(v * 100, 2), src1])
        for k, v in S.w_non_business.items():
            ws2.append([f"Gewicht non-business: {k} (%)", round(v * 100, 2), src1])
        ws2.append(["Headroom-factor", S.headroom_factor, "Oorspronkelijke opdracht"])
        for label, v in [("Belasting grens laag (km)", S.tax_limit_low), ("Belasting grens midden (km)", S.tax_limit_mid),
                         ("Tarief laag (EUR)", S.tax_low), ("Tarief midden (EUR)", S.tax_mid),
                         ("Tarief hoog (EUR)", S.tax_high)]:
            ws2.append([label, v, src3])
        for label, v in [("Afstand 0 punten onder (km)", S.dist_zero_min), ("Afstand ideaal vanaf (km)", S.dist_ideal_min),
                         ("Afstand ideaal tot (km)", S.dist_ideal_max), ("Afstand 0 punten boven (km)", S.dist_zero_max)]:
            ws2.append([label, v, "Eigen aanname"])
        if S.to_dict() != DEFAULT_SETTINGS.to_dict():
            ws2.append([])
            ws2.append(["Let op: aangepaste instellingen, afwijkend van de bronwaarden."])
        buf = io.BytesIO(); wb.save(buf); excel = buf.getvalue()
    c1.download_button("Download alles als Excel", excel, file_name="grq-export.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary")
    c2.download_button("Download database (grq.db)", Path(DB).read_bytes(), file_name="grq.db",
                       mime="application/octet-stream")
    st.caption("De Excel-export heeft dezelfde tabbladen als het origineel, dus je kunt hem later "
               "weer uploaden.")
