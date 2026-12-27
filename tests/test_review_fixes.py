"""Regressionstests zu den Schluss-Review-Fixes (GF8).

Jeder Block prüft genau einen der behobenen Befunde:
- Betrags-Parser: englische Formate ('1,234.56'), Tausender-Validierung, nan/inf → kein 500;
- `eurozahl`: 0 ≠ „kein Wert" (K = 0 bleibt beim unveränderten Abschicken erhalten);
- vergröberte öffentliche Deckungs-Zahlen (§9/I-S5): kein cent-genaues B über gedeckt−Bürgschaft;
- Unique-Index je (Person, Posten): keine Bereitschafts-Duplikate mehr möglich;
- HTMX-Mutation auf unbekannte Posten-id → HX-Redirect statt Template-Crash;
- Einrichtungs-Wizard: optionaler `GF_SETUP_CODE` + Projekt-PK 1 (Rennen-Schutz).

Geteilte Test-DB + eindeutige Tokens wie `test_web.py`; die Wizard-Tests brauchen eine
frische Instanz und bekommen (wie `test_einrichtung.py`) eine eigene Engine je Test.
"""



import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlmodel import create_engine, select  # noqa: E402

from gemeinsam_finanziert import aggregat as A  # noqa: E402
from gemeinsam_finanziert import db, web  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import Bereitschaft, Posten, Projekt, Rolle, Zugang  # noqa: E402
from gemeinsam_finanziert.templating import euro_cent_strikt, eurozahl  # noqa: E402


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
        session.commit()
    return zug


def _posten(session, titel: str, K_euro: int | None = None) -> Posten:
    p = Posten(titel=titel, betrag_cent=(K_euro * 100 if K_euro is not None else None))
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


# --------------------------------------------------------------------------- #
# Betrags-Parser: englische Formate, Tausender-Validierung, nan/inf
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("text", "cent"),
    [
        ("1.234,56", 123456),  # deutsch: Punkt-Tausender, Komma-Dezimal
        ("1,234.56", 123456),  # englisch: Komma-Tausender, Punkt-Dezimal (vorher: 123!)
        ("1,234", 123400),     # englische Tausender ohne Dezimal
        ("1.234", 123400),     # deutsche Tausender ohne Dezimal
        ("12,345,678", None),  # > MAX_CENT → strikt abgewiesen (Gruppierung selbst wäre gültig)
        ("45,50", 4550),
        ("45.50", 4550),
    ],
)
def test_parser_deutsch_und_englisch(text, cent):
    assert euro_cent_strikt(text) == cent


@pytest.mark.parametrize("text", ["nan", "NaN", "inf", "Infinity", "-inf", "snan"])
def test_parser_nan_inf_abgewiesen_statt_crash(text):
    # Decimal('nan')/'inf' übersteht die Konstruktion — der Crash käme erst bei quantize/int.
    assert euro_cent_strikt(text) is None


@pytest.mark.parametrize("text", ["12,3,4", "1,23,45", "1.2.3", "1,2345"])
def test_parser_trenner_wirrwarr_abgewiesen(text):
    assert euro_cent_strikt(text) is None


def test_eurozahl_null_bleibt_null():
    # K = 0 („niemand zahlt", §21) muss als '0' vorbefüllt werden — ein leeres Feld würde beim
    # unveränderten Abschicken K löschen (Phase-Rückfall). Nur None ist „kein Wert".
    assert eurozahl(0) == "0"
    assert eurozahl(None) == ""
    assert eurozahl(4500) == "45"


def test_ziel_formular_befuellt_K_null_vor(client, session):
    ober = _link(session, name="Chef", rolle=Rolle.OBERADMIN, token="gf8-ziel-ober")
    posten = _posten(session, "Kostenlos-Posten (GF8)", K_euro=0)
    client.post("/ankommen/abschluss", params={"token": ober.token})
    html = client.get(f"/?token={ober.token}").text
    # Das K-Feld trägt '0' — und ein unverändertes Abschicken lässt Phase B bestehen.
    assert f'id="ziel-{posten.id}"' in html
    assert 'name="betrag"' in html
    block = html.split(f'id="ziel-{posten.id}"', 1)[1].split(">", 1)[0]
    assert 'value="0"' in block
    client.post(f"/posten/{posten.id}/ziel?token={ober.token}", data={"betrag": "0"})
    session.expire_all()
    assert session.get(Posten, posten.id).betrag_cent == 0  # kein stiller Rückfall nach Phase A


# --------------------------------------------------------------------------- #
# Vergröberte Deckungs-Zahlen (§9-Maßnahme 3 auch für abgeleitete Werte)
# --------------------------------------------------------------------------- #
def test_deckung_gerundet_kein_centgenaues_b():
    gedeckt, luecke, abgesichert = A.deckung_gerundet(50000, 37655, 6789)
    assert luecke == 12400          # aufgerundet — nie kleiner als die echte Lücke
    assert gedeckt == 50000 - 12400  # Identität gedeckt + Lücke = K bleibt
    assert abgesichert is False
    assert A.deckung_gerundet(50000, 37655, 0) == (37600, 12400, True)
    # volle Deckung bleibt exakt erkennbar (die „Geschafft"-Feier lügt nicht):
    assert A.deckung_gerundet(50000, 50000, 0) == (50000, 0, False)
    # eine Mini-Lücke verschwindet nicht durch Rundung:
    assert A.deckung_gerundet(50000, 49999, 0)[1] == 100


def test_oeffentliche_sicht_traegt_nur_gerundete_werte(client, session):
    posten = _posten(session, "Rundungs-Posten (GF8)", K_euro=500)
    for i, euro in enumerate(["100,01", "100,02", "100,03", "100,04"]):
        tok = f"gf8-rund-{i}"
        _link(session, name=f"P{i}", rolle=Rolle.TEILNEHMER, token=tok)
        client.post(f"/bereitschaft?token={tok}", data={"posten_id": posten.id, "betrag": euro})
    sicht = web.lade_oeffentliche_sicht(session)
    ps = next(p for p in sicht.posten if p.id == posten.id)
    assert ps.summe_cent is not None  # Schwelle (4) erreicht
    # B = 400,10 € cent-krumm — nach außen dürfen nur ganze Euro gehen:
    for wert in (ps.summe_cent, ps.gedeckt_cent, ps.luecke_cent):
        assert wert % 100 == 0
    assert ps.gedeckt_cent + ps.luecke_cent == posten.betrag_cent


def test_teilnehmer_sicht_unter_schwelle_ohne_deckungszahlen(client, session):
    posten = _posten(session, "Kleingruppen-Posten (GF8)", K_euro=200)
    zug = _link(session, name="Solo", rolle=Rolle.TEILNEHMER, token="gf8-solo")
    client.post(
        f"/bereitschaft?token={zug.token}", data={"posten_id": posten.id, "betrag": "150,55"}
    )
    session.expire_all()
    sicht = web.lade_sicht(session, session.get(Zugang, zug.token))
    ps = next(p for p in sicht.posten if p.id == posten.id)
    assert ps.summe_cent is None  # unter der Schwelle
    # Die Sicht trägt die exakten Werte strukturell gar nicht (nicht bloß „nicht angezeigt"):
    assert (ps.gedeckt_cent, ps.luecke_cent, ps.differenz_abgesichert) == (0, 0, False)
    assert not hasattr(ps, "buergschaft_wirksam_cent")


# --------------------------------------------------------------------------- #
# Bereitschafts-Duplikate: Unique-Index (token, posten_id)
# --------------------------------------------------------------------------- #
def test_bereitschaft_duplikat_scheitert_an_der_db(session):
    zug = _link(session, name="Doppel", rolle=Rolle.TEILNEHMER, token="gf8-doppel")
    posten = _posten(session, "Doppel-Posten (GF8)")
    session.add(Bereitschaft(token=zug.token, posten_id=posten.id, betrag_cent=1000))
    session.commit()
    session.add(Bereitschaft(token=zug.token, posten_id=posten.id, betrag_cent=2000))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_doppelter_submit_ueberschreibt_statt_dupliziert(client, session):
    zug = _link(session, name="Zweimal", rolle=Rolle.TEILNEHMER, token="gf8-zweimal")
    posten = _posten(session, "Zweimal-Posten (GF8)")
    for euro in ("30", "45"):
        client.post(
            f"/bereitschaft?token={zug.token}", data={"posten_id": posten.id, "betrag": euro}
        )
    zeilen = session.exec(
        select(Bereitschaft).where(
            Bereitschaft.token == zug.token, Bereitschaft.posten_id == posten.id
        )
    ).all()
    assert len(zeilen) == 1 and zeilen[0].betrag_cent == 4500


# --------------------------------------------------------------------------- #
# HTMX-Mutation auf unbekannte Posten-id: HX-Redirect statt Template-Crash
# --------------------------------------------------------------------------- #
def test_htmx_auf_unbekannten_posten_laedt_neu_statt_500(client, session):
    posten = _posten(session, "Wegwerf-Posten (GF8)", K_euro=100)
    zug = _link(session, name="Stale", rolle=Rolle.TEILNEHMER, token="gf8-stale")
    weg_id = posten.id
    session.delete(posten)
    session.commit()
    antwort = client.post(
        f"/buergschaft?token={zug.token}",
        data={"posten_id": weg_id, "betrag": "10"},
        headers={"HX-Request": "true"},
    )
    assert antwort.status_code == 200
    assert antwort.headers.get("HX-Redirect") == "/"


# --------------------------------------------------------------------------- #
# Einrichtungs-Wizard: GF_SETUP_CODE + PK-1-Schutz (frische Instanz je Test)
# --------------------------------------------------------------------------- #
@pytest.fixture
def frisch(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'gf8-einrichtung.db'}",
        connect_args={"check_same_thread": False},
    )
    monkeypatch.setattr(db, "_engine", engine)
    db.init_db()
    yield TestClient(app)
    engine.dispose()


def _einrichten(client, **felder):
    daten = {"titel": "Garten", "name": "Maria", "rundung": "5", "schwelle": "4"}
    daten.update(felder)
    return client.post("/einrichten", data=daten)


def test_setup_code_wird_verlangt_und_geprueft(frisch, monkeypatch):
    monkeypatch.setenv("GF_SETUP_CODE", "geheim-123")
    assert 'name="setup_code"' in frisch.get("/einrichten").text
    # ohne/mit falschem Code: 403, nichts angelegt — der Code wird nie zurück-geechot
    for kaputt in ({}, {"setup_code": "falsch"}):
        antwort = _einrichten(frisch, **kaputt)
        assert antwort.status_code == 403
        assert "geheim-123" not in antwort.text
    with db.session() as s:
        assert s.exec(select(Zugang)).all() == []
    assert _einrichten(frisch, setup_code="geheim-123").status_code == 200


def test_ohne_setup_code_laeuft_der_wizard_wie_bisher(frisch, monkeypatch):
    monkeypatch.delenv("GF_SETUP_CODE", raising=False)
    assert 'name="setup_code"' not in frisch.get("/einrichten").text
    assert _einrichten(frisch).status_code == 200


def test_wizard_legt_projekt_mit_pk_1_an(frisch):
    # `id=1` fest: die PK-Kollision stoppt einen zweiten, gleichzeitigen Wizard-Abschluss
    # (statt still ein zweites Projekt + einen zweiten Oberadmin anzulegen).
    assert _einrichten(frisch).status_code == 200
    with db.session() as s:
        projekte = s.exec(select(Projekt)).all()
        assert [p.id for p in projekte] == [1]
