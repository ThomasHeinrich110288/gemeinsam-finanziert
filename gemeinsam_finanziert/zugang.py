"""Zugang & Rollen (Legacy §8/§19) — benannte Capability-Links.

**Benannte** Links (`Zugang.name` steckt im Link, §8), drei Rollen (`models.Rolle`),
Token→Person-Auflösung, serverseitiger Rollen-Check. Bewusst ohne Konto/Passwort,
ohne Verifizierung, ohne Pseudonym-Dialog — der Link **ist** der Zugang.

Bedrohungsmodell (§19): geschlossene, vertraute Gruppe. Wer den Link hat, hat den Zugang;
der Token (≥ 128 bit) ist die einzige Hürde. Jeder zustandsändernde Rollen-Check läuft
**serverseitig** (kein Vertrauen auf UI-Verstecken, §19) — die Routen rufen die
Prüf-Funktionen hier auf, **bevor** sie etwas schreiben.
"""

from __future__ import annotations

import re
import secrets

from sqlmodel import Session

from gemeinsam_finanziert.models import Posten, Rolle, Zugang


# --------------------------------------------------------------------------- #
# Token minten (≥ 128 bit)
# --------------------------------------------------------------------------- #
def neuer_token() -> str:
    """Unrätselbarer Capability-Link-Token: 16 Zufalls-Bytes ⇒ 128 bit Entropie (§19).

    `token_urlsafe(16)` kodiert 16 Bytes Base64-URL (22 Zeichen)."""
    return secrets.token_urlsafe(16)


# --------------------------------------------------------------------------- #
# Link minten — benannt, mit Rolle (§8)
# --------------------------------------------------------------------------- #
def _rolle_wert(rolle: Rolle | str) -> str:
    """Rolle als str-Spaltenwert (SQLite-freundlich) — egal ob Enum oder str übergeben."""
    return rolle.value if isinstance(rolle, Rolle) else str(rolle)


def link_anlegen(
    session: Session,
    *,
    name: str = "",
    rolle: Rolle | str = Rolle.TEILNEHMER,
    token: str | None = None,
) -> Zugang:
    """Legt einen **benannten** Capability-Link an (§8) — die eine Mint-Primitive.

    `name` ist der Klarname, der im Link steckt (Wiedererkennung/Ansprache; erscheint **nie**
    im Aggregat, §9) — längenbegrenzt (§19-Härtung). `rolle` ∈ {teilnehmer,
    posten_verantwortlich, oberadmin}. `token` kann vorgegeben werden (Tests, lesbare
    Demo-Links); sonst frisch gemintet. Commit obliegt dem Aufrufer. Bewusst nur die drei
    Felder Token/Name/Rolle (§8)."""
    zug = Zugang(
        token=token or neuer_token(),
        name=(name or "").strip()[:120],
        rolle=_rolle_wert(rolle),
    )
    session.add(zug)
    return zug


# --------------------------------------------------------------------------- #
# Persönlicher Link-Pfad: Name (lesbar) + Token (Berechtigung) — §8
# --------------------------------------------------------------------------- #
def _namensslug(name: str) -> str:
    """Klarname → URL-sicherer, lesbarer Pfad-Teil (reiner Schmuck; der **Token** ist die
    Berechtigung). Deutsche Umlaute werden transliteriert (ä→ae, ö→oe, ü→ue, ß→ss, mit Großform),
    alles Übrige auf `[A-Za-z0-9]` reduziert und mit `-` verbunden; Groß-/Kleinschreibung bleibt
    (so liest sich „Maria" als `Maria`). Leerer Name ⇒ `person`."""
    text = (name or "").strip()
    for roh, ersatz in (
        ("ä", "ae"), ("ö", "oe"), ("ü", "ue"),
        ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss"),
    ):
        text = text.replace(roh, ersatz)
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return text or "person"


def link_pfad(zugang: Zugang) -> str:
    """Der kanonische **persönliche** Link-Pfad `/persoenlicherlink/{name}/{token}` (§8).

    Der Name-Teil ist nur Schmuck zur Wiedererkennung beim Öffnen — aufgelöst wird ausschließlich
    der Token (`routes.eintreten_benannt` → `zugang_aus_token`). Ein editierter/falscher Name-Teil
    ändert nichts; ein Token = eine Person."""
    return f"/persoenlicherlink/{_namensslug(zugang.name)}/{zugang.token}"


def verantwortung_zuweisen(session: Session, *, posten: Posten, zugang: Zugang) -> None:
    """Macht `zugang` zur/zum **Posten-Verantwortlichen** für **genau diesen** Posten (§8).

    Setzt `posten.verantwortlich_token` — die **Quelle der Wahrheit** für „darf K setzen"
    (models.py) — und hebt die Rolle auf `posten_verantwortlich`, **außer** der Link ist schon
    Oberadmin (Rollen-Vererbung ⊇, §8: Oberadmin bleibt Oberadmin). Der Link bleibt zugleich ein
    normaler Teilnehmer-Link (§8: „darf auch selbst Bereitschaft geben"). Commit: Aufrufer."""
    posten.verantwortlich_token = zugang.token
    if zugang.rolle != Rolle.OBERADMIN.value:
        zugang.rolle = Rolle.POSTEN_VERANTWORTLICH.value
    session.add(posten)
    session.add(zugang)


# --------------------------------------------------------------------------- #
# Auflösung: Token -> Person (Zugang)
# --------------------------------------------------------------------------- #
def zugang_aus_token(session: Session, token: str | None) -> Zugang | None:
    """Capability-Link zu einem Token (oder None bei leerem/unbekanntem Token).

    Die **einzige** Identitäts-Auflösung: ein Token = eine Person, direkt (§8)."""
    if not token:
        return None
    return session.get(Zugang, token)


# --------------------------------------------------------------------------- #
# Serverseitiger Rollen-Check (§19: „kein Vertrauen auf UI-Verstecken")
# --------------------------------------------------------------------------- #
def ist_oberadmin(session: Session, token: str | None) -> bool:
    """Trägt der Token die Oberadmin-Rolle? (darf Posten anlegen + Links minten, §8)."""
    zug = zugang_aus_token(session, token)
    return zug is not None and zug.rolle == Rolle.OBERADMIN.value


def darf_betrag_setzen(session: Session, token: str | None, posten: Posten) -> bool:
    """**I-S6:** Darf dieser Token das Ziel `K` (Phase-B-Betrag) **dieses** Postens setzen?

    Erlaubt **nur** der/dem **Posten-Verantwortlichen** (Token == `posten.verantwortlich_token`)
    **oder** dem **Oberadmin** (Rollen-Vererbung ⊇, §8). „Für genau seinen Posten" (§8): die
    Verantwortlichkeit hängt am **Posten**, nicht an der Rolle allein — ein:e Verantwortliche:r
    für Posten A darf K von Posten B **nicht** setzen. Serverseitig, von den Routen vor
    jeder K-Mutation aufzurufen (§19)."""
    zug = zugang_aus_token(session, token)
    if zug is None:
        return False
    if zug.rolle == Rolle.OBERADMIN.value:
        return True
    return posten.verantwortlich_token is not None and posten.verantwortlich_token == token
