"""Datenmodell (Legacy §12) — bewusst minimal, nur Geld.

Fünf Tabellen: Projekt · Posten · Zugang (Person) · Bereitschaft · Seite (Inhaltsseiten).

Beträge intern **cent-genau** (`*_cent`, `int`, kein Float); die Rundung auf ganze/5 €
passiert erst bei der Abrechnung/Anzeige (Legacy §5/§12), nicht im Speicher. Eigene DB
(`GF_DB`): `init_db()` legt genau diese Tabellen an (db.py).
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from sqlalchemy import Index, MetaData
from sqlalchemy.orm import registry as _Registry
from sqlmodel import Field, SQLModel

# Eigene Metadata/Registry — die Tabellen landen NICHT in der globalen `SQLModel.metadata`.
# So kollidieren sie nie mit anderen SQLModel-Paketen im selben Prozess (z. B. in Tests),
# und ein fremdes, unfiltertes `create_all` legt sie nie in einer fremden DB an.
metadata = MetaData()
_registry = _Registry(metadata=metadata)


class Basis(SQLModel, registry=_registry):
    """Gemeinsame Basis aller Tabellen — bindet sie an die eigene Metadata."""


class Rolle(str, Enum):
    """Die drei Rollen (Legacy §8). Rollen-Vererbung:
    Oberadmin ⊇ Posten-Verantwortliche:r (für eigenen Posten) ⊇ Teilnehmer:in."""

    TEILNEHMER = "teilnehmer"
    POSTEN_VERANTWORTLICH = "posten_verantwortlich"
    OBERADMIN = "oberadmin"


# Die wählbaren Darstellungen (Themes) der Instanz: „klassisch" = die ruhige, helle
# Grundgestaltung; „waldtal" = das illustrierte Wald-Design (Pergament/Holz, static/waldtal.css).
# Erster Eintrag = Default; unbekannte Werte werden in den Routen hierauf geklemmt (§19).
THEMES: tuple[str, ...] = ("klassisch", "waldtal")


class Projekt(Basis, table=True):
    """Das eine Projekt/Vorhaben dieser Instanz (eine Instanz = eine Gruppe, ein Projekt)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    titel: str = ""
    kleingruppen_schwelle: int = 4   # §9 — ab so vielen Beitragenden wird die Summe gezeigt
    rundung_euro: int = 5            # §5 — ∈ {1, 5}; bevorzugtes Raster für alle
    rest_an: str = "oberadmin"       # §5 — Altspalte, ohne Rechenwirkung
    theme: str = "klassisch"         # Darstellung ∈ THEMES — im Wizard gewählt, in der Verwaltung änderbar
    # Ankommens-/Onboarding-Texte: erscheinen auf der Ankommens-Seite (`/ankommen`), gepflegt
    # vom Oberadmin auf `/admin`. Reiner Anzeige-Text (autoescaped), kein Geld.
    beschreibung: str = ""           # Lang-Text „worum geht es" (Absätze über Leerzeilen)
    kontakt: str = ""                # Person/Weg für Rückfragen (Freitext)
    links: str = ""                  # Infos/Links — zeilenweise (eine URL je Zeile)


class Posten(Basis, table=True):
    """Ein Geld-Posten — alle gleichrangig, keine Priorität, keine Kategorie (§2/§6).

    `betrag_cent` NULL ⇒ Phase A (nur Bereitschaft sammeln); gesetzt ⇒ Phase B (Abrechnung)
    — der einzige Unterschied zwischen den Posten ist, *wann* das Ziel K gesetzt wird (§4).
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    titel: str = ""
    target_revision: int = 0
    betrag_cent: Optional[int] = None  # K — NULL = Phase A, gesetzt = Phase B (§4)
    # Wer K setzen darf (§4b/§8): der/die Posten-Verantwortliche:r. Quelle der Wahrheit für
    # den Rechte-Check „darf K setzen" (Oberadmin darf es zusätzlich, Rollen-Vererbung).
    verantwortlich_token: Optional[str] = Field(default=None, foreign_key="zugang.token")


class Zugang(Basis, table=True):
    """Eine Person = ein benannter Capability-Link (§8). Token ist die Identität —
    keine Eingabe, kein Pseudonym/anonym-Dialog. `name` steckt im Link (Wiedererkennung +
    Ansprache), erscheint **nie** im Aggregat (§9)."""

    token: str = Field(primary_key=True)
    name: str = ""                       # Klarname, steckt im Link; nie im Aggregat (§8/§9)
    rolle: str = Field(default=Rolle.TEILNEHMER.value)  # str-Spalte (SQLite-freundlich); Werte = Rolle
    regler_cent: Optional[int] = None    # §6 — ruht (immer None): Engine-Fähigkeit ohne UI
    # Ankommens-Tor **pro Person/Link** (am Token, nicht am Cookie → gilt über Geräte hinweg).
    # Solange False, leitet `/` auf die Ankommens-Seite `/ankommen`; der Abschluss-Knopf setzt
    # True, danach erscheint die Posten-Übersicht und das Ankommen wiederholt sich nicht
    # (jederzeit über „Ankommensseite" erneut aufrufbar).
    onboarding_fertig: bool = False


class Bereitschaft(Basis, table=True):
    """Bereitschaft einer Person für einen Posten (§4/§6) — jederzeit änderbar.

    `buergschaft_cent` nur in Phase B anlegbar (Posten hat K) und ≤ K (§7, I-S10);
    NULL = keine Bürgschaft hinterlegt."""

    # Genau EINE Zeile je (Person, Posten) — von der DB durchgesetzt, nicht nur vom Upsert der
    # Route (der ist check-then-insert; ein Doppel-Submit könnte sonst Duplikate anlegen, deren
    # ältere Zeile spätere Änderungen „verschluckt"). Benannt für db.py (IF NOT EXISTS).
    __table_args__ = (
        Index("ux_bereitschaft_person_posten", "token", "posten_id", unique=True),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    token: str = Field(foreign_key="zugang.token")      # die Person
    posten_id: int = Field(foreign_key="posten.id")
    betrag_cent: int = 0                                # roh-Bereitschaft (§4/§6)
    buergschaft_cent: Optional[int] = None              # §7 — nur Phase B, ≤ K


class Seite(Basis, table=True):
    """Eine benannte **Inhaltsseite** des Projekts (z. B. „Anreise", „Programm") — vom Oberadmin
    auf `/admin` angelegt, den Teilnehmenden unter `/seite/{pfad}` gezeigt.

    Reiner **Anzeige-Text** (autoescaped beim Rendern, Links nur bei http(s):// als `<a>`, §19),
    **kein Geld**, keine Rolle. `pfad` ist der URL-Slug (eindeutig), `titel` der angezeigte Name,
    `inhalt` der Freitext (Absätze über Leerzeilen, wie die Projekt-Beschreibung)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    pfad: str = Field(index=True, unique=True)   # URL-Slug → /seite/{pfad}
    titel: str = ""
    inhalt: str = ""
