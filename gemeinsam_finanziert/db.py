"""SQLite + SQLModel — eigener DB-Pfad, WAL-gehärtet (Legacy §18/§20).

WAL + `busy_timeout` + `foreign_keys`: robust für gleichzeitige Zugriffe mit genau
**einem** uvicorn-Worker — die vorgesehene Betriebsart (Legacy §18). Der DB-Pfad kommt
aus `GF_DB` (Default: `gemeinsam-finanziert.db` im Arbeitsverzeichnis).

`init_db()` legt die Tabellen auf der **eigenen** Metadata an (models.py) und zieht neue
Spalten additiv nach — idempotent und live-DB-sicher (nur Hinzufügen, nie Drop/Rename),
darum bei jedem Start gefahrlos aufrufbar.
"""

from __future__ import annotations

import os

from sqlalchemy import event, text
from sqlmodel import Session, create_engine

DB_PATH = os.environ.get("GF_DB", "gemeinsam-finanziert.db")
_engine = create_engine(
    f"sqlite:///{DB_PATH}",
    echo=False,
    connect_args={"check_same_thread": False},
)


@event.listens_for(_engine, "connect")
def _haerten(dbapi_conn, _rec):
    """SQLite für gleichzeitige Zugriffe härten: WAL (Leser + ein Schreiber parallel),
    `busy_timeout` (kurz warten statt sofort 'locked'), Fremdschlüssel an."""
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


# Additive Spalten-Migrationen: `create_all` legt fehlende **Tabellen** an, aber **keine**
# neuen Spalten in einer schon existierenden Tabelle. Für eine laufende Live-DB heißt das:
# nach einem Modell-Zuwachs fehlen die Spalten. Diese Liste wird in `init_db()` idempotent
# nachgezogen (`ALTER TABLE … ADD COLUMN`, live-DB-sicher — nur Hinzufügen, nie Drop/Rename).
# Format: (Tabelle, Spalte, SQL-Typ + Default). Reihenfolge egal.
#
# Eine **ganz neue Tabelle** (z. B. `seite`, die Inhaltsseiten) braucht hier **keinen** Eintrag:
# `M.metadata.create_all` legt fehlende Tabellen ohnehin idempotent + live-DB-sicher an (rührt
# vorhandene nicht an). `_ADD_COLUMNS`/`_migriere` decken **nur** neue Spalten an **bestehenden**
# Tabellen ab — der einzige Fall, den `create_all` nicht abfängt.
_ADD_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("posten", "target_revision", "INTEGER NOT NULL DEFAULT 0"),
    ("projekt", "beschreibung", "TEXT NOT NULL DEFAULT ''"),  # Ankommens-Texte
    ("projekt", "kontakt", "TEXT NOT NULL DEFAULT ''"),
    ("projekt", "links", "TEXT NOT NULL DEFAULT ''"),
    ("projekt", "theme", "TEXT NOT NULL DEFAULT 'klassisch'"),  # Darstellung (models.THEMES)
    ("zugang", "onboarding_fertig", "BOOLEAN NOT NULL DEFAULT 0"),  # Ankommens-Tor
)

# Nachgezogene **Indizes** an bestehenden Tabellen (analog zu `_ADD_COLUMNS`: `create_all` legt
# Indizes nur mit neuen Tabellen an). Die Namen entsprechen den `Index(...)`-Definitionen in
# models.py — auf frischen DBs sind sie schon da (IF NOT EXISTS macht das idempotent).
_ADD_INDIZES: tuple[str, ...] = (
    # genau eine Bereitschaft je (Person, Posten) — s. models.Bereitschaft
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_bereitschaft_person_posten"
    " ON bereitschaft (token, posten_id)",
)


def _migriere(conn) -> None:
    """Fehlende Spalten additiv nachziehen (idempotent). Liest die vorhandenen Spalten je Tabelle
    via `PRAGMA table_info` und führt `ADD COLUMN` nur für wirklich fehlende aus — so ist der
    Aufruf gefahrlos wiederholbar (jeder Start, jeder Test-Run) und rührt vorhandene Daten nicht an."""
    for tabelle in {t for t, _, _ in _ADD_COLUMNS}:
        vorhanden = {
            row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({tabelle})").fetchall()
        }
        if not vorhanden:
            continue  # Tabelle existiert noch nicht — `create_all` legt sie mit allen Spalten an.
        for tab, spalte, ddl in _ADD_COLUMNS:
            if tab == tabelle and spalte not in vorhanden:
                conn.execute(text(f"ALTER TABLE {tab} ADD COLUMN {spalte} {ddl}"))
    for ddl in _ADD_INDIZES:
        conn.execute(text(ddl))


def init_db() -> None:
    """Tabellen anlegen + additive Spalten nachziehen (idempotent).

    Erzeugt auf der **eigenen** Metadata (`models.metadata`) — sie trägt ausschließlich die
    Tabellen dieses Pakets. Danach zieht `_migriere` neue Spalten live-DB-sicher nach
    (nur ADD COLUMN)."""
    from gemeinsam_finanziert import models as M

    M.metadata.create_all(_engine)
    with _engine.begin() as conn:
        _migriere(conn)


def get_session():
    """FastAPI-Dependency: eine Session je Request."""
    with Session(_engine) as session:
        session.exec(text("BEGIN"))
        yield session


def session() -> Session:
    """Eine Session außerhalb des Request-Zyklus (Skripte, Tests)."""
    return Session(_engine)


def write_session():
    """Serialize a read/modify/write sequence on SQLite before reading the target."""
    with Session(_engine) as session:
        session.exec(text("BEGIN IMMEDIATE"))
        yield session
