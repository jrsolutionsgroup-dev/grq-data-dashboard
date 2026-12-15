"""Hulpfuncties voor de SQLite-database."""

import sqlite3
from pathlib import Path

import pandas as pd

from schema import SQL_TYPES, TABLES

def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def create_table(con: sqlite3.Connection, table: str) -> None:
    cols = ", ".join(f'"{c[1]}" {SQL_TYPES[c[3]]}' for c in TABLES[table]["columns"])
    con.execute(f'DROP TABLE IF EXISTS "{table}"')
    con.execute(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY AUTOINCREMENT, {cols})')


def ensure_tables(path: Path) -> list[str]:
    """Maakt tabellen aan die nog niet bestaan (bijv. een database van vóór een update)."""
    added = []
    with connect(path) as con:
        existing = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in TABLES:
            if table not in existing:
                create_table(con, table)
                added.append(table)
            else:
                cols = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
                for _, col, _, kind in TABLES[table]["columns"]:
                    if col not in cols:
                        con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{col}" {SQL_TYPES[kind]}')
    return added


def read_table(table: str, path: Path) -> pd.DataFrame:
    with connect(path) as con:
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        if not exists:
            cols = ["id"] + [c[1] for c in TABLES[table]["columns"]]
            return pd.DataFrame(columns=cols)
        return pd.read_sql_query(f'SELECT * FROM "{table}" ORDER BY id', con)


def write_table(table: str, df: pd.DataFrame, path: Path) -> None:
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


def run_select(sql: str, path: Path) -> pd.DataFrame:
    """Voert een alleen-lezen query uit (SELECT / WITH)."""
    uri = f"file:{path}?mode=ro"
    with sqlite3.connect(uri, uri=True) as con:
        return pd.read_sql_query(sql, con)
