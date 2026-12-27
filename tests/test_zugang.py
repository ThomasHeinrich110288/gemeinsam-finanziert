"""Tests des Zugangs (`gemeinsam_finanziert/zugang.py`).

Kern: **Link-Mint + Auflösung + Rechte** —
- Token-Mint mit ≥ 128 bit Entropie (`secrets.token_urlsafe(16)`, §19);
- benannte Links (`Zugang.name`) mit den drei Rollen (§8);
- Token→Person-Auflösung (`zugang_aus_token`);
- **I-S6** (§13): das Ziel `K` (Phase-B-Betrag) setzt **nur** der/die Posten-Verantwortliche:r
  (für **genau** seinen Posten) **oder** der/die Oberadmin — serverseitig (§19).

Eigene DB via `GF_DB` (vor dem Import gesetzt, analog zum Smoke-Test); jeder Test
verwendet **eindeutige** Tokens, ist also robust gegen den geteilten pytest-Prozess und die
zufällige Testreihenfolge (`pytest-randomly`)."""


# Vor dem ersten `gemeinsam_finanziert.db`-Import setzen (die Engine wird beim Import aus GF_DB
# gebaut) — gleiche Datei wie der Smoke-Test, damit beide sich dieselbe Test-DB teilen.

import pytest  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.models import Posten, Rolle  # noqa: E402


@pytest.fixture
def session():
    """Eine Session auf der Test-DB (Tabellen idempotent angelegt).

    `dispose()` zuerst (wie die Web-Fixtures): der Smoke-Test löscht die DB-Datei **beim
    Import**, sodass eine schon **vorher** geöffnete Pool-Verbindung auf den alten (gelöschten)
    Inode zeigen kann — der trägt noch die `tk-*`-Tokens des vorigen Laufs ⇒ unter mancher
    `pytest-randomly`-Reihenfolge `UNIQUE constraint failed: zugang.token`. Erst den Pool fallen
    lassen, dann Tabellen idempotent sichern: die Session öffnet so frisch die **aktuelle** Datei."""
    db._engine.dispose()
    db.init_db()
    with db.session() as s:
        yield s


def _posten(session, titel: str) -> Posten:
    """Ein frischer Posten (Phase A — noch kein K), committet, mit vergebener id."""
    p = Posten(titel=titel)
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


# --------------------------------------------------------------------------- #
# Token-Mint — Entropie ≥ 128 bit, unrätselbar (§19)
# --------------------------------------------------------------------------- #
def test_neuer_token_entropie_und_einzigartigkeit():
    # token_urlsafe(16) = 16 Zufalls-Bytes ⇒ 128 bit; Base64-URL ⇒ 22 Zeichen.
    tokens = {Z.neuer_token() for _ in range(2000)}
    assert len(tokens) == 2000, "Tokens müssen praktisch kollisionsfrei sein"
    for t in tokens:
        assert len(t) >= 22, "≥ 128 bit Entropie (16 Bytes Base64-URL)"
        # Base64-URL-Alphabet: A–Z a–z 0–9 - _ (kein Padding bei token_urlsafe)
        assert all(c.isalnum() or c in "-_" for c in t)


# --------------------------------------------------------------------------- #
# Link-Mint — benannt, drei Rollen (§8)
# --------------------------------------------------------------------------- #
def test_link_mint_benannt_mit_rolle(session):
    zug = Z.link_anlegen(session, name="Anna", rolle=Rolle.TEILNEHMER, token="tk-anna")
    session.commit()
    assert zug.token == "tk-anna"
    assert zug.name == "Anna"            # Name steckt im Link (§8)
    assert zug.rolle == "teilnehmer"


def test_link_mint_default_rolle_und_frischer_token(session):
    zug = Z.link_anlegen(session, name="Bea")
    session.commit()
    assert zug.rolle == Rolle.TEILNEHMER.value   # Default-Rolle Teilnehmer:in
    assert len(zug.token) >= 22                   # frisch gemintet, ≥ 128 bit
    assert zug.name == "Bea"


def test_link_mint_name_wird_laengenbegrenzt(session):
    zug = Z.link_anlegen(session, name="  " + "X" * 200 + "  ", token="tk-lang")
    session.commit()
    assert zug.name == "X" * 120   # getrimmt + auf 120 begrenzt (§19-Härtung)


def test_link_mint_alle_drei_rollen(session):
    for rolle, tok in [
        (Rolle.TEILNEHMER, "tk-t"),
        (Rolle.POSTEN_VERANTWORTLICH, "tk-v"),
        (Rolle.OBERADMIN, "tk-o"),
    ]:
        Z.link_anlegen(session, name=rolle.value, rolle=rolle, token=tok)
    session.commit()
    assert Z.zugang_aus_token(session, "tk-t").rolle == "teilnehmer"
    assert Z.zugang_aus_token(session, "tk-v").rolle == "posten_verantwortlich"
    assert Z.zugang_aus_token(session, "tk-o").rolle == "oberadmin"


# --------------------------------------------------------------------------- #
# Auflösung — Token → Person (§8)
# --------------------------------------------------------------------------- #
def test_aufloesung_token_zu_person(session):
    Z.link_anlegen(session, name="Cleo", rolle=Rolle.OBERADMIN, token="tk-cleo")
    session.commit()
    zug = Z.zugang_aus_token(session, "tk-cleo")
    assert zug is not None
    assert zug.name == "Cleo"
    assert zug.rolle == "oberadmin"


def test_aufloesung_unbekannt_und_leer_ist_none(session):
    assert Z.zugang_aus_token(session, None) is None
    assert Z.zugang_aus_token(session, "") is None
    assert Z.zugang_aus_token(session, "gibt-es-nicht") is None


# --------------------------------------------------------------------------- #
# Rechte — I-S6: nur Verantwortliche:r (für eigenen Posten) oder Oberadmin setzt K
# --------------------------------------------------------------------------- #
def test_verantwortung_zuweisen_setzt_token_und_rolle(session):
    posten = _posten(session, "Verpflegung")
    teilnehmer = Z.link_anlegen(session, name="Dora", rolle=Rolle.TEILNEHMER, token="tk-dora")
    session.commit()

    Z.verantwortung_zuweisen(session, posten=posten, zugang=teilnehmer)
    session.commit()

    assert posten.verantwortlich_token == "tk-dora"   # Quelle der Wahrheit am Posten
    assert teilnehmer.rolle == "posten_verantwortlich"  # Rolle auf Verantwortlich gehoben


def test_verantwortung_zuweisen_laesst_oberadmin_oberadmin(session):
    posten = _posten(session, "Material")
    chef = Z.link_anlegen(session, name="Toni", rolle=Rolle.OBERADMIN, token="tk-chef")
    session.commit()

    Z.verantwortung_zuweisen(session, posten=posten, zugang=chef)
    session.commit()

    assert posten.verantwortlich_token == "tk-chef"
    assert chef.rolle == "oberadmin"   # Rollen-Vererbung: Oberadmin bleibt Oberadmin (§8)


def test_I_S6_nur_verantwortlicher_oder_oberadmin_darf_K_setzen(session):
    posten_a = _posten(session, "Posten A")
    posten_b = _posten(session, "Posten B")

    teilnehmer = Z.link_anlegen(session, name="Teil", rolle=Rolle.TEILNEHMER, token="i6-teil")
    verant_a = Z.link_anlegen(session, name="VerantA", token="i6-verant-a")
    oberadmin = Z.link_anlegen(session, name="Ober", rolle=Rolle.OBERADMIN, token="i6-ober")
    session.commit()

    # VerantA ist nur für Posten A verantwortlich (für genau seinen Posten, §8).
    Z.verantwortung_zuweisen(session, posten=posten_a, zugang=verant_a)
    session.commit()

    # Verantwortliche:r darf K seines Postens setzen — aber NICHT den eines fremden.
    assert Z.darf_betrag_setzen(session, "i6-verant-a", posten_a) is True
    assert Z.darf_betrag_setzen(session, "i6-verant-a", posten_b) is False

    # Oberadmin darf K JEDES Postens setzen (Rollen-Vererbung ⊇, §8).
    assert Z.darf_betrag_setzen(session, "i6-ober", posten_a) is True
    assert Z.darf_betrag_setzen(session, "i6-ober", posten_b) is True

    # Reine:r Teilnehmer:in darf NIE K setzen (I-S6).
    assert Z.darf_betrag_setzen(session, "i6-teil", posten_a) is False
    assert Z.darf_betrag_setzen(session, "i6-teil", posten_b) is False

    # Unbekannter / leerer Token: kein Zugang, kein Recht (§19).
    assert Z.darf_betrag_setzen(session, "kein-token", posten_a) is False
    assert Z.darf_betrag_setzen(session, None, posten_a) is False


def test_ist_oberadmin(session):
    Z.link_anlegen(session, name="O", rolle=Rolle.OBERADMIN, token="io-ober")
    Z.link_anlegen(session, name="T", rolle=Rolle.TEILNEHMER, token="io-teil")
    session.commit()
    assert Z.ist_oberadmin(session, "io-ober") is True
    assert Z.ist_oberadmin(session, "io-teil") is False
    assert Z.ist_oberadmin(session, "gibt-es-nicht") is False
    assert Z.ist_oberadmin(session, None) is False


# --------------------------------------------------------------------------- #
# Persönlicher Link-Pfad — Name (lesbar) + Token (Berechtigung), §8
# --------------------------------------------------------------------------- #
def test_namensslug_transliteriert_und_saeubert():
    """Name → URL-sicherer Pfad-Teil: Umlaute transliteriert, Rest auf [A-Za-z0-9-], Fall bleibt."""
    assert Z._namensslug("Maria") == "Maria"
    assert Z._namensslug("Anna Müller") == "Anna-Mueller"
    assert Z._namensslug("Jörg Österr.") == "Joerg-Oesterr"
    assert Z._namensslug("  ") == "person"          # leer ⇒ Fallback
    assert Z._namensslug("a/b?c#d") == "a-b-c-d"    # keine URL-Sonderzeichen


def test_link_pfad_form(session):
    """`link_pfad` baut `/persoenlicherlink/{name}/{token}` — Name lesbar, Token als Berechtigung."""
    zug = Z.link_anlegen(session, name="Maria", rolle=Rolle.TEILNEHMER, token="lp-maria")
    session.commit()
    assert Z.link_pfad(zug) == "/persoenlicherlink/Maria/lp-maria"
