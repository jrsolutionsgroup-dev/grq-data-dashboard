"""
Taal (Nederlands / Engels) voor de app.

L("Nederlandse tekst", "English text") geeft de tekst in de gekozen taal.
num(1234.5, 1) geeft '1.234,5' in het Nederlands en '1,234.5' in het Engels.
Buiten Streamlit (bijv. losse scripts) is de taal altijd Nederlands.
"""

LANGS = {"nl": "Nederlands", "en": "English"}


def lang() -> str:
    try:
        from streamlit.runtime import exists
        if not exists():
            return "nl"
        import streamlit as st
        return st.session_state.get("lang", "nl")
    except Exception:
        return "nl"


def L(nl: str, en: str) -> str:
    return en if lang() == "en" else nl


def num(v, dec: int = 0) -> str:
    if v is None:
        return "–"
    try:
        import math
        if isinstance(v, float) and math.isnan(v):
            return "–"
    except Exception:
        pass
    s = f"{v:,.{dec}f}"
    if lang() == "en":
        return s
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
