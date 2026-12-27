"""Öffentliche, read-only Transparenz-Übersicht (`GET /uebersicht`).

Idee: ein **teilbarer Link**, der NUR Posten + Werte zeigt — **kein Token**, **keine
Eingabe**, **keine persönliche Anrede**, **kein Personenbezug**. Oben eine kurze Status-
Beschreibung („N zu xy % gedeckt / M noch offen"), unten je Posten die Details (was bisher
zusammengekommen ist). Geprüft:
- die Seite ist **ohne Token** erreichbar (200) und rendert server-seitig;
- sie ist **read-only**: kein Beitrags-/Bürgschafts-Formular, keine „Hallo {Name}"-Anrede,
  kein „Dein Beitrag" (I-S4);
- unter der Kleingruppen-Schwelle (4) steht nur der Wartetext, **keine** Summe (I-S5/§9);
- ab der Schwelle erscheinen Summe + Deckung + Deckungsgrad im Überblick;
- Phase-A-Posten erscheinen im Überblick als „noch offen".

Eigene DB via `GF_DB` + eindeutige Tokens/Titel (robust gegen den geteilten pytest-Prozess
und `pytest-randomly`), wie `test_web.py`."""



import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import Posten, Projekt, Rolle, Zugang  # noqa: E402


def _frische_verbindung():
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


def _link(session, *, name, rolle, token) -> Zugang:
    zug = session.get(Zugang, token)
    if zug is None:
        zug = Z.link_anlegen(session, name=name, rolle=rolle, token=token)
    return zug


def _projekt(session):
    from sqlmodel import select

    p = session.exec(select(Projekt).order_by(Projekt.id)).first()
    if p is None:
        p = Projekt(titel="Testprojekt")
        session.add(p)
        session.commit()
    return p


def _posten(session, titel: str) -> Posten:
    p = Posten(titel=titel)
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


def _block(html: str, posten_id: int) -> str:
    """Den `<section>`-Block GENAU dieses Postens ausschneiden (die Seite listet alle Posten der
    geteilten Test-DB) — per-Posten-Aussagen müssen darauf scoped sein."""
    anker = f'id="posten-{posten_id}"'
    start = html.index(anker)
    return html[start:html.index("</section>", start)]


def _status_li(html: str, titel: str) -> str:
    """Die Überblick-Status-`<li>` zu einem (eindeutigen) Titel ausschneiden."""
    pos = html.index(titel)
    start = html.rindex("<li", 0, pos)
    return html[start:html.index("</li>", start)]


def _setze_bereitschaft(client, token: str, posten_id: int, euro: int):
    r = client.post(
        f"/bereitschaft?token={token}",
        data={"posten_id": str(posten_id), "betrag": str(euro)},
        follow_redirects=False,
    )
    assert r.status_code == 303
    return r


def _setze_K(client, token: str, posten_id: int, euro: int):
    r = client.post(
        f"/posten/{posten_id}/ziel?token={token}",
        data={"betrag": str(euro)},
        follow_redirects=False,
    )
    assert r.status_code == 303
    return r


# --------------------------------------------------------------------------- #
# Erreichbar ohne Token (teilbarer Link)
# --------------------------------------------------------------------------- #
def test_uebersicht_ohne_token_erreichbar(client, session):
    """`GET /uebersicht` antwortet **ohne** jeden Token mit 200 und zeigt den Posten-Titel —
    anders als `/`, das ohne Token „kein Zugang" liefert."""
    _projekt(session)
    posten = _posten(session, "Verpflegung oeff-1")
    session.commit()

    r = client.get("/uebersicht")  # bewusst KEIN ?token, KEIN Cookie
    assert r.status_code == 200
    assert "Verpflegung oeff-1" in r.text
    assert "Kein gültiger Zugang" not in r.text


# --------------------------------------------------------------------------- #
# Read-only: keine Eingabe, keine Anrede, kein Personenbezug (I-S4)
# --------------------------------------------------------------------------- #
def test_uebersicht_ist_read_only_und_anonym(client, session):
    """Kein Eingabe-Formular (kein POST, kein Betrags-Feld), keine „Hallo {Name}"-Anrede, kein
    „Dein Beitrag", keine Navigations-Links — die Seite ist reine Anzeige (I-S4)."""
    _projekt(session)
    posten = _posten(session, "Material oeff-ro")
    _link(session, name="Heimlich oeff-ro", rolle=Rolle.TEILNEHMER, token="oeff-ro-anna")
    session.commit()
    _setze_bereitschaft(client, "oeff-ro-anna", posten.id, 40)

    html = client.get("/uebersicht").text
    assert 'method="post"' not in html              # kein zustandsänderndes Formular
    assert 'name="betrag"' not in html              # kein Betrags-Eingabefeld
    assert "/bereitschaft" not in html and "/buergschaft" not in html
    assert "Bereitschaft eintragen" not in html and "Deine Bereitschaft" not in html
    assert "Hallo" not in html                      # keine persönliche Anrede
    assert "Dein Beitrag" not in html               # keine eigene/fremde Einzelzahl
    assert 'href="/admin"' not in html and 'href="/ankommen"' not in html  # keine Navigation
    assert "Heimlich oeff-ro" not in html           # Personennamen erscheinen nie (I-S4)


# --------------------------------------------------------------------------- #
# Kleingruppen-Schutz — unter der Schwelle nur Wartetext (I-S5/§9)
# --------------------------------------------------------------------------- #
def test_uebersicht_unter_schwelle_nur_wartetext(client, session):
    from gemeinsam_finanziert.aggregat import WARTETEXT

    _projekt(session)
    posten = _posten(session, "Kleingruppe oeff-2")
    for name, tok in [("P1 oeff2", "oeff2-a"), ("P2 oeff2", "oeff2-b")]:
        _link(session, name=name, rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()
    _setze_bereitschaft(client, "oeff2-a", posten.id, 30)
    _setze_bereitschaft(client, "oeff2-b", posten.id, 30)

    block = _block(client.get("/uebersicht").text, posten.id)
    assert WARTETEXT in block                       # 2 < 4 → Wartetext statt Summe (§9)
    assert "Bisher gemeinsam zugesagt" not in block


# --------------------------------------------------------------------------- #
# Ab der Schwelle — Summe + Deckung im Detail, „zu xy % gedeckt" im Überblick
# --------------------------------------------------------------------------- #
def test_uebersicht_ueber_schwelle_summe_deckung_und_status(client, session):
    """Vier Beitragende ⇒ Aggregat sichtbar. Posten voll gedeckt (B = K): Detail zeigt Summe +
    „K von K gedeckt" + Fanfare; der Überblick nennt „zu 100 % gedeckt"."""
    _projekt(session)
    _link(session, name="Ober oeff3", rolle=Rolle.OBERADMIN, token="oeff3-ober")
    for i, tok in enumerate(["oeff3-a", "oeff3-b", "oeff3-c", "oeff3-d"]):
        _link(session, name=f"T{i} oeff3", rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()

    posten = _posten(session, "Gedeckt oeff-3")
    for tok in ["oeff3-a", "oeff3-b", "oeff3-c", "oeff3-d"]:
        _setze_bereitschaft(client, tok, posten.id, 30)   # B = 120 €
    _setze_K(client, "oeff3-ober", posten.id, 120)        # K = 120 € → voll gedeckt, 100 %

    html = client.get("/uebersicht").text
    block = _block(html, posten.id)
    assert "Bisher gemeinsam zugesagt: <strong>120 €</strong>" in block   # geschütztes Aggregat
    assert "Der Betrag steht fest: <strong>120 €</strong>" in block       # öffentliches K
    assert "120 € von 120 € gedeckt" in block
    assert "Geschafft — voll gedeckt!" in block
    # Überblick oben: Status-Zeile dieses Postens nennt den Deckungsgrad.
    assert "zu 100 % gedeckt" in _status_li(html, "Gedeckt oeff-3")


# --------------------------------------------------------------------------- #
# Phase A — im Überblick „noch offen", im Detail die offene-Sammlung-Zeile
# --------------------------------------------------------------------------- #
def test_uebersicht_phase_a_noch_offen(client, session):
    _projekt(session)
    posten = _posten(session, "Offen oeff-4")    # Phase A (kein K)
    session.commit()

    html = client.get("/uebersicht").text
    assert "noch offen" in _status_li(html, "Offen oeff-4")
    block = _block(html, posten.id)
    assert "Hier wird offen gesammelt" in block
    assert "gedeckt" not in block                 # kein Deckungs-Satz in Phase A


# --------------------------------------------------------------------------- #
# Admin zeigt den teilbaren öffentlichen Link
# --------------------------------------------------------------------------- #
def test_admin_zeigt_oeffentlichen_link(client, session):
    _link(session, name="Chef oeff5", rolle=Rolle.OBERADMIN, token="oeff5-ober")
    session.commit()

    html = client.get("/admin?token=oeff5-ober").text
    assert "Öffentlicher Überblick" in html
    assert "/uebersicht" in html
    assert "data-kopierlink" in html              # handy-freundliches Kopierfeld (wie persönl. Link)
