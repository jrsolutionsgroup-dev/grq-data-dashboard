"""
GRQ Route Database - Streamlit-app in HvA-huisstijl, in het Nederlands en Engels.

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
from i18n import LANGS, L, num
from scoring import DEFAULT_SETTINGS, Settings, compute_scores

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"

HVA_PAARS = "#25167A"
HVA_GRIJS = "#808080"


def is_dark() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False


FAVICON = ASSETS / "favicon.svg"
st.set_page_config(page_title="GRQ Route Database | HvA",
                   page_icon=str(FAVICON) if FAVICON.exists() else "✈️", layout="wide")

# ---------- taal ----------

if "lang" not in st.session_state:
    qp = st.query_params.get("lang")
    if qp in LANGS:
        st.session_state.lang = qp
    else:
        try:
            loc = (st.context.locale or "").lower()
        except Exception:
            loc = ""
        st.session_state.lang = "nl" if (not loc or loc.startswith("nl")) else "en"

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


def logo_html(width: int = 230) -> str:
    """HvA-logo als vector-masker in de tekstkleur van de zijbalk: paars op licht, wit op donker."""
    import base64
    path = ASSETS / "hva-logo.svg"
    if not path.exists():  # logo ontbreekt: naam als tekst tonen in plaats van vastlopen
        return '<p style="font-weight:700;font-size:1.3rem;line-height:1.2;margin:0 0 .5rem">Hogeschool<br>van Amsterdam</p>'
    svg = path.read_bytes()
    uri = "data:image/svg+xml;base64," + base64.b64encode(svg).decode()
    ratio = 588 / 2720
    return (f'<div class="hva-logo" role="img" aria-label="Hogeschool van Amsterdam" style="width:{width}px;'
            f'height:{width * ratio:.0f}px;background-color:currentColor;-webkit-mask:url({uri}) no-repeat '
            f'center/contain;mask:url({uri}) no-repeat center/contain;margin-bottom:.5rem"></div>')


st.sidebar.markdown(logo_html(), unsafe_allow_html=True)
st.sidebar.radio("Taal / Language", list(LANGS), format_func=lambda k: {"nl": "🇳🇱 NL", "en": "🇬🇧 EN"}[k],
                 key="lang", horizontal=True, label_visibility="collapsed")
st.query_params["lang"] = st.session_state.lang


def banner(title: str, subtitle: str = "") -> None:
    st.markdown(f'<div class="hva-banner"><div class="tri"></div><div class="tri2"></div>'
                f'<h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def table_title(t: str) -> str:
    return TABLES[t]["title"].replace("(optioneel)", L("(optioneel)", "(optional)"))


THEME_HINT = lambda: L("Licht of donker: menu ⋮ rechtsboven › Settings › Theme",
                       "Light or dark: menu ⋮ top right › Settings › Theme")
NO_PROPOSALS = lambda: L("Geen voorstellen gevonden in Proposal Investigation.",
                         "No proposals found in Proposal Investigation.")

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

st.sidebar.markdown("### " + L("Gegevensbron", "Data source"))
uploaded = st.sidebar.file_uploader(L("Upload je Excel-bestand", "Upload your Excel file"), type=["xlsx"],
                                    key="upload")

if uploaded is None and st.session_state.db_path is not None:
    # Bestand verwijderd uit de uploader: alle gegevens wissen
    Path(st.session_state.db_path).unlink(missing_ok=True)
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
        st.sidebar.error(L(f"Kon het bestand niet inlezen: {e}", f"Could not read the file: {e}"))

st.sidebar.download_button(L("Download leeg sjabloon", "Download empty template"), template_bytes(),
                           file_name=L("sjabloon-grq.xlsx", "template-grq.xlsx"),
                           help=L("Excel met de juiste tabbladen en kolomkoppen, zonder gegevens.",
                                  "Excel with the right sheets and column headers, without data."))

DB = st.session_state.db_path

# Geen upload: geen gegevens tonen
if DB is None:
    st.sidebar.caption(THEME_HINT())
    banner("GRQ Route Database", L("Upload een Excel-bestand om te beginnen", "Upload an Excel file to get started"))
    sheets = "\n".join(f"   - **{spec['sheet']}**" + (L(" (optioneel)", " (optional)") if spec.get("optional") else "")
                       for spec in TABLES.values())
    st.markdown(L(f"""
Er zijn nog geen gegevens geladen. Alle cijfers, tabellen, grafieken en scores in dit dashboard
komen uit het Excel-bestand dat je uploadt.

1. Klik in de zijbalk op **Upload** en kies je Excel-bestand (.xlsx).
2. Het bestand moet deze tabbladen hebben (hoofdletters en spaties maken niet uit):
{sheets}

Twijfel je over de kolomkoppen? Download dan het **lege sjabloon** in de zijbalk.

Je gegevens blijven alleen in jouw sessie. Verwijder je het bestand uit de uploader of sluit je
het tabblad, dan is alles weer leeg.
""", f"""
No data has been loaded yet. All figures, tables, charts and scores in this dashboard come from
the Excel file you upload.

1. Click **Upload** in the sidebar and choose your Excel file (.xlsx).
2. The file must contain these sheets (upper/lower case and spaces do not matter):
{sheets}

Not sure about the column headers? Download the **empty template** in the sidebar.

Your data stays in your session only. Remove the file from the uploader or close the tab and
everything is empty again.
"""))
    st.stop()

DB = Path(DB)
ensure_tables(DB)  # database van een eerdere versie van de app aanvullen

# Optionele losse bestanden. Vervangen het bijbehorende tabblad uit de test-Excel zolang ze in de
# uploader staan; alleen bestemmingen uit Proposal Investigation worden overgenomen.
EXTRA_UPLOADS = {
    "leak": {"label": L("Schiphol leakage-Excel (optioneel)", "Schiphol leakage Excel (optional)"),
             "table": "schiphol_leakage", "module": leakage,
             "help": L("Schiphol Continu Onderzoek (True OD). Zonder dit bestand gebruikt de app het tabblad "
                       "Schiphol Leakage uit je test-Excel, als dat er is.",
                       "Schiphol Continu Onderzoek (True OD). Without this file the app uses the Schiphol "
                       "Leakage sheet from your test Excel, if present.")},
    "hist": {"label": L("Historische GRQ-data (optioneel)", "Historical GRQ data (optional)"),
             "table": "historic_grq", "module": historic,
             "help": L("Historische passagiersdata van Groningen Airport. Zonder dit bestand gebruikt de app het "
                       "tabblad Historic GRQ uit je test-Excel, als dat er is.",
                       "Historical passenger data of Groningen Airport. Without this file the app uses the "
                       "Historic GRQ sheet from your test Excel, if present.")},
}


def handle_extra_upload(key: str, cfg: dict) -> None:
    up = st.sidebar.file_uploader(cfg["label"], type=["xlsx"], key=f"{key}_upload", help=cfg["help"])
    state_key = (str(DB), up.file_id if up is not None else None)
    if up is not None and st.session_state.get(f"{key}_key") != state_key:
        try:
            props = read_table("proposal_investigation", DB)
            mod = cfg["module"]
            raw = mod.parse_workbook(io.BytesIO(up.getvalue()))
            if mod is leakage:  # luchthavennamen en stadsgebieden uit de Excel
                df, report = mod.extract_for_proposals(raw, props, read_table("airports", DB),
                                                       read_table("metro_areas", DB))
            else:
                df, report = mod.extract_for_proposals(raw, props)
            write_table(cfg["table"], mod.to_db_frame(df), DB)
            st.session_state.update({f"{key}_key": state_key, f"{key}_report": report, f"{key}_source": up.name})
        except Exception as e:
            st.session_state.update({f"{key}_key": state_key, f"{key}_report": None, f"{key}_source": None})
            st.sidebar.error(L(f"Kon {up.name} niet inlezen: {e}", f"Could not read {up.name}: {e}"))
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
            cfg[col] = st.column_config.TextColumn(label, help=L("Tijd als HH:MM", "Time as HH:MM"),
                                                   validate=r"^\d{2}:\d{2}$")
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
    query = c1.text_input(L("Zoeken in alle kolommen", "Search all columns"), key=f"{key}_q")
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
                          current_settings(), data.get("tax_bands"), data.get("eu_countries"))


def show_reference_warnings(scores: pd.DataFrame) -> None:
    """Meldingen als referentiedata in de Excel ontbreekt (de app bevat zelf geen referentiedata)."""
    ref = scores.attrs.get("reference") or {}
    if not ref.get("has_non_business"):
        return
    msgs = []
    if ref.get("missing_airports"):
        codes = ", ".join(ref["missing_airports"])
        msgs.append(L(f"**Afstand niet berekend** voor routes met {codes}: deze luchthavens (of hun coördinaten) "
                      "staan niet in het tabblad **Airports**.",
                      f"**Distance not calculated** for routes with {codes}: these airports (or their coordinates) "
                      "are not in the **Airports** sheet."))
    if ref.get("no_tax_table"):
        msgs.append(L("**Vliegbelasting niet berekend:** het tabblad **Air Passenger Tax** ontbreekt of is leeg.",
                      "**Air passenger tax not calculated:** the **Air Passenger Tax** sheet is missing or empty."))
    elif ref.get("no_eu_list"):
        msgs.append(L("Het tabblad **EU Countries** ontbreekt: het belastingtarief wordt alleen op afstand bepaald, "
                      "ook voor EU-bestemmingen.",
                      "The **EU Countries** sheet is missing: the tax band is based on distance only, also for "
                      "EU destinations."))
    for m in msgs:
        st.warning(m + L(" Dit onderdeel telt als 0 punten.", " This component counts as 0 points.")
                   if "niet berekend" in m or "not calculated" in m else m, icon="📄")


def weight_warnings(S: Settings) -> list[str]:
    """Meldingen als de gewichten van een formule samen niet 100% zijn."""
    msgs = []
    for name, w in (("business", S.w_business), ("non-business", S.w_non_business)):
        total = sum(w.values()) * 100
        if abs(total - 100) > 0.05:
            if total > 100:
                msgs.append(L(f"De gewichten voor **{name}** tellen op tot **{num(total, 1)}%**, meer dan 100%. De "
                              "uitkomst kan daardoor afwijken van een realistische score en boven de 100 punten uitkomen.",
                              f"The weights for **{name}** add up to **{num(total, 1)}%**, more than 100%. The result "
                              "may therefore deviate from a realistic score and exceed 100 points."))
            else:
                msgs.append(L(f"De gewichten voor **{name}** tellen op tot **{num(total, 1)}%**, minder dan 100%. De "
                              "uitkomst kan daardoor afwijken van een realistische score.",
                              f"The weights for **{name}** add up to **{num(total, 1)}%**, less than 100%. The result "
                              "may therefore deviate from a realistic score."))
    return msgs


def show_weight_warnings() -> None:
    for m in weight_warnings(current_settings()):
        st.warning(m, icon="⚠️")


def sources_md() -> str:
    return L("**Bronnen**", "**Sources**") + """

1. Koma, Ş., Kuşakcı, A. O., & Haji Amiri, M. (2025). A hybridized Pythagorean fuzzy AHP and WASPAS
   method for airline new route selection: Case study of Turkish Airline. *Journal of Modelling in
   Management*. [doi.org/10.1108/JM2-07-2024-0222](https://doi.org/10.1108/JM2-07-2024-0222) ·
   [open access](https://hdl.handle.net/20.500.12154/3206)
2. Athab, M. (2024). *Airline new route selection with Pythagorean fuzzy AHP and MOORA methods: An
   application for an airline* """ + L("[Masterscriptie, Ibn Haldun University]. Ter controle.",
                                       "[Master's thesis, Ibn Haldun University]. Used as a check.") + """
3. """ + L("Vliegbelasting, EU-landen, luchthavens en stadsgebieden: uit de tabbladen *Air Passenger Tax*, "
          "*EU Countries*, *Airports* en *Metro Areas* van je Excel. De bron per waarde staat in de kolom *Source*.",
          "Air passenger tax, EU countries, airports and metro areas: from the *Air Passenger Tax*, *EU Countries*, "
          "*Airports* and *Metro Areas* sheets of your Excel. The source of each value is in the *Source* column.")


def score_parts() -> dict:
    return {"demand_pts": "Demand", "connectivity_pts": "Connectivity", "headroom_pts": "Headroom",
            "tax_pts": L("Vliegbelasting", "Air passenger tax"), "distance_pts": L("Afstand", "Distance")}


SCORE_COLORS = (["#A99BFF", "#6E5FD0", "#3B2F8A", "#6FD3C1", "#F2B36F"] if DARK
                else [HVA_PAARS, "#7A6FC0", "#B9B3E0", "#2E8B7A", "#D9822B"])


def score_labels() -> dict:
    return {"route": "Route", "city": "City", "pax_type": "PAX Type", "segment": L("Formule", "Formula"),
            "carriers": "Carrier(s)", "score": "Score", "demand": "Demand (0-100)",
            "connectivity": "Connectivity (0-100)", "headroom": "Headroom (0-100)",
            "tax_score": L("Belasting (0-100)", "Tax (0-100)"), "distance_score": L("Afstand (0-100)", "Distance (0-100)"),
            "catchment_pax": "PAX from catchment", "transfer_potential": L("Gem. Transfer Potential", "Avg. Transfer Potential"),
            "connectivity_basis": L("Op basis van", "Based on"), "max_choice_prob": "Max Choice Prob %",
            "dominant_route": L("Dominante route", "Dominant route"), "distance_km": L("Afstand (km)", "Distance (km)"),
            "coord_source": L("Coördinaten", "Coordinates"), "dest_country": L("Land", "Country"),
            "tax_eur": L("Vliegbelasting (EUR)", "Air passenger tax (EUR)"),
            "tax_class": L("Tariefklasse", "Tax band"), "demand_pts": L("Demand-punten", "Demand points"),
            "connectivity_pts": L("Connectivity-punten", "Connectivity points"),
            "headroom_pts": L("Headroom-punten", "Headroom points"),
            "tax_pts": L("Belasting-punten", "Tax points"), "distance_pts": L("Afstand-punten", "Distance points")}


def translate_score_values(df: pd.DataFrame) -> pd.DataFrame:
    """Waarden uit scoring.py (Nederlandse labels) vertalen voor weergave."""
    if L("nl", "en") == "nl" or df.empty:
        return df
    df = df.copy()
    tax_map = {"eigen tarief (Excel)": "own rate (Excel)", "onbekend": "unknown", "geen tarieftabel": "no tax table"}
    if "tax_class" in df:
        df["tax_class"] = df["tax_class"].map(lambda v: tax_map.get(v, v)).astype("string").str.replace(
            "(afstand)", "(distance)", regex=False).str.replace("klasse", "band", regex=False)
    if "coord_source" in df:
        df["coord_source"] = df["coord_source"].astype("string").str.replace("ingebouwd", "built-in")
    return df


def fmt(v, dec=1, empty="–") -> str:
    return empty if v is None or pd.isna(v) else num(v, dec)


def score_chart(scores: pd.DataFrame) -> None:
    parts = score_parts()
    chart = scores.set_index("route")[list(parts)].rename(columns=parts)
    st.bar_chart(chart, horizontal=True, stack=True, color=SCORE_COLORS, x_label="",
                 y_label=L("Punten (max 100)", "Points (max 100)"), height=80 + 60 * len(chart))


# ---------- navigatie ----------

PAGES = {
    "overview": ("Overzicht", "Overview"),
    "feasibility": ("Haalbaarheid", "Feasibility"),
    "score": ("Route Potential Score", "Route Potential Score"),
    "leakage": ("Schiphol Leakage", "Schiphol Leakage"),
    "history": ("Historische vergelijking", "Historical comparison"),
    "tables": ("Tabellen", "Tables"),
    "sql": ("SQL-query", "SQL query"),
    "export": ("Export", "Export"),
    "settings": ("Instellingen", "Settings"),
}
st.sidebar.markdown("### " + L("Navigatie", "Navigation"))
page = st.sidebar.radio(L("Pagina", "Page"), list(PAGES), format_func=lambda p: L(*PAGES[p]),
                        key="page", label_visibility="collapsed")
st.sidebar.caption(THEME_HINT())

# Verslag van de laatste upload
rep = st.session_state.get("report")
if rep and page == "overview":
    not_found = [TABLES[t]["sheet"] for t, r in rep.items() if not r["sheet_found"]]
    missing = {TABLES[t]["sheet"]: r["missing"] for t, r in rep.items() if r["missing"] and r["sheet_found"]}
    if not_found or missing:
        msg = ""
        if not_found:
            msg += L("**Tabbladen niet gevonden:** ", "**Sheets not found:** ") + ", ".join(not_found) + "  \n"
        for sheet, cols in missing.items():
            msg += f"**{sheet}**" + L(", ontbrekende kolommen: ", ", missing columns: ") + ", ".join(cols) + "  \n"
        st.warning(msg + L("Deze onderdelen blijven leeg. Vergelijk je bestand met het lege sjabloon.",
                           "These parts remain empty. Compare your file with the empty template."))
    else:
        st.success(L(f"{st.session_state.source} is ingelezen.", f"{st.session_state.source} has been loaded."))


# ---------- pagina's ----------

if page == "overview":
    banner("GRQ Route Database", L("Route-analyse", "Route analysis") + f" · {st.session_state.source}")
    data = {t: read_table(t, DB) for t in TABLES}

    shown_tables = [(t, df) for t, df in data.items() if not (TABLES[t].get("optional") and df.empty)]
    n_rows = sum(len(df) for _, df in shown_tables)
    with st.expander(L(f"Ingelezen gegevens ({len(shown_tables)} tabellen, {num(n_rows)} rijen)",
                       f"Loaded data ({len(shown_tables)} tables, {num(n_rows)} rows)"), expanded=False):
        cols = st.columns(3)
        for i, (t, df) in enumerate(shown_tables):
            cols[i % 3].metric(table_title(t), L(f"{num(len(df))} rijen", f"{num(len(df))} rows"))

    scores = get_scores(data)
    if len(scores):
        st.subheader("Route Potential Score")
        show_weight_warnings()
        show_reference_warnings(scores)
        score_cols = st.columns(min(len(scores), 4))
        for i, r in scores.head(4).iterrows():
            score_cols[i].metric(f"#{i + 1} {r['route']} · {r['city'] or ''}", f"{num(r['score'], 1)} pts")
        st.caption(L("Uitleg en onderbouwing op de pagina Route Potential Score.",
                     "Explanation and rationale on the Route Potential Score page."))

    st.subheader(L("Voorgestelde routes", "Proposed routes"))
    st.dataframe(data["proposal_investigation"], column_config=column_config("proposal_investigation"),
                 hide_index=True, width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader(L("Geschatte bezettingsgraad", "Estimated load factor"))
        lf = data["estimated_loadfactors"].dropna(subset=["route"])
        if len(lf):
            st.bar_chart(lf.set_index("route")[["slf_pct"]], y_label="SLF %", x_label="", color=CHART)
        else:
            st.caption(L("Geen gegevens.", "No data."))
    with right:
        st.subheader(L("PAX uit catchment (top 10)", "PAX from catchment (top 10)"))
        rc = data["route_competitors"].dropna(subset=["routing", "pax_from_catchment"])
        if len(rc):
            rc = rc.nlargest(10, "pax_from_catchment").set_index("routing")[["pax_from_catchment"]]
            st.bar_chart(rc, horizontal=True, x_label="", y_label="PAX", color=CHART)
        else:
            st.caption(L("Geen gegevens.", "No data."))

    st.subheader(L("Transfer potential per dag", "Transfer potential per day"))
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
        st.caption(L("Geen gegevens.", "No data."))

elif page == "feasibility":
    banner(L("Haalbaarheid", "Feasibility"),
           L("Alle gegevens per route samengebracht in één oordeel", "All data per route combined into one verdict"))
    data = {t: read_table(t, DB) for t in TABLES}
    scores = get_scores(data)
    S = current_settings()
    show_weight_warnings()
    show_reference_warnings(scores)
    if scores.empty:
        st.info(NO_PROPOSALS())
    else:
        results = feasibility.assess(scores, data["estimated_loadfactors"], data["historic_grq"],
                                     data["schiphol_leakage"], S)
        ICON = {feasibility.OK: "✅", feasibility.WARN: "⚠️", feasibility.FAIL: "❌", feasibility.NA: "➖"}
        BOX = {feasibility.FEASIBLE: st.success, feasibility.CONDITIONAL: st.warning,
               feasibility.NOT_FEASIBLE: st.error}
        VL = feasibility.verdict_label

        st.warning(L("**Kanttekening bij de bezettingsgraad.** De SLF komt uit MKmetric (Estimated Loadfactors) en is "
                     "een modeluitkomst. De werkelijke bezettingsgraad kan sterk afwijken, bijvoorbeeld door "
                     "prijsstelling, seizoen, marketing, concurrentie en de keuze van toestel en frequentie. Gebruik "
                     "daarom vooral de **minimale bezettingsgraad** per route: hoe ver ligt de voorspelling daarvan af?",
                     "**Note on the load factor.** The SLF comes from MKmetric (Estimated Loadfactors) and is a model "
                     "result. The actual load factor may differ considerably, for example due to pricing, season, "
                     "marketing, competition and the choice of aircraft and frequency. Focus mainly on the **minimum "
                     "load factor** per route: how far is the forecast from it?"), icon="⚠️")
        st.subheader(L("Samenvatting", "Summary"))
        c_verdict, c_min_c, c_min_f = L("Oordeel", "Verdict"), L("Min. SLF voorwaardelijk %", "Min. SLF conditional %"), \
            "Min. SLF feasible %"
        summary = pd.DataFrame([{
            "Route": r["route"], "City": r["city"], "Segment": r["segment"], c_verdict: VL(r["verdict"]),
            "Score": r["score"], "SLF %": r["slf"],
            c_min_c: r["min_lf"]["conditional"], c_min_f: r["min_lf"]["feasible"],
            "Hist. LF %": r["hist_lf"]["avg"] if r["hist_lf"] else None,
            "Pax (MKmetric)": r["all_pax"],
            **{name: ICON[res] for name, res, _ in r["checks"]},
        } for r in results])
        st.dataframe(summary, hide_index=True, width="stretch", column_config={
            "Score": st.column_config.NumberColumn(format="%.1f"),
            "SLF %": st.column_config.NumberColumn(format="%.1f"),
            c_min_c: st.column_config.NumberColumn(format="%.0f"),
            c_min_f: st.column_config.NumberColumn(
                format="%.0f", help=L("Leeg: feasible is met alleen een hogere bezettingsgraad niet te bereiken.",
                                      "Empty: feasible cannot be reached with a higher load factor alone.")),
            "Hist. LF %": st.column_config.NumberColumn(format="%.1f", help=L("Gemiddelde historische load factor GRQ",
                                                                              "Average historical GRQ load factor")),
            "Pax (MKmetric)": st.column_config.NumberColumn(format="%d"),
        })
        st.download_button(L("Download samenvatting (CSV)", "Download summary (CSV)"),
                           summary.to_csv(index=False).encode("utf-8"),
                           file_name=L("haalbaarheid.csv", "feasibility.csv"), mime="text/csv")

        for r in results:
            with st.container(border=True):
                BOX[r["verdict"]](f"**{r['route']} · {r['city'] or ''}** ({r['segment']}): **{VL(r['verdict'])}**")
                c = st.columns(5)
                c[0].metric("Score", num(r["score"], 1))
                c[1].metric("SLF", "–" if r["slf"] is None else num(r["slf"], 1) + "%")
                c[2].metric(L("Passagiers", "Passengers"), num(r["all_pax"]))
                c[3].metric(L("Vluchten", "Flights"), num(r["flights"]))
                c[4].metric(L("Stoelen", "Seats"), num(r["capacity"]))
                st.markdown("\n".join(f"- {ICON[res]} **{name}**: {txt}" for name, res, txt in r["checks"]))

                # Minimale bezettingsgraad
                m = r["min_lf"]
                lines = []
                pax_now = r["all_pax"]

                def pax_note(target_pax):
                    if not target_pax or not pax_now:
                        return ""
                    diff = target_pax - pax_now
                    base = L(f" = {num(target_pax)} passagiers", f" = {num(target_pax)} passengers")
                    if diff > 0:
                        return base + L(f" (nog {num(diff)} passagiers nodig bovenop de voorspelling)",
                                        f" ({num(diff)} more passengers needed on top of the forecast)")
                    if diff < 0:
                        return base + L(f" (de voorspelling ligt {num(-diff)} passagiers hoger: buffer)",
                                        f" (the forecast is {num(-diff)} passengers higher: buffer)")
                    return base

                if m["conditional"] is None:
                    lines.append(L("- **Voorwaardelijk:** niet te bereiken via de bezettingsgraad, want de Route "
                                   "Potential Score is te laag.",
                                   "- **Conditional:** cannot be reached via the load factor, because the Route "
                                   "Potential Score is too low."))
                else:
                    lines.append(L(f"- **Voorwaardelijk** vanaf **{num(m['conditional'])}%** bezetting",
                                   f"- **Conditional** from **{num(m['conditional'])}%** load factor")
                                 + pax_note(m["pax_conditional"]) + ".")
                if m["feasible"] is None:
                    lines.append(L("- **Feasible:** niet te bereiken met alleen een hogere bezettingsgraad. Eerst "
                                   "oplossen: ", "- **Feasible:** cannot be reached with a higher load factor alone. "
                                   "Resolve first: ") + ", ".join(m["blockers"]) + ".")
                else:
                    lines.append(L(f"- **Feasible** vanaf **{num(m['feasible'])}%** bezetting",
                                   f"- **Feasible** from **{num(m['feasible'])}%** load factor")
                                 + pax_note(m["pax_feasible"]) + ".")
                if r["slf"] is not None:
                    lines.append(L(f"- MKmetric voorspelt **{num(r['slf'], 1)}%**. Deze voorspelling kan sterk "
                                   "afwijken van de werkelijkheid.",
                                   f"- MKmetric forecasts **{num(r['slf'], 1)}%**. This forecast may differ "
                                   "considerably from reality."))
                st.markdown(L("**Minimale bezettingsgraad**", "**Minimum load factor**") + "\n" + "\n".join(lines))
                st.caption(L("ℹ️ **Disclaimer:** de minimale bezettingsgraad en de passagiersaantallen zijn berekend "
                             "met de drempels uit Instellingen (eigen aannames) en de capaciteit uit MKmetric. Dit is "
                             "geen break-evenberekening: kosten, tarieven en opbrengsten zitten er niet in. Gebruik "
                             "de uitkomst als indicatie, niet als garantie.",
                             "ℹ️ **Disclaimer:** the minimum load factor and passenger numbers are calculated with "
                             "the thresholds from Settings (own assumptions) and the capacity from MKmetric. This is "
                             "not a break-even calculation: costs, fares and revenues are not included. Use the "
                             "result as an indication, not as a guarantee."))

                # Heads-up: historische load factor
                h = r["hist_lf"]
                if h:
                    per_year = ", ".join(f"{y}: {num(v, 1)}%" for y, v in zip(h["years"], h["values"]))
                    cmp = []
                    if r["slf"] is not None:
                        d = r["slf"] - h["avg"]
                        cmp.append(L(f"MKmetric voorspelt {num(r['slf'], 1)}%, dat is {num(abs(d), 1)} procentpunt "
                                     f"{'hoger' if d > 0 else 'lager'} dan het historische gemiddelde.",
                                     f"MKmetric forecasts {num(r['slf'], 1)}%, which is {num(abs(d), 1)} percentage "
                                     f"points {'higher' if d > 0 else 'lower'} than the historical average."))
                    target = m["feasible"] if m["feasible"] is not None else m["conditional"]
                    if target is not None:
                        above = h["avg"] >= target
                        what = "feasible" if m["feasible"] is not None else L("voorwaardelijk", "conditional")
                        cmp.append(L(f"Historisch {'wel' if above else 'niet'} boven de {num(target)}% die nodig "
                                     f"is voor {what}.",
                                     f"Historically {'above' if above else 'below'} the {num(target)}% needed for "
                                     f"{what}."))
                    st.info(L(f"**Heads-up: historische load factor GRQ.** Gemiddeld **{num(h['avg'], 1)}%** "
                              f"(laag {num(h['min'], 1)}%, hoog {num(h['max'], 1)}%, laatste {num(h['last'], 1)}% "
                              f"in {h['last_year']}). Per jaar: {per_year}. ",
                              f"**Heads-up: historical GRQ load factor.** Average **{num(h['avg'], 1)}%** "
                              f"(low {num(h['min'], 1)}%, high {num(h['max'], 1)}%, latest {num(h['last'], 1)}% "
                              f"in {h['last_year']}). Per year: {per_year}. ")
                            + " ".join(cmp)
                            + L(" Let op: dat was met een andere maatschappij, een ander toestel en een andere "
                                "frequentie.", " Note: that was with a different airline, aircraft and frequency."),
                            icon="📊")
                if r["advice"]:
                    st.markdown(L("**Wat is nodig:** ", "**What is needed:** ") + r["advice"])
                    st.caption(L("Indicatieve terugrekening met de huidige stoelen per vlucht; houdt geen rekening "
                                 "met beschikbare toestellen, slots of kosten.",
                                 "Indicative calculation with the current seats per flight; does not account for "
                                 "available aircraft, slots or costs."))

        with st.expander(L("Hoe wordt het oordeel bepaald?", "How is the verdict determined?")):
            n = num
            st.markdown(L(f"""
Het oordeel gebruikt **alleen gegevens uit het dashboard**: Estimated Loadfactors (MKmetric), de Route
Potential Score, Airport Choice, de historische GRQ-data en de Schiphol-leakage.

| Toets | ✅ ok | ⚠️ let op | ❌ niet ok |
|---|---|---|---|
| Bezettingsgraad (SLF) | ≥ {n(S.feas_slf_good)}% (of > 100%) | {n(S.feas_slf_min)}–{n(S.feas_slf_good)}% | < {n(S.feas_slf_min)}% |
| Route Potential Score | ≥ {n(S.feas_score_good)} | {n(S.feas_score_min)}–{n(S.feas_score_good)} | < {n(S.feas_score_min)} |
| Marktruimte (Headroom) | ≥ {n(S.feas_headroom_min)} | < {n(S.feas_headroom_min)} | – |
| Historische toets | voorspelling {n(S.feas_hist_low)}–{n(S.feas_hist_high)}% van de piek | daarbuiten | – |
| Schiphol-markt | leakage groeit | leakage krimpt | – |

- **Niet feasible:** bezettingsgraad of score is ❌.
- **Feasible:** bezettingsgraad en score zijn ✅ en geen enkele toets is ⚠️ of ❌.
- **Voorwaardelijk:** alle andere gevallen.
- ➖ betekent dat er geen gegevens zijn; dat telt niet mee.

**Minimale bezettingsgraad:** de drempel voor *voorwaardelijk* ({n(S.feas_slf_min)}%) en voor
*feasible* ({n(S.feas_slf_good)}%), omgerekend naar passagiers met de capaciteit uit Estimated
Loadfactors. Feasible is alleen via de bezettingsgraad te bereiken als alle andere toetsen ✅ of ➖ zijn;
anders noemt de app welke toetsen eerst opgelost moeten worden.

**Wat is nodig** rekent terug hoeveel vluchten (met het huidige toestel) of hoeveel stoelen per vlucht
(bij de huidige frequentie) nodig zijn om {n(S.feas_slf_good)}% bezetting te halen.

De drempels zijn eigen aannames, geen externe norm. Je kunt ze aanpassen via **Instellingen**.
""", f"""
The verdict uses **only data from the dashboard**: Estimated Loadfactors (MKmetric), the Route
Potential Score, Airport Choice, the historical GRQ data and the Schiphol leakage.

| Check | ✅ ok | ⚠️ warning | ❌ fail |
|---|---|---|---|
| Load factor (SLF) | ≥ {n(S.feas_slf_good)}% (or > 100%) | {n(S.feas_slf_min)}–{n(S.feas_slf_good)}% | < {n(S.feas_slf_min)}% |
| Route Potential Score | ≥ {n(S.feas_score_good)} | {n(S.feas_score_min)}–{n(S.feas_score_good)} | < {n(S.feas_score_min)} |
| Market headroom | ≥ {n(S.feas_headroom_min)} | < {n(S.feas_headroom_min)} | – |
| Historical check | forecast {n(S.feas_hist_low)}–{n(S.feas_hist_high)}% of the peak | outside that range | – |
| Schiphol market | leakage growing | leakage shrinking | – |

- **Not feasible:** load factor or score is ❌.
- **Feasible:** load factor and score are ✅ and no check is ⚠️ or ❌.
- **Conditional:** all other cases.
- ➖ means there is no data; it does not count.

**Minimum load factor:** the threshold for *conditional* ({n(S.feas_slf_min)}%) and for *feasible*
({n(S.feas_slf_good)}%), converted to passengers with the capacity from Estimated Loadfactors. Feasible
can only be reached via the load factor if all other checks are ✅ or ➖; otherwise the app lists
which checks must be resolved first.

**What is needed** calculates how many flights (with the current aircraft) or how many seats per
flight (at the current frequency) are needed to reach a {n(S.feas_slf_good)}% load factor.

The thresholds are own assumptions, not an external standard. You can change them in **Settings**.
"""))

elif page == "score":
    banner("Route Potential Score", L("Business: Demand, Connectivity en Headroom · "
                                      "Non-business: Demand, Headroom, Vliegbelasting en Afstand",
                                      "Business: Demand, Connectivity and Headroom · "
                                      "Non-business: Demand, Headroom, Air passenger tax and Distance"))
    data = {t: read_table(t, DB) for t in TABLES}
    scores = get_scores(data)
    S = current_settings()
    WB, WN = S.w_business, S.w_non_business
    if S.to_dict() != DEFAULT_SETTINGS.to_dict():
        st.info(L("Je gebruikt aangepaste instellingen. Terug naar de bronwaarden kan via **Instellingen**.",
                  "You are using custom settings. You can restore the source values in **Settings**."))
    show_weight_warnings()
    if scores.empty:
        st.info(NO_PROPOSALS())
    else:
        SL = score_labels()
        cols = st.columns(min(len(scores), 4))
        for i, r in scores.head(4).iterrows():
            cols[i].metric(f"#{i + 1} {r['route']} · {r['city'] or ''} · {r['segment']}",
                           f"{num(r['score'], 1)} / 100")

        st.subheader(L("Opbouw van de score", "Score breakdown"))
        score_chart(scores)

        show_reference_warnings(scores)
        if scores["incomplete"].any():
            routes = ", ".join(scores.loc[scores["incomplete"], "route"])
            st.warning(L(f"Onvolledige gegevens voor {routes}: een ontbrekend onderdeel telt als 0 punten.",
                         f"Incomplete data for {routes}: a missing component counts as 0 points."))
        if scores["segment"].nunique() > 1:
            st.caption(L("Business- en non-business-routes worden met een andere formule berekend. "
                         "Vergelijk scores vooral binnen hetzelfde segment.",
                         "Business and non-business routes are calculated with a different formula. "
                         "Compare scores mainly within the same segment."))

        st.subheader(L("Details per route", "Details per route"))
        show = translate_score_values(scores[["route", "city", "segment", "carriers", "score", "demand",
                                              "connectivity", "headroom", "tax_score", "distance_score",
                                              "catchment_pax", "transfer_potential", "connectivity_basis",
                                              "max_choice_prob", "dominant_route", "distance_km", "tax_eur",
                                              "tax_class", "dest_country", "coord_source"]])
        numc = lambda k, f="%.1f": st.column_config.NumberColumn(SL[k], format=f)
        st.dataframe(show, hide_index=True, width="stretch", column_config={
            **SL,
            "score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f"),
            "demand": numc("demand"), "connectivity": numc("connectivity"), "headroom": numc("headroom"),
            "tax_score": numc("tax_score"), "distance_score": numc("distance_score"),
            "catchment_pax": numc("catchment_pax", "%d"), "transfer_potential": numc("transfer_potential", "%.2f"),
            "max_choice_prob": numc("max_choice_prob", "%.2f"), "distance_km": numc("distance_km", "%d"),
            "tax_eur": numc("tax_eur", "€ %.2f"),
        })
        st.download_button(L("Download scores (CSV)", "Download scores (CSV)"),
                           translate_score_values(scores.drop(columns="incomplete")).rename(columns=SL)
                           .to_csv(index=False).encode("utf-8"),
                           file_name="route_potential_score.csv", mime="text/csv")

        with st.expander(L("Hoe wordt de score berekend?", "How is the score calculated?"), expanded=True):
            n = num
            REF = scores.attrs.get("reference") or {}
            bl = REF.get("bands") or []
            if bl:
                bands = " · ".join((L(f"t/m {n(lim)} km", f"up to {n(lim)} km") if lim != float("inf")
                                    else L("daarboven", "beyond")) + f": € {n(rate, 2)}" for lim, rate, _ in bl)
            else:
                bands = L("geen tarieven: tabblad Air Passenger Tax ontbreekt", "no rates: Air Passenger Tax sheet missing")
            TAX_YEAR = REF.get("tax_year") or "–"
            T_LOW = n(REF["tax_min"], 2) if REF.get("tax_min") is not None else "–"
            T_HIGH = n(REF["tax_max"], 2) if REF.get("tax_max") is not None else "–"
            fb = f"{n(WB['demand'], 3)} × Demand + {n(WB['connectivity'], 3)} × Connectivity + {n(WB['headroom'], 3)} × Market Headroom"
            fn = (f"{n(WN['demand'], 3)} × Demand + {n(WN['headroom'], 3)} × Market Headroom + {n(WN['tax'], 3)} × "
                  + L("Vliegbelasting", "Air passenger tax") + f" + {n(WN['distance'], 3)} × " + L("Afstand", "Distance"))
            st.markdown(L(f"""
De formule hangt af van het **PAX Type** in Proposal Investigation. De gewichten zijn afgeleid uit
de AHP-analyse van Koma e.a. (2025) [1]: de criteria die bij elk onderdeel horen zijn opgeteld en
daarna geschaald naar 100%. Aanpassen kan via **Instellingen**.

**Business:** Score = {fb}

**Non-business:** Score = {fn}

- **Catchment Demand**: de som van *PAX from catchment* in Route Competitors voor alle routings naar de
  bestemming, gedeeld door die van het hoogste voorstel (dat krijgt 100).
- **Transfer Connectivity** (alleen business): het gemiddelde *Transfer Potential* over Mo t/m Su
  (zonder *AverageDay*) in Weighted Connectivity, voor de voorgestelde carrier(s) op die bestemming.
- **Market Headroom**: `min((100% − Max Choice Prob) × {n(S.headroom_factor, 1)}, 100)`. *Max Choice Prob* is de
  hoogste kans in Airport Choice voor routes naar de bestemming, voor het PAX-type van het voorstel.
- **Vliegbelasting** (alleen non-business): Nederlandse vliegbelasting {TAX_YEAR} per vertrekkende
  passagier ({bands}), uit het tabblad *Air Passenger Tax*. € {T_LOW} = 100 punten, € {T_HIGH} = 0 punten.
  Landen in het tabblad *EU Countries* vallen altijd in het laagste tarief; voor andere landen bepaalt de
  berekende afstand de klasse.
- **Afstand** (alleen non-business): hemelsbrede afstand tussen vertrek- en aankomstluchthaven.
  {n(S.dist_ideal_min)}–{n(S.dist_ideal_max)} km = 100 punten; daarbuiten lineair aflopend tot 0 punten bij
  {n(S.dist_zero_min)} km en {n(S.dist_zero_max)} km.

Coördinaten en land komen uit het tabblad *Airports* in je Excel (kolommen IATA, Latitude,
Longitude, Country, en eventueel een eigen tarief in Tax EUR). Staat een luchthaven daar niet in, dan
berekent de app geen afstand en geen belasting voor die route. De app bevat zelf geen referentiedata.

Weighted Connectivity koppelt via de kolom *Destination*. Ontbreekt die in je Excel, dan hoort elk
blok dat met *AverageDay* begint bij het voorstel op dezelfde plek in Proposal Investigation.
""", f"""
The formula depends on the **PAX Type** in Proposal Investigation. The weights are derived from the
AHP analysis by Koma et al. (2025) [1]: the criteria belonging to each component were summed and then
scaled to 100%. You can change them in **Settings**.

**Business:** Score = {fb}

**Non-business:** Score = {fn}

- **Catchment Demand**: the sum of *PAX from catchment* in Route Competitors for all routings to the
  destination, divided by that of the highest proposal (which gets 100).
- **Transfer Connectivity** (business only): the average *Transfer Potential* over Mo–Su (excluding
  *AverageDay*) in Weighted Connectivity, for the proposed carrier(s) on that destination.
- **Market Headroom**: `min((100% − Max Choice Prob) × {n(S.headroom_factor, 1)}, 100)`. *Max Choice Prob* is the
  highest probability in Airport Choice for routes to the destination, for the PAX type of the proposal.
- **Air passenger tax** (non-business only): Dutch air passenger tax {TAX_YEAR} per departing passenger
  ({bands}), from the *Air Passenger Tax* sheet. € {T_LOW} = 100 points, € {T_HIGH} = 0 points. Countries in
  the *EU Countries* sheet are always in the lowest band; for other countries the calculated distance determines
  the band.
- **Distance** (non-business only): great-circle distance between departure and arrival airport.
  {n(S.dist_ideal_min)}–{n(S.dist_ideal_max)} km = 100 points; outside that range decreasing linearly to 0 points at
  {n(S.dist_zero_min)} km and {n(S.dist_zero_max)} km.

Coordinates and country come from the *Airports* sheet in your Excel (columns IATA, Latitude, Longitude,
Country, and optionally an own rate in Tax EUR). If an airport is not listed there, the app does not
calculate distance or tax for that route. The app itself contains no reference data.

Weighted Connectivity is linked via the *Destination* column. If it is missing in your Excel, each
block starting with *AverageDay* belongs to the proposal in the same position in Proposal Investigation.
"""))
            tc = translate_score_values(scores)
            for _, r in tc.iterrows():
                demand = f"Demand {fmt(r['catchment_pax'], 0)} PAX → {fmt(r['demand'])}"
                head = (f"Headroom (100 − {fmt(r['max_choice_prob'], 2)}) × {num(S.headroom_factor, 1)} "
                        f"= {fmt(r['headroom'])}")
                if r["segment"] == "Business":
                    mid = (f"Connectivity {fmt(r['transfer_potential'], 2)} "
                           f"({r['connectivity_basis'] or L('geen data', 'no data')})")
                    parts = f"{num(r['demand_pts'], 2)} + {num(r['connectivity_pts'], 2)} + {num(r['headroom_pts'], 2)}"
                    line = f"{demand} · {mid} · {head}"
                else:
                    extra = (L("Afstand", "Distance") + f" {fmt(r['distance_km'], 0)} km → {fmt(r['distance_score'])} · "
                             + L("Belasting", "Tax") + f" € {fmt(r['tax_eur'], 2)} ({r['tax_class']}) → {fmt(r['tax_score'])}")
                    parts = (f"{num(r['demand_pts'], 2)} + {num(r['headroom_pts'], 2)} + {num(r['tax_pts'], 2)} + "
                             f"{num(r['distance_pts'], 2)}")
                    line = f"{demand} · {head} · {extra}"
                st.markdown(f"**{r['route']}** ({r['segment']}): {line} → **{parts} = {num(r['score'], 1)}**")
            st.markdown(sources_md())

elif page == "leakage":
    banner("Schiphol Leakage", L("Passagiers uit de GRQ-catchment die via Schiphol vliegen (True OD, one-way)",
                                 "Passengers from the GRQ catchment who fly via Schiphol (True OD, one-way)"))
    leak = read_table("schiphol_leakage", DB)
    source = st.session_state.get("leak_source") or L("tabblad Schiphol Leakage in ", "Schiphol Leakage sheet in ") \
        + st.session_state.source
    if leak.empty:
        st.info(L("Er is geen leakage-data. Upload het Schiphol leakage-bestand in de zijbalk, of voeg een tabblad "
                  "**Schiphol Leakage** toe aan je Excel.",
                  "There is no leakage data. Upload the Schiphol leakage file in the sidebar, or add a "
                  "**Schiphol Leakage** sheet to your Excel."))
    else:
        st.caption(L(f"Bron: {source}. Schiphol Continu Onderzoek, alleen voor intern gebruik. Alleen bestemmingen "
                     "uit Proposal Investigation.",
                     f"Source: {source}. Schiphol Continu Onderzoek, for internal use only. Only destinations from "
                     "Proposal Investigation."))
        if st.session_state.get("leak_source") and (read_table("airports", DB).empty or read_table("metro_areas", DB).empty):
            st.caption(L("Tip: met de tabbladen **Airports** (Name, City) en **Metro Areas** in je Excel koppelt de app "
                         "luchthavens en stadsgebieden nauwkeuriger.",
                         "Tip: with the **Airports** (Name, City) and **Metro Areas** sheets in your Excel the app "
                         "links airports and metro areas more accurately."))
        has_area = (leak["type"] == leakage.TYPE_AREA).any()
        use_area = st.toggle(L("Stadsgebied meenemen (bijv. LON-All airports) in plaats van de losse luchthaven",
                               "Include the metro area (e.g. LON-All airports) instead of the single airport"),
                             value=st.session_state.get("leak_area", False), disabled=not has_area,
                             help=L("Standaard telt alleen de luchthaven zelf. Aan: voor bestemmingen in een stad "
                                    "met meerdere luchthavens telt het hele stadsgebied.",
                                    "By default only the airport itself counts. On: for destinations in a city with "
                                    "several airports the whole metro area counts."))
        st.session_state.leak_area = use_area
        if not has_area:
            st.caption(L("Geen van de bestemmingen ligt in een stad met meerdere luchthavens in de data.",
                         "None of the destinations is in a city with several airports in the data."))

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
                    pct = (r["total_ow"] / prev["total_ow"].iloc[0] - 1) * 100
                    delta = f"{'+' if pct >= 0 else ''}{num(pct)}% " + L("t.o.v.", "vs") + f" {int(prev['year'].iloc[0])}"
                cols[i].metric(f"{code} · {latest}", num(r["total_ow"]), delta=delta)

        y_pax = L("Passagiers (one-way)", "Passengers (one-way)")
        st.subheader(L("Totaal per jaar (one-way)", "Total per year (one-way)"))
        pivot = view.pivot_table(index="year", columns="destination", values="total_ow", aggfunc="sum")
        pivot.index = pivot.index.astype(str)
        st.line_chart(pivot, x_label="", y_label=y_pax, color=LINE_PALETTE[: len(pivot.columns)])

        left, right = st.columns(2)
        with left:
            st.subheader(L("Business en leisure", "Business and leisure"))
            year = st.selectbox(L("Jaar", "Year"), years[::-1], key="leak_year")
            yv = view[view["year"] == year].set_index("destination")[["business_ow", "leisure_ow"]]
            st.bar_chart(yv.rename(columns={"business_ow": "Business", "leisure_ow": "Leisure"}),
                         stack=True, color=[CHART, "#B9B3E0" if not DARK else "#6E5FD0"], x_label="",
                         y_label=y_pax)
        with right:
            st.subheader(L("Aandeel business", "Business share"))
            share = (view.assign(share=view["business_ow"] / view["total_ow"] * 100)
                     .pivot_table(index="year", columns="destination", values="share"))
            share.index = share.index.astype(str)
            st.line_chart(share, x_label="", y_label="% business", color=LINE_PALETTE[: len(share.columns)])

        st.subheader(L("Gegevens", "Data"))
        table_view = view.drop(columns="id")
        if table_view["note"].fillna("").astype(str).str.strip().eq("").all():
            table_view = table_view.drop(columns="note")
        if L("nl", "en") == "en":
            table_view["type"] = table_view["type"].map({leakage.TYPE_AIRPORT: "airport",
                                                         leakage.TYPE_AREA: "metro area"}).fillna(table_view["type"])
            table_view["airport_of_destination"] = table_view["airport_of_destination"].str.replace(
                "(som luchthavens)", "(sum of airports)", regex=False)
            if "note" in table_view:
                table_view["note"] = table_view["note"].astype("string").str.replace("berekend:", "calculated:")
        st.dataframe(table_view, hide_index=True, width="stretch", column_config={
            **labels("schiphol_leakage"),
            "year": st.column_config.NumberColumn("Year", format="%d"),
            "total_ow": st.column_config.NumberColumn("Total (OW)", format="%.0f"),
            "business_ow": st.column_config.NumberColumn("Business (OW)", format="%.0f"),
            "leisure_ow": st.column_config.NumberColumn("Leisure (OW)", format="%.0f"),
        })

        rep = st.session_state.get("leak_report")
        if rep:
            missing = {c: r["years_missing"] for c, r in rep.items() if r["years_missing"]}
            if missing:
                st.warning(L("Niet gevonden in het leakage-bestand: ", "Not found in the leakage file: ") + "; ".join(
                    f"{c} ({', '.join(map(str, y))})" for c, y in missing.items()))
        props = read_table("proposal_investigation", DB)["arrival"].dropna().str.upper().unique()
        absent = sorted(set(props) - set(view["destination"]))
        if absent:
            st.caption(L("Geen leakage-data voor: ", "No leakage data for: ") + ", ".join(absent))

elif page == "history":
    import altair as alt
    banner(L("Historische vergelijking", "Historical comparison"),
           L("MKmetric-voorspelling naast de werkelijke passagiersaantallen van GRQ",
             "MKmetric forecast next to the actual GRQ passenger numbers"))
    hist = read_table("historic_grq", DB)
    props = read_table("proposal_investigation", DB).dropna(subset=["arrival"])
    lf = read_table("estimated_loadfactors", DB)
    leak = read_table("schiphol_leakage", DB)
    source = st.session_state.get("hist_source") or L("tabblad Historic GRQ in ", "Historic GRQ sheet in ") \
        + st.session_state.source
    if hist.empty:
        st.info(L("Er is geen historische data. Upload de historische GRQ-data in de zijbalk, of voeg een tabblad "
                  "**Historic GRQ** toe aan je Excel.",
                  "There is no historical data. Upload the historical GRQ data in the sidebar, or add a "
                  "**Historic GRQ** sheet to your Excel."))
    else:
        st.caption(L(f"Bron historisch: {source}. Alleen bestemmingen uit Proposal Investigation. "
                     "Voorspelling: tabblad Estimated Loadfactors (MKmetric).",
                     f"Historical source: {source}. Only destinations from Proposal Investigation. "
                     "Forecast: Estimated Loadfactors sheet (MKmetric)."))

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
                "hist_years": (f"{int(h['year'].min())}–{int(h['year'].max())} ({len(h)} " + L("jaar", "years") + ")")
                if len(h) else None,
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
                pct = r["forecast_pax"] / r["hist_peak"] * 100 - 100
                delta = (f"{'+' if pct >= 0 else ''}{num(pct)}% " + L("t.o.v. piek", "vs peak")
                         + f" {int(r['hist_peak_year'])}")
                cols[i].metric(f"{r['destination']} · " + L("voorspelling", "forecast"), num(r["forecast_pax"]),
                               delta=delta, delta_color="off")
            elif pd.notna(r["forecast_pax"]):
                cols[i].metric(f"{r['destination']} · " + L("voorspelling (geen historische data)",
                                                            "forecast (no historical data)"),
                               num(r["forecast_pax"]))

        st.subheader(L("Passagiers per jaar: historisch en voorspeld", "Passengers per year: historical and forecast"))
        h_plot = hist[hist["destination"].isin(comp["destination"])].dropna(subset=["pax"])
        if len(h_plot):
            colors = LINE_PALETTE[: comp["destination"].nunique()]
            scale = alt.Scale(domain=list(comp["destination"]), range=colors)
            lines = alt.Chart(h_plot).mark_line(point=True).encode(
                x=alt.X("year:Q", title=None, axis=alt.Axis(format="d", tickMinStep=1),
                        scale=alt.Scale(zero=False)),
                y=alt.Y("pax:Q", title=L("Passagiers per jaar", "Passengers per year")),
                color=alt.Color("destination:N", scale=scale, title=L("Bestemming", "Destination")),
                tooltip=["destination", "year", alt.Tooltip("pax:Q", format=",.0f", title="Pax incl. transit")])
            fc = comp.dropna(subset=["forecast_pax"])
            rules = alt.Chart(fc).mark_rule(strokeDash=[6, 4], strokeWidth=2).encode(
                y="forecast_pax:Q", color=alt.Color("destination:N", scale=scale),
                tooltip=["destination", alt.Tooltip("forecast_pax:Q", format=",.0f",
                                                    title=L("Voorspelling MKmetric", "MKmetric forecast"))])
            st.altair_chart((lines + rules).properties(height=360), use_container_width=True)
            st.caption(L("Doorgetrokken lijn: werkelijke passagiers GRQ (incl. transit). "
                         "Stippellijn: voorspelling MKmetric (All pax, Estimated Loadfactors).",
                         "Solid line: actual GRQ passengers (incl. transit). "
                         "Dashed line: MKmetric forecast (All pax, Estimated Loadfactors)."))

        st.subheader(L("Vergelijking per bestemming", "Comparison per destination"))
        st.dataframe(comp.dropna(axis=1, how="all"), hide_index=True, width="stretch", column_config={
            "destination": L("Bestemming", "Destination"), "city": "City", "pax_type": "PAX Type",
            "forecast_pax": st.column_config.NumberColumn(L("Voorspelling pax", "Forecast pax"), format="%d"),
            "forecast_local": st.column_config.NumberColumn(L("Voorspelling local", "Forecast local"), format="%d"),
            "forecast_slf": st.column_config.NumberColumn(L("Voorspelling SLF %", "Forecast SLF %"), format="%.1f"),
            "forecast_flights": st.column_config.NumberColumn(L("Voorspelling vluchten", "Forecast flights"), format="%d"),
            "hist_years": L("Historische jaren", "Historical years"),
            "hist_peak": st.column_config.NumberColumn(L("Historisch piek", "Historical peak"), format="%d"),
            "hist_peak_year": st.column_config.NumberColumn(L("Piekjaar", "Peak year"), format="%d"),
            "hist_avg": st.column_config.NumberColumn(L("Historisch gemiddeld", "Historical average"), format="%d"),
            "hist_last_pre_covid": st.column_config.NumberColumn(L("Laatste t/m 2019", "Latest up to 2019"), format="%d"),
            "hist_ex_transit_peak": st.column_config.NumberColumn(L("Piek ex transit", "Peak ex transit"), format="%d"),
            "hist_lf": st.column_config.NumberColumn(L("Historisch LF %", "Historical LF %"), format="%.1f"),
            "leak_latest": st.column_config.NumberColumn("Schiphol leakage", format="%d"),
            "leak_year": st.column_config.NumberColumn(L("Leakage-jaar", "Leakage year"), format="%d"),
            "ratio_peak": st.column_config.NumberColumn(L("Voorspelling / piek %", "Forecast / peak %"), format="%.0f"),
        })
        no_hist = comp.loc[comp["hist_peak"].isna(), "destination"].tolist()
        if no_hist:
            st.info(L("Geen historische data voor: ", "No historical data for: ") + ", ".join(no_hist) + ".")

        with st.expander(L("Waar moet je op letten bij deze vergelijking?", "What to keep in mind with this comparison?")):
            st.markdown(L("""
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
""", """
- **Definitions differ.** Historical figures are the actual GRQ passengers on the route
  (*Pax incl. transit*, all directions combined). The forecast is *All pax* from MKmetric
  (Estimated Loadfactors). Check whether both cover the same period and directions.
- **Transit is not the same as transfer.** Transit passengers stay on board during a stopover.
  MKmetric's *Transfer pax* change to another flight. Compare *Peak ex transit* with *Forecast local*.
- **Different circumstances.** The historical figures belong to a different airline, aircraft,
  frequency and season. 2020 and 2021 are not representative because of COVID.
- **Schiphol leakage** shows how many passengers from the catchment currently fly to this destination
  via Schiphol (one-way). That is the market GRQ could win back.
"""))

        st.subheader(L("Historische gegevens", "Historical data"))
        hist_view = hist[hist["destination"].isin(comp["destination"])].drop(columns="id").dropna(axis=1, how="all")
        st.dataframe(hist_view, hide_index=True, width="stretch", column_config={
            **labels("historic_grq"),
            "year": st.column_config.NumberColumn("Year", format="%d"),
            "pax": st.column_config.NumberColumn("Pax incl. transit", format="%d"),
            "pax_ex_transit": st.column_config.NumberColumn("Pax ex transit", format="%d"),
            "transit": st.column_config.NumberColumn("Transit", format="%d"),
            "flights": st.column_config.NumberColumn("Flights", format="%d"),
            "load_factor": st.column_config.NumberColumn("Load factor", format="%.3f"),
        })

elif page == "tables":
    table = st.sidebar.selectbox(L("Tabel", "Table"), list(TABLES), format_func=table_title)
    banner(table_title(table), st.session_state.source)
    df = read_table(table, DB)

    tab_view, tab_edit = st.tabs([L("Bekijken", "View"), L("Bewerken", "Edit")])

    with tab_view:
        shown = filter_frame(table, df, key=table)
        st.caption(L(f"{num(len(shown))} van {num(len(df))} rijen", f"{num(len(shown))} of {num(len(df))} rows"))
        st.dataframe(shown, column_config=column_config(table), hide_index=True, width="stretch")
        st.download_button(L("Download als CSV", "Download as CSV"),
                           shown.drop(columns="id").to_csv(index=False).encode("utf-8"),
                           file_name=f"{table}.csv", mime="text/csv")
        num_cols = [c for c, t in col_types(table).items() if t in ("int", "real")]
        if num_cols and len(shown):
            with st.expander(L("Statistieken", "Statistics")):
                st.dataframe(shown[num_cols].rename(columns=labels(table)).describe().T, width="stretch")

    with tab_edit:
        st.caption(L("Je bewerkt de gegevens uit je upload. Wijzigingen zijn alleen voor jou zichtbaar; "
                     "download ze via Export.",
                     "You are editing the data from your upload. Changes are only visible to you; "
                     "download them via Export."))
        st.caption(L("Klik in een cel om te wijzigen. Rijen toevoegen kan onderaan; "
                     "verwijderen door rijen te selecteren en op het prullenbakje te klikken.",
                     "Click a cell to change it. Add rows at the bottom; delete rows by selecting them and "
                     "clicking the bin icon."))
        edited = st.data_editor(df, column_config=column_config(table), num_rows="dynamic",
                                hide_index=True, width="stretch", key=f"editor_{table}_{DB.name}")
        if st.button(L("Wijzigingen opslaan", "Save changes"), type="primary"):
            write_table(table, edited.drop(columns="id", errors="ignore"), DB)
            st.toast(L("Opgeslagen", "Saved"))
            st.rerun()

elif page == "sql":
    banner(L("SQL-query", "SQL query"), L("Alleen-lezen query's op de actieve gegevens",
                                          "Read-only queries on the active data"))
    st.caption(L("Tabellen: ", "Tables: ") + ", ".join(f"`{t}`" for t in TABLES))
    with st.expander(L("Kolommen per tabel", "Columns per table")):
        for t, spec in TABLES.items():
            st.markdown(f"**{t}**: " + ", ".join(f"`{c[1]}`" for c in spec["columns"]))
    example = ("SELECT routing, frequency_per_week, pax_from_catchment\n"
               "FROM route_competitors\nWHERE routing LIKE '%AGP%'\n"
               "ORDER BY pax_from_catchment DESC\nLIMIT 10;")
    sql = st.text_area("Query", example, height=160)
    if st.button(L("Uitvoeren", "Run"), type="primary"):
        try:
            result = run_select(sql, DB)
            st.caption(L(f"{num(len(result))} rijen", f"{num(len(result))} rows"))
            st.dataframe(result, hide_index=True, width="stretch")
            st.download_button(L("Download resultaat (CSV)", "Download result (CSV)"),
                               result.to_csv(index=False).encode("utf-8"), file_name="query.csv", mime="text/csv")
        except Exception as e:
            st.error(L(f"Fout in query: {e}", f"Query error: {e}"))

elif page == "settings":
    banner(L("Instellingen", "Settings"), L("Gewichten en parameters van de Route Potential Score",
                                            "Weights and parameters of the Route Potential Score"))
    S = current_settings()
    D = DEFAULT_SETTINGS
    st.write(L("Standaard staan hier de waarden uit de bronnen. Wijzigingen gelden alleen in jouw sessie; "
               "na het sluiten van het tabblad staan de bronwaarden weer klaar.",
               "By default the values from the sources are shown here. Changes apply to your session only; "
               "after closing the tab the source values are restored."))
    show_weight_warnings()
    SRC = L("Bronwaarde", "Source value")

    def pct(label, value, default, key, help_text=None):
        return st.number_input(label, 0.0, 100.0, round(value * 100, 1), 0.1, format="%.1f", key=key,
                               help=(help_text + " · " if help_text else "") + f"{SRC}: {num(default * 100, 1)}%")

    with st.form("settings_form"):
        st.subheader(L("Gewichten business", "Business weights"))
        st.caption(L("Bron: Koma e.a. (2025) [1]. Demand 22,6 · Connectivity 20,8 · Headroom 9,0 → gedeeld door 52,4.",
                     "Source: Koma et al. (2025) [1]. Demand 22.6 · Connectivity 20.8 · Headroom 9.0 → divided by 52.4."))
        c = st.columns(3)
        with c[0]:
            b_dem = pct("Demand (%)", S.w_business["demand"], D.w_business["demand"], "b_dem",
                        L("bevolking, inkomen, toerisme, economy- en business-passagiers",
                          "population, income, tourism, economy and business passengers"))
        with c[1]:
            b_con = pct("Connectivity (%)", S.w_business["connectivity"], D.w_business["connectivity"], "b_con",
                        L("overstappende passagiers", "connecting passengers"))
        with c[2]:
            b_hea = pct("Headroom (%)", S.w_business["headroom"], D.w_business["headroom"], "b_hea",
                        L("ticketprijs, aantal en frequentie van concurrenten",
                          "fare, number and frequency of competitors"))
        st.caption(L("Totaal", "Total") + f": **{num(b_dem + b_con + b_hea, 1)}%**")

        st.subheader(L("Gewichten non-business", "Non-business weights"))
        st.caption(L("Bron: Koma e.a. (2025) [1]. Demand 22,6 · Headroom 9,0 · Routekosten 11,6 · "
                     "Afstand × brandstof 31,4 → gedeeld door 74,6.",
                     "Source: Koma et al. (2025) [1]. Demand 22.6 · Headroom 9.0 · Route cost 11.6 · "
                     "Distance × fuel 31.4 → divided by 74.6."))
        c = st.columns(4)
        with c[0]:
            n_dem = pct("Demand (%)", S.w_non_business["demand"], D.w_non_business["demand"], "n_dem")
        with c[1]:
            n_hea = pct("Headroom (%)", S.w_non_business["headroom"], D.w_non_business["headroom"], "n_hea")
        with c[2]:
            n_tax = pct(L("Vliegbelasting (%)", "Air passenger tax (%)"), S.w_non_business["tax"],
                        D.w_non_business["tax"], "n_tax", L("routekosten in [1]", "route cost in [1]"))
        with c[3]:
            n_dis = pct(L("Afstand (%)", "Distance (%)"), S.w_non_business["distance"], D.w_non_business["distance"],
                        "n_dis", L("afstand × brandstof in [1]", "distance × fuel in [1]"))
        st.caption(L("Totaal", "Total") + f": **{num(n_dem + n_hea + n_tax + n_dis, 1)}%**")

        st.subheader("Market Headroom")
        h_fac = st.number_input(L("Factor in min((100% − Max Choice Prob) × factor, 100)",
                                  "Factor in min((100% − Max Choice Prob) × factor, 100)"), 0.1, 20.0,
                                float(S.headroom_factor), 0.1,
                                help=f"{SRC}: {num(D.headroom_factor, 1)} " + L(
                                    "(uit de oorspronkelijke opdracht, geen externe bron)",
                                    "(from the original assignment, no external source)"))

        st.subheader(L("Vliegbelasting", "Air passenger tax"))
        st.caption(L("De tarieven en afstandsklassen komen uit het tabblad **Air Passenger Tax** van je Excel, en de "
                     "EU-landen uit **EU Countries**. Aanpassen doe je in de Excel.",
                     "The rates and distance bands come from the **Air Passenger Tax** sheet of your Excel, and the "
                     "EU countries from **EU Countries**. Change them in the Excel."))

        st.subheader(L("Afstand (non-business)", "Distance (non-business)"))
        st.caption(L("Eigen aanname, geen externe bron. Tussen de ideale grenzen 100 punten, daarbuiten "
                     "lineair aflopend tot 0 punten.",
                     "Own assumption, no external source. 100 points within the ideal range, decreasing "
                     "linearly to 0 points outside it."))
        c = st.columns(4)
        d_z1 = c[0].number_input(L("0 punten onder (km)", "0 points below (km)"), 0.0, 20000.0, float(S.dist_zero_min), 100.0, format="%.0f")
        d_i1 = c[1].number_input(L("Ideaal vanaf (km)", "Ideal from (km)"), 0.0, 20000.0, float(S.dist_ideal_min), 100.0, format="%.0f")
        d_i2 = c[2].number_input(L("Ideaal tot (km)", "Ideal up to (km)"), 0.0, 20000.0, float(S.dist_ideal_max), 100.0, format="%.0f")
        d_z2 = c[3].number_input(L("0 punten boven (km)", "0 points above (km)"), 0.0, 20000.0, float(S.dist_zero_max), 100.0, format="%.0f")

        st.subheader(L("Haalbaarheid (drempels)", "Feasibility (thresholds)"))
        st.caption(L("Eigen aannames, geen externe bron. Bepalen het oordeel op de pagina Haalbaarheid.",
                     "Own assumptions, no external source. They determine the verdict on the Feasibility page."))
        c = st.columns(4)
        f_sg = c[0].number_input(L("Score voldoende vanaf", "Score sufficient from"), 0.0, 100.0, float(S.feas_score_good), 1.0, format="%.0f")
        f_sm = c[1].number_input(L("Score niet feasible onder", "Score not feasible below"), 0.0, 100.0, float(S.feas_score_min), 1.0, format="%.0f")
        f_lg = c[2].number_input(L("SLF voldoende vanaf (%)", "SLF sufficient from (%)"), 0.0, 200.0, float(S.feas_slf_good), 1.0, format="%.0f")
        f_lm = c[3].number_input(L("SLF niet feasible onder (%)", "SLF not feasible below (%)"), 0.0, 200.0, float(S.feas_slf_min), 1.0, format="%.0f")
        c = st.columns(4)
        f_hl = c[0].number_input(L("Historisch conservatief onder (%)", "Historically conservative below (%)"), 0.0, 1000.0, float(S.feas_hist_low), 5.0, format="%.0f")
        f_hh = c[1].number_input(L("Historisch optimistisch boven (%)", "Historically optimistic above (%)"), 0.0, 1000.0, float(S.feas_hist_high), 5.0, format="%.0f")
        f_hm = c[2].number_input(L("Headroom minimaal", "Minimum headroom"), 0.0, 100.0, float(S.feas_headroom_min), 1.0, format="%.0f")

        c = st.columns([1, 2, 3])
        save = c[0].form_submit_button(L("Opslaan", "Save"), type="primary")
        save_scaled = c[1].form_submit_button(L("Opslaan en schalen naar 100%", "Save and scale to 100%"))

    if save or save_scaled:
        errors = []
        bw = {"demand": b_dem, "connectivity": b_con, "headroom": b_hea}
        nw = {"demand": n_dem, "headroom": n_hea, "tax": n_tax, "distance": n_dis}
        for name, w in (("Business", bw), ("Non-business", nw)):
            if sum(w.values()) <= 0:
                errors.append(L(f"{name}: de gewichten zijn samen 0%.", f"{name}: the weights add up to 0%."))
        if not f_sm <= f_sg:
            errors.append(L("Haalbaarheid: 'score niet feasible onder' moet ≤ 'score voldoende vanaf' zijn.",
                            "Feasibility: 'score not feasible below' must be ≤ 'score sufficient from'."))
        if not f_lm <= f_lg:
            errors.append(L("Haalbaarheid: 'SLF niet feasible onder' moet ≤ 'SLF voldoende vanaf' zijn.",
                            "Feasibility: 'SLF not feasible below' must be ≤ 'SLF sufficient from'."))
        if not f_hl <= f_hh:
            errors.append(L("Haalbaarheid: de historische ondergrens moet ≤ de bovengrens zijn.",
                            "Feasibility: the historical lower limit must be ≤ the upper limit."))
        if not d_z1 < d_i1 <= d_i2 < d_z2:
            errors.append(L("Afstand: de grenzen moeten oplopen (0 punten onder < ideaal vanaf ≤ ideaal tot "
                            "< 0 punten boven).",
                            "Distance: the limits must increase (0 points below < ideal from ≤ ideal up to "
                            "< 0 points above)."))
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
                dist_ideal_min=d_i1, dist_ideal_max=d_i2, dist_zero_min=d_z1, dist_zero_max=d_z2,
                feas_score_good=f_sg, feas_score_min=f_sm, feas_slf_good=f_lg, feas_slf_min=f_lm,
                feas_hist_low=f_hl, feas_hist_high=f_hh, feas_headroom_min=f_hm,
            ).to_dict()
            st.toast(L("Instellingen opgeslagen", "Settings saved"))
            st.rerun()

    if st.button(L("Terug naar bronwaarden", "Restore source values")):
        st.session_state.settings = DEFAULT_SETTINGS.to_dict()
        for k in ["b_dem", "b_con", "b_hea", "n_dem", "n_hea", "n_tax", "n_dis"]:
            st.session_state.pop(k, None)
        st.rerun()

    with st.expander(L("Hoe zijn de gewichten afgeleid?", "How were the weights derived?")):
        st.markdown(L("""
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
""", """
Koma et al. (2025) asked nine Turkish Airlines experts to compare criteria for new routes pairwise
(AHP). The global weights that belong to the components of this model:

| Component | Criteria in the source | Weight |
|---|---|---|
| Demand | population 2.1 + income 5.4 + tourism 7.5 + economy 4.3 + business 3.3 | 22.6% |
| Connectivity | connecting passengers | 20.8% |
| Headroom | fare 1.2 + number of competitors 2.3 + competitor frequency 5.6 | 9.0% |
| Air passenger tax | route cost | 11.6% |
| Distance | distance × fuel | 31.4% |

Criteria not in the formula (cargo 4.6%) are left out. The rest is divided by the total per formula,
so that the weights add up to 100%.

**Caveats:** the source concerns a network carrier with a hub, where connecting passengers weigh
more than at a regional airport. In the source, distance is a cost item (shorter is cheaper); in this
model an ideal range applies.
"""))
        st.markdown(sources_md())

elif page == "export":
    banner("Export", st.session_state.source)
    data = {t: read_table(t, DB) for t in TABLES}
    st.write(L("Download de actieve gegevens, inclusief je wijzigingen.",
               "Download the active data, including your changes."))
    c1, c2 = st.columns(2)
    excel = to_excel_bytes(data)
    scores = get_scores(data)
    if len(scores):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(excel))
        ws = wb.create_sheet("Route Potential Score")
        out = translate_score_values(scores.drop(columns="incomplete")).rename(columns=score_labels())
        ws.append(list(out.columns))
        for row in out.itertuples(index=False):
            ws.append([None if pd.isna(v) else v for v in row])
        ws3 = wb.create_sheet(L("Haalbaarheid", "Feasibility"))
        ws3.append(["Route", "City", "Segment", L("Oordeel", "Verdict"), "Score", "SLF %",
                    L("Min. SLF voorwaardelijk %", "Min. SLF conditional %"), "Min. SLF feasible %", "Hist. LF %",
                    "Pax (MKmetric)", L("Toets", "Check"), L("Resultaat", "Result"), L("Toelichting", "Explanation"),
                    L("Wat is nodig", "What is needed")])
        for r in feasibility.assess(scores, data["estimated_loadfactors"], data["historic_grq"],
                                    data["schiphol_leakage"], current_settings()):
            for j, (name, res, txt) in enumerate(r["checks"]):
                ws3.append([r["route"], r["city"], r["segment"], feasibility.verdict_label(r["verdict"]), r["score"],
                            r["slf"], r["min_lf"]["conditional"], r["min_lf"]["feasible"],
                            round(r["hist_lf"]["avg"], 1) if r["hist_lf"] else None, r["all_pax"],
                            name, feasibility.result_label(res), txt, r["advice"] if j == 0 else None])
        ws2 = wb.create_sheet(L("Instellingen score", "Score settings"))
        S = current_settings()
        ws2.append([L("Instelling", "Setting"), L("Waarde", "Value"), L("Bron", "Source")])
        src1 = L("Koma e.a. (2025)", "Koma et al. (2025)") + ", doi.org/10.1108/JM2-07-2024-0222"
        own = L("Eigen aanname", "Own assumption")
        for k, v in S.w_business.items():
            ws2.append([L(f"Gewicht business: {k} (%)", f"Weight business: {k} (%)"), round(v * 100, 2), src1])
        for k, v in S.w_non_business.items():
            ws2.append([L(f"Gewicht non-business: {k} (%)", f"Weight non-business: {k} (%)"), round(v * 100, 2), src1])
        ws2.append([L("Headroom-factor", "Headroom factor"), S.headroom_factor,
                    L("Oorspronkelijke opdracht", "Original assignment")])
        ws2.append([L("Vliegbelasting, EU-landen, luchthavens", "Air passenger tax, EU countries, airports"),
                    L("zie tabbladen Air Passenger Tax, EU Countries, Airports", "see sheets Air Passenger Tax, "
                      "EU Countries, Airports"), L("kolom Source in die tabbladen", "Source column in those sheets")])
        for label, v in [(L("Afstand 0 punten onder (km)", "Distance 0 points below (km)"), S.dist_zero_min),
                         (L("Afstand ideaal vanaf (km)", "Distance ideal from (km)"), S.dist_ideal_min),
                         (L("Afstand ideaal tot (km)", "Distance ideal up to (km)"), S.dist_ideal_max),
                         (L("Afstand 0 punten boven (km)", "Distance 0 points above (km)"), S.dist_zero_max),
                         (L("Score voldoende vanaf", "Score sufficient from"), S.feas_score_good),
                         (L("Score niet feasible onder", "Score not feasible below"), S.feas_score_min),
                         (L("SLF voldoende vanaf (%)", "SLF sufficient from (%)"), S.feas_slf_good),
                         (L("SLF niet feasible onder (%)", "SLF not feasible below (%)"), S.feas_slf_min)]:
            ws2.append([label, v, own])
        if S.to_dict() != DEFAULT_SETTINGS.to_dict():
            ws2.append([])
            ws2.append([L("Let op: aangepaste instellingen, afwijkend van de bronwaarden.",
                          "Note: custom settings, different from the source values.")])
        buf = io.BytesIO()
        wb.save(buf)
        excel = buf.getvalue()
    c1.download_button(L("Download alles als Excel", "Download everything as Excel"), excel,
                       file_name="grq-export.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    c2.download_button(L("Download database (grq.db)", "Download database (grq.db)"), Path(DB).read_bytes(),
                       file_name="grq.db", mime="application/octet-stream")
    st.caption(L("De Excel-export heeft dezelfde tabbladen als het origineel, dus je kunt hem later weer uploaden.",
                 "The Excel export has the same sheets as the original, so you can upload it again later."))
