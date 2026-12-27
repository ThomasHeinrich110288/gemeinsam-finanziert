"""Tests der **eigenen Inhaltsseiten**: der Oberadmin legt über `/admin` benannte
Seiten (z. B. „Anreise", „Programm") an, je unter eigenem Pfad `/seite/{pfad}`, den Teilnehmenden
in der Übersicht verlinkt.

Test-Gate: **anlegen/bearbeiten/löschen nur Oberadmin (§19); die Seite ist unter ihrem Pfad mit
gültigem Zugang sichtbar, autoescaped, Links nur bei http(s) als <a> (§19); unbekannter Pfad ⇒ 404;
ohne Zugang ⇒ „kein Zugang"; der Pfad-Slug wird aus dem Titel gebildet und bei Kollision eindeutig
gemacht; die Navigation erscheint auf der Übersicht.**

Eigene DB via `GF_DB` (vor dem Import gesetzt, wie in den übrigen Web-Tests); jeder Test nutzt
**eindeutige** Tokens/Slugs (`se-…`) und legt idempotent an — robust gegen den geteilten
pytest-Prozess, `pytest-randomly` und Re-Runs."""


# Gleiche geteilte Test-DB wie die übrigen Web-Tests (s. test_web.py, Modul-Kopf): kein Wischen
# beim Import, je Fixture den Engine-Pool disposen + Tabellen/Spalten sichern (init_db legt auch die
# neue Tabelle `seite` an), Daten idempotent anlegen.

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import select  # noqa: E402

from gemeinsam_finanziert import db, web  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import Projekt, Rolle, Seite, Zugang  # noqa: E402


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


def _projekt(session) -> Projekt:
    p = session.exec(select(Projekt).order_by(Projekt.id)).first()
    if p is None:
        p = Projekt(titel="Testprojekt")
        session.add(p)
        session.commit()
        session.refresh(p)
    return p


def _link(session, *, name, token, rolle=Rolle.TEILNEHMER) -> Zugang:
    """Get-or-create eines benannten Links, **angekommen** (onboarding_fertig=True), damit `/` die
    Übersicht zeigt (nicht das Ankommens-Tor)."""
    zug = session.get(Zugang, token)
    if zug is None:
        zug = Z.link_anlegen(session, name=name, rolle=rolle, token=token)
    zug.onboarding_fertig = True
    session.add(zug)
    session.commit()
    return zug


def _seite(session, *, titel, inhalt="", pfad) -> Seite:
    """Get-or-create einer Inhaltsseite mit **explizitem** Pfad (idempotent gegen Re-Runs)."""
    s = session.exec(select(Seite).where(Seite.pfad == pfad)).first()
    if s is None:
        s = Seite(pfad=pfad, titel=titel, inhalt=inhalt)
    else:
        s.titel, s.inhalt = titel, inhalt
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


# --------------------------------------------------------------------------- #
# Anlegen — nur Oberadmin (§19), Pfad-Slug aus dem Titel
# --------------------------------------------------------------------------- #
def test_seite_anlegen_nur_oberadmin(client, session):
    _projekt(session)
    _link(session, name="Ober", token="se-ober", rolle=Rolle.OBERADMIN)
    _link(session, name="Teil", token="se-teil", rolle=Rolle.TEILNEHMER)

    # Teilnehmer:in → 403, nichts angelegt.
    r = client.post(
        "/admin/seite?token=se-teil",
        data={"titel": "Geklaut", "pfad": "geklaut-se", "inhalt": "x"},
        follow_redirects=False,
    )
    assert r.status_code == 403
    assert session.exec(select(Seite).where(Seite.pfad == "geklaut-se")).first() is None

    # Oberadmin → 303, Seite mit aus dem Titel abgeleitetem Slug.
    r = client.post(
        "/admin/seite?token=se-ober",
        data={"titel": "Anreise se-a", "pfad": "", "inhalt": "Mit dem Zug bis Wien."},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/admin"
    seite = session.exec(select(Seite).where(Seite.pfad == "anreise-se-a")).first()
    assert seite is not None
    assert seite.titel == "Anreise se-a"
    assert seite.inhalt == "Mit dem Zug bis Wien."


def test_anlegen_ohne_titel_legt_nichts_an(client, session):
    _projekt(session)
    _link(session, name="Ober", token="se-ober2", rolle=Rolle.OBERADMIN)
    vorher = len(list(session.exec(select(Seite))))
    r = client.post(
        "/admin/seite?token=se-ober2",
        data={"titel": "   ", "pfad": "", "inhalt": "ohne titel"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert len(list(session.exec(select(Seite)))) == vorher  # nichts angelegt


# --------------------------------------------------------------------------- #
# Sichtbar unter dem Pfad — autoescaped, Links nur bei http(s) (§19)
# --------------------------------------------------------------------------- #
def test_seite_sichtbar_autoescaped(client, session):
    _projekt(session)
    _link(session, name="Pia", token="se-pia")
    _seite(
        session,
        titel="Programm se-p",
        pfad="programm-se-p",
        inhalt=(
            "Erster Absatz.\n\n"
            "<script>alert(1)</script>\n\n"
            "https://example.org/plan\n\n"
            "Kein-Link-nur-Text"
        ),
    )

    seite = client.get("/seite/programm-se-p?token=se-pia").text
    assert "Programm se-p" in seite                  # Titel sichtbar
    assert "Erster Absatz." in seite
    assert "<script>alert" not in seite              # autoescaped
    assert "&lt;script&gt;" in seite
    assert '<a href="https://example.org/plan"' in seite   # http-Zeile verlinkt
    assert "Kein-Link-nur-Text" in seite             # Nicht-URL bleibt Text
    assert 'href="Kein-Link' not in seite            # kein javascript:/Pseudo-Link


def test_unbekannter_pfad_404(client, session):
    _projekt(session)
    _link(session, name="Pia", token="se-pia2")
    r = client.get("/seite/gibts-nicht-se?token=se-pia2")
    assert r.status_code == 404
    assert "nicht gefunden" in r.text.lower()


def test_seite_ohne_zugang_zeigt_kein_zugang(client, session):
    _projekt(session)
    _seite(session, titel="Offen?", pfad="offen-se", inhalt="geheim")
    r = client.get("/seite/offen-se")  # kein Token
    assert "Kein gültiger Zugang" in r.text
    assert "geheim" not in r.text       # Inhalt bleibt hinter dem Zugang


# --------------------------------------------------------------------------- #
# Navigation auf der Übersicht
# --------------------------------------------------------------------------- #
def test_nav_auf_uebersicht(client, session):
    _projekt(session)
    _link(session, name="Nav", token="se-nav")
    _seite(session, titel="Anreise se-nav", pfad="anreise-se-nav", inhalt="…")

    seite = client.get("/?token=se-nav").text
    assert 'href="/seite/anreise-se-nav"' in seite
    assert "Anreise se-nav" in seite


# --------------------------------------------------------------------------- #
# Bearbeiten / Löschen — nur Oberadmin
# --------------------------------------------------------------------------- #
def test_seite_bearbeiten(client, session):
    _projekt(session)
    _link(session, name="Ober", token="se-ober3", rolle=Rolle.OBERADMIN)
    s = _seite(session, titel="Alt se-e", pfad="alt-se-e", inhalt="alter text")

    r = client.post(
        f"/admin/seite/{s.id}?token=se-ober3",
        data={"titel": "Neu se-e", "pfad": "neu-se-e", "inhalt": "neuer text"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    session.expire_all()
    aktualisiert = session.get(Seite, s.id)
    assert aktualisiert.titel == "Neu se-e"
    assert aktualisiert.pfad == "neu-se-e"
    assert aktualisiert.inhalt == "neuer text"


def test_bearbeiten_nur_oberadmin(client, session):
    _projekt(session)
    _link(session, name="Teil", token="se-teil2", rolle=Rolle.TEILNEHMER)
    s = _seite(session, titel="Unberührt se", pfad="unberuehrt-se", inhalt="bleibt")
    r = client.post(
        f"/admin/seite/{s.id}?token=se-teil2",
        data={"titel": "Hack", "pfad": "hack", "inhalt": "weg"},
        follow_redirects=False,
    )
    assert r.status_code == 403
    session.expire_all()
    assert session.get(Seite, s.id).inhalt == "bleibt"


def test_seite_loeschen(client, session):
    _projekt(session)
    _link(session, name="Ober", token="se-ober4", rolle=Rolle.OBERADMIN)
    _link(session, name="Pia", token="se-pia3")
    sid = _seite(session, titel="Weg se-l", pfad="weg-se-l", inhalt="…").id

    # Teilnehmer:in darf nicht.
    r = client.post(f"/admin/seite/{sid}/loeschen?token=se-pia3", follow_redirects=False)
    assert r.status_code == 403
    assert session.get(Seite, sid) is not None

    # Oberadmin löscht → danach 404 unter dem Pfad.
    r = client.post(f"/admin/seite/{sid}/loeschen?token=se-ober4", follow_redirects=False)
    assert r.status_code == 303
    session.expire_all()
    assert session.get(Seite, sid) is None
    assert client.get("/seite/weg-se-l?token=se-pia3").status_code == 404


# --------------------------------------------------------------------------- #
# Pfad-Slug: aus dem Titel, bei Kollision eindeutig (-2, -3 …)
# --------------------------------------------------------------------------- #
def test_pfad_aus_titel_eindeutig(client, session):
    _projekt(session)
    _link(session, name="Ober", token="se-ober5", rolle=Rolle.OBERADMIN)

    for _ in range(2):
        client.post(
            "/admin/seite?token=se-ober5",
            data={"titel": "Zdup Titel", "pfad": "", "inhalt": "…"},
            follow_redirects=False,
        )
    slugs = {s.pfad for s in session.exec(select(Seite).where(Seite.titel == "Zdup Titel"))}
    assert "zdup-titel" in slugs
    assert "zdup-titel-2" in slugs


def test_seiten_slug_einheit():
    assert web.seiten_slug("Anreise") == "anreise"
    assert web.seiten_slug("Programm & Ablauf") == "programm-ablauf"
    assert web.seiten_slug("Über uns") == "ueber-uns"
    assert web.seiten_slug("  ") == "seite"      # leer → Fallback, nie leerer Pfad
    assert web.seiten_slug("///") == "seite"


# --------------------------------------------------------------------------- #
# Additive neue Tabelle — Roundtrip (live-DB-sicher von create_all angelegt)
# --------------------------------------------------------------------------- #
def test_neue_tabelle_roundtrip(session):
    s = _seite(session, titel="RT se", pfad="rt-se", inhalt="hin und zurück")
    geladen = session.get(Seite, s.id)
    assert geladen.titel == "RT se"
    assert geladen.inhalt == "hin und zurück"
