"""
GRQ Route Database - Streamlit-app in HvA-huisstijl

Start lokaal met:  streamlit run app.py
"""

import io
import tempfile
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

import build_db
from db import read_table, run_select, write_table
from schema import TABLES, col_types, labels
from scoring import (DIST_IDEAL_MAX, DIST_IDEAL_MIN, DIST_ZERO_MAX, DIST_ZERO_MIN, HEADROOM_FACTOR, TAX_BANDS,
                     TAX_MAX, TAX_MIN, TAX_YEAR, WEIGHTS_BUSINESS, WEIGHTS_NON_BUSINESS, builtin_available,
                     compute_scores)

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
""" + "\n".join(f"   - **{spec['sheet']}**" + (" (optioneel: eigen coördinaten en tarieven)" if spec.get("optional") else "")
                for spec in TABLES.values()) + """

Twijfel je over de kolomkoppen? Download dan het **lege sjabloon** in de zijbalk.

Je gegevens blijven alleen in jouw sessie. Verwijder je het bestand uit de uploader of sluit je
het tabblad, dan is alles weer leeg.
""")
    st.stop()

DB = Path(DB)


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


def get_scores(data: dict) -> pd.DataFrame:
    return compute_scores(data["proposal_investigation"], data["route_competitors"],
                          data["weighted_connectivity"], data["airport_choice"], data.get("airports"))


WB, WN = WEIGHTS_BUSINESS, WEIGHTS_NON_BUSINESS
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
page = st.sidebar.radio("Pagina", ["Overzicht", "Route Potential Score", "Tabellen", "SQL-query", "Export"],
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

    cols = st.columns(3)
    shown_tables = [(t, df) for t, df in data.items() if not (TABLES[t].get("optional") and df.empty)]
    for i, (t, df) in enumerate(shown_tables):
        cols[i % 3].metric(TABLES[t]["title"], f"{len(df)} rijen")

    scores = get_scores(data)
    if len(scores):
        st.subheader("Route Potential Score")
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

elif page == "Route Potential Score":
    banner("Route Potential Score", "Business: Demand, Connectivity en Headroom · "
                                    "Non-business: Demand, Headroom, Vliegbelasting en Afstand")
    data = {t: read_table(t, DB) for t in TABLES}
    scores = get_scores(data)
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
            bands = " · ".join(
                f"t/m {lim:,.0f} km: € {rate:.2f}".replace(",", ".") if lim != float("inf")
                else f"daarboven: € {rate:.2f}" for lim, rate in TAX_BANDS)
            nl = lambda n: f"{n:,}".replace(",", ".")
            st.markdown(f"""
De formule hangt af van het **PAX Type** in Proposal Investigation.

**Business:** Score = {WB['demand']:.2f} × Demand + {WB['connectivity']:.2f} × Connectivity + {WB['headroom']:.2f} × Market Headroom

**Non-business:** Score = {WN['demand']:.2f} × Demand + {WN['headroom']:.2f} × Market Headroom + {WN['tax']:.2f} × Vliegbelasting + {WN['distance']:.2f} × Afstand

- **Catchment Demand**: de som van *PAX from catchment* in Route Competitors voor alle routings naar de
  bestemming, gedeeld door die van het hoogste voorstel (dat krijgt 100).
- **Transfer Connectivity** (alleen business): het gemiddelde *Transfer Potential* over Mo t/m Su
  (zonder *AverageDay*) in Weighted Connectivity, voor de voorgestelde carrier(s) op die bestemming.
- **Market Headroom**: `min((100% − Max Choice Prob) × {HEADROOM_FACTOR}, 100)`. *Max Choice Prob* is de
  hoogste kans in Airport Choice voor routes naar de bestemming, voor het PAX-type van het voorstel.
- **Vliegbelasting** (alleen non-business): Nederlandse vliegbelasting {TAX_YEAR} per vertrekkende
  passagier ({bands}). € {TAX_MIN:.2f} = 100 punten, € {TAX_MAX:.2f} = 0 punten. EU-bestemmingen vallen
  wettelijk altijd in het lage tarief; voor andere landen bepaalt de berekende afstand de klasse.
- **Afstand** (alleen non-business): hemelsbrede afstand tussen vertrek- en aankomstluchthaven.
  {nl(DIST_IDEAL_MIN)}–{nl(DIST_IDEAL_MAX)} km = 100 punten; daarbuiten lineair aflopend tot 0 punten bij
  {nl(DIST_ZERO_MIN)} km en {nl(DIST_ZERO_MAX)} km.

Coördinaten komen uit het optionele tabblad *Airports* in je Excel (kolommen IATA, Latitude,
Longitude, en eventueel Country en Tax EUR). Staat een luchthaven daar niet in, dan gebruikt de app
een ingebouwde openbare luchthavenlijst (OurAirports).

Weighted Connectivity koppelt via de kolom *Destination*. Ontbreekt die in je Excel, dan hoort elk
blok dat met *AverageDay* begint bij het voorstel op dezelfde plek in Proposal Investigation.
""")
            for _, r in scores.iterrows():
                demand = f"Demand {fmt(r['catchment_pax'], ',.0f')} PAX → {fmt(r['demand'])}"
                head = (f"Headroom (100 − {fmt(r['max_choice_prob'], '.2f')}) × {HEADROOM_FACTOR} "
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
        buf = io.BytesIO(); wb.save(buf); excel = buf.getvalue()
    c1.download_button("Download alles als Excel", excel, file_name="grq-export.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary")
    c2.download_button("Download database (grq.db)", Path(DB).read_bytes(), file_name="grq.db",
                       mime="application/octet-stream")
    st.caption("De Excel-export heeft dezelfde tabbladen als het origineel, dus je kunt hem later "
               "weer uploaden.")
