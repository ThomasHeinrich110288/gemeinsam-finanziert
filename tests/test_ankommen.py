"""Web-Tests der Ankommens-/Onboarding-Ebene.

Kern: **Erstbesuch landet auf `/ankommen`; nach Abschluss
auf `/` und bleibt dort; Projekt-Texte werden (autoescaped) gerendert; Ankommen ohne JS bedienbar.**
Dazu: Oberadmin pflegt die Texte auf `/admin` (Rollen-Check serverseitig, §19), „nochmal ansehen"
führt jederzeit zurück, der Link braucht einen gültigen Zugang.

Eigene DB via `GF_DB` (vor dem Import gesetzt, wie im Smoke-Test); jeder Test nutzt **eindeutige**
Tokens (`ank-…`), robust gegen den geteilten pytest-Prozess und `pytest-randomly`. Frische Links
bleiben **nicht angekommen** (`onboarding_fertig` = Modell-Default False) — genau das prüfen wir."""


# Gleiche geteilte Test-DB wie die übrigen Web-Tests (s. test_web.py, Modul-Kopf): kein Wischen
# beim Import, je Fixture den Engine-Pool disposen + Tabellen sichern, Links idempotent anlegen.

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import select  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import Projekt, Rolle, Zugang  # noqa: E402


def _frische_verbindung():
    """Stale Pool-Verbindungen fallen lassen + Tabellen/Spalten idempotent sichern (init_db)."""
    db._engine.dispose()
    db.init_db()


@pytest.fixture
def client():
    _frische_verbindung()
    return TestClient(app)


@pytest.fixture
def session():
    _frische_verbindung()
    with db.session() as s:
        yield s


def _projekt(session, **felder) -> Projekt:
    """Genau ein Projekt sichern und optionale Felder (beschreibung/kontakt/links) setzen."""
    p = session.exec(select(Projekt).order_by(Projekt.id)).first()
    if p is None:
        p = Projekt(titel="Testprojekt")
        session.add(p)
        session.commit()
        session.refresh(p)
    for k, v in felder.items():
        setattr(p, k, v)
    if felder:
        session.add(p)
        session.commit()
    return p


def _frischer_link(session, *, name, token, rolle=Rolle.TEILNEHMER) -> Zugang:
    """Frischer Link, **noch nicht angekommen** (onboarding_fertig=False, Modell-Default)."""
    zug = session.get(Zugang, token)
    if zug is None:
        zug = Z.link_anlegen(session, name=name, rolle=rolle, token=token)
    zug.onboarding_fertig = False
    session.add(zug)
    session.commit()
    return zug


# --------------------------------------------------------------------------- #
# Gate — Erstbesuch (onboarding_fertig=False) wird auf /ankommen geleitet
# --------------------------------------------------------------------------- #
def test_erstbesuch_leitet_auf_ankommen(client, session):
    _projekt(session)
    _frischer_link(session, name="Nora", token="ank-nora")

    r = client.get("/?token=ank-nora", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/ankommen"


def test_ankommen_zeigt_strichbild_und_begruessung(client, session):
    _projekt(session)
    _frischer_link(session, name="Nora", token="ank-nora2")

    seite = client.get("/ankommen?token=ank-nora2").text
    assert "ankommen__strichbild" in seite          # Hero-Zeichnung
    assert "Hallo Nora" in seite                     # Begrüßung mit Name (steckt im Link, §8)
    assert "Zur Übersicht" in seite                  # der eine Abschluss-Knopf


# --------------------------------------------------------------------------- #
# Projekt-Texte — gerendert, autoescaped (§19), Links nur bei http(s) als <a>
# --------------------------------------------------------------------------- #
def test_ankommen_rendert_projekt_texte_autoescaped(client, session):
    _projekt(
        session,
        beschreibung="Ein Sommerfest im Grünen.\n\n<script>alert(1)</script> zweiter Absatz.",
        links="https://example.org/info\nKein-Link-nur-Text",
        kontakt="Toni",
    )
    _frischer_link(session, name="Pia", token="ank-pia")

    seite = client.get("/ankommen?token=ank-pia").text
    # Beschreibung als Absätze, der Skript-Text autoescaped (kein echtes <script>-Tag).
    assert "Ein Sommerfest im Grünen." in seite
    assert "zweiter Absatz." in seite
    assert "<script>alert" not in seite
    assert "&lt;script&gt;" in seite
    # http-Zeile wird verlinkt, die Nicht-URL-Zeile bleibt reiner Text (kein javascript:-Vektor).
    assert '<a href="https://example.org/info"' in seite
    assert "Kein-Link-nur-Text" in seite
    assert 'href="Kein-Link' not in seite
    # Kontakt sichtbar.
    assert "Toni" in seite


# --------------------------------------------------------------------------- #
# Abschluss — Flag gesetzt, danach Übersicht, und es bleibt dabei
# --------------------------------------------------------------------------- #
def test_abschluss_setzt_flag_und_landet_auf_uebersicht(client, session):
    _projekt(session)
    _frischer_link(session, name="Rosa", token="ank-rosa")

    r = client.post("/ankommen/abschluss?token=ank-rosa", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/"

    # Flag persistiert (am Link).
    with db.session() as s:
        assert s.get(Zugang, "ank-rosa").onboarding_fertig is True

    # Übersicht statt Ankommen — und sie bleibt (kein Redirect mehr auf /ankommen).
    seite = client.get("/?token=ank-rosa").text
    assert "Hallo Rosa" in seite
    assert "ankommen__strichbild" not in seite       # nicht mehr die Ankommens-Seite
    assert 'href="/ankommen"' in seite               # „nochmal ansehen"-Link da


def test_ankommen_ohne_js_bedienbar(client, session):
    _projekt(session)
    _frischer_link(session, name="Sam", token="ank-sam")

    seite = client.get("/ankommen?token=ank-sam").text
    assert '<form method="post" action="/ankommen/abschluss"' in seite  # echtes POST-Formular


def test_ankommen_ohne_zugang_zeigt_kein_zugang(client):
    seite = client.get("/ankommen").text
    assert "Kein gültiger Zugang" in seite


# --------------------------------------------------------------------------- #
# Admin — Oberadmin pflegt die Ankommens-Texte; Teilnehmer:in darf nicht (§19)
# --------------------------------------------------------------------------- #
def test_admin_texte_pflegen_nur_oberadmin(client, session):
    _projekt(session)
    _frischer_link(session, name="Ober", token="ank-ober", rolle=Rolle.OBERADMIN)
    _frischer_link(session, name="Teil", token="ank-teil", rolle=Rolle.TEILNEHMER)

    # Teilnehmer:in → 403, nichts gespeichert.
    r = client.post(
        "/admin/texte?token=ank-teil",
        data={"beschreibung": "geklaut", "kontakt": "x", "links": ""},
        follow_redirects=False,
    )
    assert r.status_code == 403

    # Oberadmin → speichert, danach auf der Ankommens-Seite sichtbar.
    r = client.post(
        "/admin/texte?token=ank-ober",
        data={"beschreibung": "Worum es geht.", "kontakt": "Toni", "links": "https://example.org"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/admin"

    seite = client.get("/ankommen?token=ank-ober").text
    assert "Worum es geht." in seite
    assert "Toni" in seite
    assert '<a href="https://example.org"' in seite


# --------------------------------------------------------------------------- #
# Projekt-Titel über /admin/texte änderbar (die kleine Lücke in „Beschreibung ändern")
# --------------------------------------------------------------------------- #
def test_admin_texte_aendert_projekt_titel(client, session):
    _projekt(session, titel="Alter Titel")
    _frischer_link(session, name="Ober", token="ank-ober-t", rolle=Rolle.OBERADMIN)

    r = client.post(
        "/admin/texte?token=ank-ober-t",
        data={"titel": "Neuer Projekt-Titel", "beschreibung": "", "kontakt": "", "links": ""},
        follow_redirects=False,
    )
    assert r.status_code == 303
    with db.session() as s:
        assert _projekt(s).titel == "Neuer Projekt-Titel"


def test_admin_texte_leerer_titel_behaelt_bestehenden(client, session):
    _projekt(session, titel="Behalt mich")
    _frischer_link(session, name="Ober", token="ank-ober-t2", rolle=Rolle.OBERADMIN)

    # Leeres Titel-Feld darf den bestehenden Titel NICHT leeren (Beschreibung darf geleert werden).
    r = client.post(
        "/admin/texte?token=ank-ober-t2",
        data={"titel": "  ", "beschreibung": "nur die Beschreibung", "kontakt": "", "links": ""},
        follow_redirects=False,
    )
    assert r.status_code == 303
    with db.session() as s:
        p = _projekt(s)
        assert p.titel == "Behalt mich"
        assert p.beschreibung == "nur die Beschreibung"
