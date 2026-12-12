"""Hulpfuncties voor de SQLite-database."""

import sqlite3
from pathlib import Path

import pandas as pd

from schema import SQL_TYPES, TABLES

DB_PATH = Path(__file__).parent / "data" / "grq.db"


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def create_table(con: sqlite3.Connection, table: str) -> None:
    cols = ", ".join(f'"{c[1]}" {SQL_TYPES[c[3]]}' for c in TABLES[table]["columns"])
    con.execute(f'DROP TABLE IF EXISTS "{table}"')
    con.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY AUTOINCREMENT, {cols})')


def read_table(table: str, path: Path = DB_PATH) -> pd.DataFrame:
    with connect(path) as con:
        return pd.read_sql_query(f'SELECT * FROM "{table}" ORDER BY id', con)


def write_table(table: str, df: pd.DataFrame, path: Path = DB_PATH) -> None:
    """Vervangt alle rijen van een tabel door de rijen in df (zonder id-kolom)."""
    cols = [c[1] for c in TABLES[table]["columns"]]
    df = df.reindex(columns=cols)
    df = df.dropna(how="all").reset_index(drop=True)
    df = df.astype(object).where(pd.notna(df), None)
    with connect(path) as con:
        create_table(con, table)
        placeholders = ", ".join("?" for _ in cols)
        names = ", ".join(f'"{c}"' for c in cols)
        con.executemany(
            f'INSERT INTO "{table}" ({names}) VALUES ({placeholders})',
            df.itertuples(index=False, name=None),
        )


def run_select(sql: str, path: Path = DB_PATH) -> pd.DataFrame:
    """Voert een alleen-lezen query uit (SELECT / WITH)."""
    uri = f"file:{path}?mode=ro"
    with sqlite3.connect(uri, uri=True) as con:
        return pd.read_sql_query(sql, con)
