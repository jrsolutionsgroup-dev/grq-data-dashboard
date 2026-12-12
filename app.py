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
from db import DB_PATH, read_table, run_select, write_table
from schema import TABLES, col_types, labels
from scoring import HEADROOM_FACTOR, WEIGHTS, compute_scores

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"
TEMPLATE_XLSX = ROOT / "data" / "test-grq.xlsx"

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


# ---------- gegevensbron (standaard of eigen upload) ----------

if not DB_PATH.exists():
    build_db.build()

if "db_path" not in st.session_state:
    st.session_state.db_path = DB_PATH
    st.session_state.source = "Standaarddata (test-grq.xlsx)"
    st.session_state.report = None

st.sidebar.markdown("### Gegevensbron")
uploaded = st.sidebar.file_uploader("Upload je eigen Excel-bestand", type=["xlsx"], key="upload")
if uploaded is not None and st.session_state.get("upload_id") != uploaded.file_id:
    try:
        tmp_dir = Path(tempfile.gettempdir()) / "grq_sessions"
        tmp_dir.mkdir(exist_ok=True)
        session_db = tmp_dir / f"{uuid.uuid4().hex}.db"
        report = build_db.build(io.BytesIO(uploaded.getvalue()), session_db)
        st.session_state.update(db_path=session_db, source=uploaded.name, report=report,
                                upload_id=uploaded.file_id)
    except Exception as e:
        st.sidebar.error(f"Kon het bestand niet inlezen: {e}")

using_upload = st.session_state.db_path != DB_PATH
st.sidebar.caption(f"Actief: **{st.session_state.source}**")
if using_upload:
    if st.sidebar.button("Terug naar standaarddata"):
        st.session_state.update(db_path=DB_PATH, source="Standaarddata (test-grq.xlsx)", report=None,
                                upload_id=None)
        st.rerun()
st.sidebar.download_button("Download voorbeeld-Excel", TEMPLATE_XLSX.read_bytes(),
                           file_name="voorbeeld-grq.xlsx",
                           help="Gebruik dit bestand als sjabloon: zelfde tabbladen en kolomkoppen.")

DB = st.session_state.db_path


# ---------- hulpfuncties ----------

def can_edit() -> bool:
    """Eigen upload: altijd bewerkbaar. Standaarddata: alleen met wachtwoord (als dat is ingesteld)."""
    if using_upload:
        return True
    try:
        password = st.secrets.get("edit_password", "")
    except Exception:
        password = ""
    if not password or st.session_state.get("edit_ok"):
        return True
    entered = st.sidebar.text_input("Wachtwoord om standaarddata te bewerken", type="password")
    if entered and entered == password:
        st.session_state["edit_ok"] = True
        return True
    if entered:
        st.sidebar.error("Onjuist wachtwoord")
    return False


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
                          data["weighted_connectivity"], data["airport_choice"])


SCORE_COLORS = ["#A99BFF", "#6E5FD0", "#3B2F8A"] if DARK else [HVA_PAARS, "#7A6FC0", "#B9B3E0"]
SCORE_LABELS = {"route": "Route", "city": "City", "pax_type": "PAX Type", "carriers": "Carrier(s)",
                "score": "Score", "demand": "Demand (0-100)", "connectivity": "Connectivity (0-100)",
                "headroom": "Headroom (0-100)", "catchment_pax": "PAX from catchment",
                "transfer_potential": "Gem. Transfer Potential", "connectivity_basis": "Op basis van",
                "max_choice_prob": "Max Choice Prob %", "dominant_route": "Dominante route",
                "demand_pts": "Demand-punten", "connectivity_pts": "Connectivity-punten",
                "headroom_pts": "Headroom-punten"}


def score_chart(scores: pd.DataFrame) -> None:
    chart = scores.set_index("route")[["demand_pts", "connectivity_pts", "headroom_pts"]].rename(columns={
        "demand_pts": f"Demand ({WEIGHTS['demand']:.0%})",
        "connectivity_pts": f"Connectivity ({WEIGHTS['connectivity']:.0%})",
        "headroom_pts": f"Market Headroom ({WEIGHTS['headroom']:.0%})"})
    st.bar_chart(chart, horizontal=True, stack=True, color=SCORE_COLORS, x_label="",
                 y_label="Punten (max 100)", height=80 + 60 * len(chart))


# ---------- navigatie ----------

st.sidebar.markdown("### Navigatie")
page = st.sidebar.radio("Pagina", ["Overzicht", "Route Potential Score", "Tabellen", "SQL-query", "Export"],
                        label_visibility="collapsed")
editable = can_edit()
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
        st.warning(msg + "Deze onderdelen blijven leeg. Vergelijk je bestand met de voorbeeld-Excel.")
    else:
        st.success(f"{st.session_state.source} is ingelezen.")


# ---------- pagina's ----------

if page == "Overzicht":
    banner("GRQ Route Database", f"Route-analyse Groningen Airport Eelde · {st.session_state.source}")
    data = {t: read_table(t, DB) for t in TABLES}

    cols = st.columns(3)
    for i, (t, df) in enumerate(data.items()):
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
    banner("Route Potential Score", "Score = 0.45 × Demand + 0.35 × Connectivity + 0.20 × Market Headroom")
    data = {t: read_table(t, DB) for t in TABLES}
    scores = get_scores(data)
    if scores.empty:
        st.info("Geen voorstellen gevonden in Proposal Investigation.")
    else:
        cols = st.columns(min(len(scores), 4))
        for i, r in scores.head(4).iterrows():
            cols[i].metric(f"#{i + 1} {r['route']} · {r['city'] or ''}", f"{r['score']:.1f} / 100")

        st.subheader("Opbouw van de score")
        score_chart(scores)

        if scores["incomplete"].any():
            routes = ", ".join(scores.loc[scores["incomplete"], "route"])
            st.warning(f"Onvolledige gegevens voor {routes}: een ontbrekend onderdeel telt als 0 punten.")

        st.subheader("Details per route")
        show = scores[["route", "city", "pax_type", "carriers", "score", "demand", "connectivity", "headroom",
                       "catchment_pax", "transfer_potential", "connectivity_basis", "max_choice_prob",
                       "dominant_route"]]
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            **{k: v for k, v in SCORE_LABELS.items()},
            "score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f"),
            "demand": st.column_config.NumberColumn(SCORE_LABELS["demand"], format="%.1f"),
            "connectivity": st.column_config.NumberColumn(SCORE_LABELS["connectivity"], format="%.1f"),
            "headroom": st.column_config.NumberColumn(SCORE_LABELS["headroom"], format="%.1f"),
            "catchment_pax": st.column_config.NumberColumn(SCORE_LABELS["catchment_pax"], format="%d"),
            "transfer_potential": st.column_config.NumberColumn(SCORE_LABELS["transfer_potential"],
                                                                format="%.2f"),
            "max_choice_prob": st.column_config.NumberColumn(SCORE_LABELS["max_choice_prob"], format="%.2f"),
        })
        st.download_button("Download scores (CSV)",
                           scores.drop(columns="incomplete").rename(columns=SCORE_LABELS)
                           .to_csv(index=False).encode("utf-8"),
                           file_name="route_potential_score.csv", mime="text/csv")

        with st.expander("Hoe wordt de score berekend?", expanded=True):
            st.markdown(f"""
**Score (0–100) = {WEIGHTS['demand']:.2f} × Demand + {WEIGHTS['connectivity']:.2f} × Connectivity + {WEIGHTS['headroom']:.2f} × Market Headroom**

- **Catchment Demand ({WEIGHTS['demand']:.0%})**: de som van *PAX from catchment* in Route Competitors
  voor alle routings naar de bestemming, gedeeld door die van het hoogste voorstel (dat krijgt 100).
- **Transfer Connectivity ({WEIGHTS['connectivity']:.0%})**: het gemiddelde *Transfer Potential* over
  Mo t/m Su (zonder *AverageDay*) in Weighted Connectivity, voor de voorgestelde carrier(s) op die
  bestemming.
- **Market Headroom ({WEIGHTS['headroom']:.0%})**: `min((100% − Max Choice Prob) × {HEADROOM_FACTOR}, 100)`.
  *Max Choice Prob* is de hoogste kans in Airport Choice voor routes naar de bestemming, voor het
  PAX-type van het voorstel (Business of Non-Business).

Weighted Connectivity koppelt via de kolom *Destination*. Ontbreekt die in je Excel, dan hoort elk
blok dat met *AverageDay* begint bij het voorstel op dezelfde plek in Proposal Investigation.
Je kunt de koppeling aanpassen via Tabellen › Weighted Connectivity › Bewerken.
""")
            for _, r in scores.iterrows():
                st.markdown(
                    f"**{r['route']}**: Demand {r['catchment_pax'] or 0:,.0f} PAX → {r['demand'] or 0:.1f} · "
                    f"Connectivity {r['transfer_potential'] or 0:.2f} ({r['connectivity_basis'] or 'geen data'}) · "
                    f"Headroom (100 − {r['max_choice_prob'] or 0:.2f}) × {HEADROOM_FACTOR} = {r['headroom'] or 0:.1f} "
                    f"→ **{r['demand_pts']:.2f} + {r['connectivity_pts']:.2f} + {r['headroom_pts']:.2f} = "
                    f"{r['score']:.1f}**")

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
        if not editable:
            st.info("Voer in de zijbalk het wachtwoord in om de standaarddata te bewerken, "
                    "of upload je eigen Excel-bestand.")
        else:
            if using_upload:
                st.caption("Je bewerkt je eigen upload. Wijzigingen zijn alleen voor jou zichtbaar; "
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
