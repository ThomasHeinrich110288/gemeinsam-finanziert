"""Tests: Bürgschaft (Backstop, nur Phase B) + Gesamt-Regler-UI
(`gemeinsam_finanziert`, Kanon `docs/BAUPLAN.md` §6/§7, Invarianten I-S7/I-S10).

Kern:
- **Backstop-Property** — Bürgschaft greift **nur bei Lücke** (`B < K`), füllt sie proportional, **gedeckelt je Bürge** an der hinterlegten Höhe und **insgesamt an `K`** (≤ Lücke);
  bei voller Deckung (`B ≥ K`) wird sie **nie** abgebucht (`verbuergt_wirksam`, §7).
- **I-S10** — Bürgschaft **nur in Phase B** (Posten mit `K`); in Phase A wird die Eingabe
  serverseitig verworfen (das Feld erscheint dort nicht).
- **Regler-Property (UI)** — der über die Route gesetzte Gesamt-Regler skaliert **alle** Posten
  einer Person proportional (`eff = roh·min(1, Regler/Σroh)`, I-S7) und schlägt aufs Aggregat durch.

Engine-Teil: reine Property-/Unit-Tests (Cent, `int`, kein Float). Web-Teil: TestClient gegen die
Route `/buergschaft` (eigene `GF_DB` wie in test_web.py, eindeutige `sr5-…`-Tokens)."""

from __future__ import annotations


# Gleiche geteilte Test-DB wie die übrigen Web-Tests (kein Wischen beim Import — s. test_web.py).

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.engine import Bereitschaft, Person, Posten, Snapshot, rechne  # noqa: E402
from gemeinsam_finanziert.models import Bereitschaft as BRow  # noqa: E402
from gemeinsam_finanziert.models import Posten as PRow  # noqa: E402
from gemeinsam_finanziert.models import Projekt, Rolle, Zugang  # noqa: E402

EUR = 100  # 1 € = 100 Cent


# --------------------------------------------------------------------------- #
# Engine — Bürgschafts-Backstop (§7)
# --------------------------------------------------------------------------- #
def _snap(paare, K_cent, *, oberadmin_index=0, rundung_euro=5):
    """Snapshot mit einem Posten „x"; `paare` = (roh_cent, buergschaft_cent) je Person."""
    personen = tuple(
        Person(id=f"p{i}", ist_oberadmin=(i == oberadmin_index)) for i in range(len(paare))
    )
    bereit = tuple(
        Bereitschaft(person_id=f"p{i}", posten_id="x", roh_cent=b, buergschaft_cent=g)
        for i, (b, g) in enumerate(paare)
    )
    return Snapshot(
        posten=(Posten(id="x", K_cent=K_cent),),
        personen=personen,
        bereitschaften=bereit,
        rundung_euro=rundung_euro,
    )


def test_buergschaft_fuellt_luecke_bei_unterdeckung():
    """B=60 € < K=100 €: Lücke 40 €. Ein:e Bürge (Höhe 100 €) füllt sie ganz → Lücke 0, wirksam
    40 €. Die Bereitschaft bleibt unangetastet (anteil = volle Bereitschaft); die Bürgschaft kommt
    obendrauf (eigene Zahl: 60 + 40 = 100 €)."""
    pa = rechne(_snap([(0, 0), (60 * EUR, 100 * EUR)], 100 * EUR, oberadmin_index=0)).fuer("x")
    assert pa.ueberdeckung is False
    assert pa.anteil_je_person == {"p1": 60 * EUR}          # Bereitschaft-Anteil (ohne Bürgschaft)
    assert pa.buergschaft_je_person == {"p1": 40 * EUR}     # Backstop füllt die Lücke
    assert pa.buergschaft_wirksam_cent == 40 * EUR
    assert pa.luecke_cent == 0                              # voll gedeckt (durch Bürgschaft)


def test_volle_deckung_buergschaft_nie_abgebucht():
    """B=110 € ≥ K=100 € (Überdeckung): die Bürgschaft (Höhe 100 €) wird **nie** abgebucht —
    reiner Backstop (§7)."""
    pa = rechne(_snap([(60 * EUR, 100 * EUR), (50 * EUR, 100 * EUR)], 100 * EUR)).fuer("x")
    assert pa.ueberdeckung is True
    assert pa.buergschaft_wirksam_cent == 0
    assert pa.buergschaft_je_person == {}
    assert pa.luecke_cent == 0


def test_genau_gedeckt_keine_buergschaft():
    """Grenzfall B = K (Unterdeckungs-Zweig, Lücke 0): keine Bürgschaft, selbst wenn hinterlegt."""
    pa = rechne(_snap([(60 * EUR, 200 * EUR), (40 * EUR, 200 * EUR)], 100 * EUR)).fuer("x")
    assert pa.buergschaft_wirksam_cent == 0
    assert pa.luecke_cent == 0


@pytest.mark.parametrize("bea,ali,first,second,gap", [
    (90, 10, 90, 10, 0), (180, 20, 90, 10, 0), (18, 20, 18, 20, 62),
    (100, 10, 90, 10, 0), (0, 0, 0, 0, 100),
])
def test_second_round_is_proportional(bea, ali, first, second, gap):
    result = rechne(_snap([(20000, 0), (0, bea * EUR), (0, ali * EUR)], 30000)).fuer("x")
    assert result.anteil_je_person == {"p0": 20000}
    assert result.buergschaft_je_person.get("p1", 0) == first * EUR
    assert result.buergschaft_je_person.get("p2", 0) == second * EUR
    assert result.luecke_cent == gap * EUR


def test_buergschaft_mehrere_buergen_gleiche_teile():
    """B=40 €, K=100 € (Lücke 60 €), zwei Bürgen je Höhe 100 € → je 30 € (gleiche Teile)."""
    pa = rechne(_snap([(40 * EUR, 0), (0, 100 * EUR), (0, 100 * EUR)], 100 * EUR, oberadmin_index=0)).fuer("x")
    assert pa.buergschaft_je_person == {"p1": 30 * EUR, "p2": 30 * EUR}
    assert pa.buergschaft_wirksam_cent == 60 * EUR
    assert pa.luecke_cent == 0


def test_buergschaft_in_phase_A_ignoriert():
    """I-S10: ohne Ziel (Phase A) gibt es keine Abrechnung und keine Bürgschaft — auch wenn im
    Snapshot eine Höhe steht (die Web-Schicht lässt sie gar nicht erst zu)."""
    pa = rechne(_snap([(30 * EUR, 100 * EUR), (20 * EUR, 100 * EUR)], None)).fuer("x")
    assert pa.phase == "A"
    assert pa.buergschaft_wirksam_cent == 0
    assert pa.buergschaft_je_person == {}
    assert pa.luecke_cent == 0


def test_buergschaft_hoehe_an_K_gedeckelt():
    """Höhe > K wird an K gedeckelt (Modell §12). B=0, K=50 €, eine:r bürgt 100 € → höchstens
    die Lücke 50 € wirksam (insgesamt an K, §7)."""
    pa = rechne(_snap([(0, 0), (0, 100 * EUR)], 50 * EUR, oberadmin_index=0)).fuer("x")
    assert pa.buergschaft_wirksam_cent == 50 * EUR
    assert pa.luecke_cent == 0


@settings(max_examples=500)
@given(
    paare=st.lists(
        st.tuples(st.integers(0, 50000), st.integers(0, 50000)), min_size=1, max_size=6
    ),
    K=st.integers(0, 100000),
    rundung=st.sampled_from([1, 5]),
)
def test_property_buergschaft_backstop(paare, K, rundung):
    """[Backstop-Property §7] p0 = Oberadmin; `paare` = (Bereitschaft, Bürgschaft) je Person.

    - **Nur bei Lücke:** `B ≥ K` ⇒ wirksam 0 (nie abgebucht).
    - **Gedeckelt:** Σ wirksam ≤ Lücke `K−B` ≤ K; je Bürge ≤ hinterlegte Höhe.
    - **Offene Rest-Lücke:** `luecke_cent = (K−B) − wirksam ≥ 0` (I-S3)."""
    pa = rechne(_snap(paare, K, oberadmin_index=0, rundung_euro=rundung)).fuer("x")
    B = sum(b for b, _ in paare)

    if B >= K:  # volle Deckung (Unter-Grenzfall B=K oder Überdeckung) ⇒ Bürgschaft nie abgebucht
        assert pa.buergschaft_wirksam_cent == 0
        assert pa.buergschaft_je_person == {}
    else:
        luecke_roh = K - B
        assert pa.buergschaft_wirksam_cent == sum(pa.buergschaft_je_person.values())
        assert pa.buergschaft_wirksam_cent == min(luecke_roh, sum(g for _, g in paare))
        equivalent = rechne(_snap([(min(g, K), 0) for _, g in paare], luecke_roh,
                                  rundung_euro=rundung)).fuer("x")
        assert pa.buergschaft_je_person == equivalent.anteil_je_person
        assert pa.buergschaft_wirksam_cent <= K            # insgesamt ≤ K (§7)
        for i, (_, hoehe) in enumerate(paare):
            assert pa.buergschaft_je_person.get(f"p{i}", 0) <= hoehe  # je Bürge ≤ Höhe
        assert pa.luecke_cent == luecke_roh - pa.buergschaft_wirksam_cent
        assert pa.luecke_cent >= 0


@settings(max_examples=200)
@given(
    paare=st.lists(
        st.tuples(st.integers(0, 50000), st.integers(0, 50000)), min_size=1, max_size=6
    ),
    K=st.integers(0, 100000),
)
def test_property_buergschaft_determinismus(paare, K):
    """[I-S9] Gleicher Snapshot mit Bürgschaften ⇒ identisches Ergebnis (kein Zufall)."""
    snap = _snap(paare, K, oberadmin_index=0)
    assert rechne(snap) == rechne(snap)


# --------------------------------------------------------------------------- #
# Web — Routen-Setup (wie test_web)
# --------------------------------------------------------------------------- #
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
    # Ankommen abgeschlossen markieren (sonst leitet `/` auf `/ankommen`); diese Tests prüfen
    # die Posten-Seite, nicht das Ankommens-Tor (das prüft test_ankommen.py).
    zug = session.get(Zugang, token)
    if zug is None:
        zug = Z.link_anlegen(session, name=name, rolle=rolle, token=token)
    zug.onboarding_fertig = True
    session.add(zug)
    return zug


def _projekt(session):
    from sqlmodel import select

    p = session.exec(select(Projekt).order_by(Projekt.id)).first()
    if p is None:
        p = Projekt(titel="Testprojekt")
        session.add(p)
        session.commit()
    return p


def _posten(session, titel: str) -> PRow:
    p = PRow(titel=titel)
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


def _block(html: str, posten_id: int) -> str:
    anker = f'id="posten-{posten_id}"'
    start = html.index(anker)
    ende = html.index("</section>", start)
    return html[start:ende]


def _norm(s: str) -> str:
    """Whitespace kollabieren — robuste Text-Asserts trotz Zeilenumbrüchen im Template."""
    return " ".join(s.split())


def _setze_bereitschaft(client, token, posten_id, euro):
    r = client.post(
        f"/bereitschaft?token={token}",
        data={"posten_id": str(posten_id), "betrag": str(euro)},
        follow_redirects=False,
    )
    assert r.status_code == 303
    return r


def _setze_ziel(client, token, posten_id, betrag):
    r = client.post(
        f"/posten/{posten_id}/ziel?token={token}",
        data={"betrag": str(betrag)},
        follow_redirects=False,
    )
    assert r.status_code == 303
    return r


def _buerg_row(session, token, posten_id):
    from sqlmodel import select

    return session.exec(
        select(BRow).where(BRow.token == token, BRow.posten_id == posten_id)
    ).first()


# --------------------------------------------------------------------------- #
# I-S10 — Bürgschaft NUR in Phase B (serverseitig)
# --------------------------------------------------------------------------- #
def test_buergschaft_nur_phase_B(client, session):
    """Phase A (kein K): `/buergschaft` verwirft die Eingabe (I-S10); Phase B: gespeichert,
    an K gedeckelt (§7/§12)."""
    _projekt(session)
    posten = _posten(session, "Tickets sr5-a")
    _link(session, name="Thea", rolle=Rolle.OBERADMIN, token="sr5a-ober")
    session.commit()

    # Phase A → Eingabe verworfen (kein Feld; serverseitig nichts gespeichert).
    r = client.post(
        "/buergschaft?token=sr5a-ober",
        data={"posten_id": str(posten.id), "betrag": "50"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    session.expire_all()
    zeile = _buerg_row(session, "sr5a-ober", posten.id)
    assert zeile is None or zeile.buergschaft_cent is None   # I-S10: in Phase A nichts hinterlegt

    # Ziel setzen → Phase B; jetzt nimmt die Bürgschaft an (an K gedeckelt).
    _setze_ziel(client, "sr5a-ober", posten.id, 200)
    r = client.post(
        "/buergschaft?token=sr5a-ober",
        data={"posten_id": str(posten.id), "betrag": "50"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    session.expire_all()
    assert _buerg_row(session, "sr5a-ober", posten.id).buergschaft_cent == 50 * EUR

    # Über K hinaus → an K (200 €) gedeckelt (§7/§12).
    client.post(
        "/buergschaft?token=sr5a-ober",
        data={"posten_id": str(posten.id), "betrag": "300"},
        follow_redirects=False,
    )
    session.expire_all()
    assert _buerg_row(session, "sr5a-ober", posten.id).buergschaft_cent == 200 * EUR


# --------------------------------------------------------------------------- #
# Bürgschaft füllt die Lücke — Anzeige (§7): Deckung + Polster, eigene Zahl inkl. Backstop
# --------------------------------------------------------------------------- #
def test_buergschaft_deckt_luecke_und_zeigt_polster(client, session):
    """4 Beitragende je 30 € (B=120 €), K=200 € (Lücke 80 €); Anna bürgt 200 € → füllt die Lücke
    ganz. Annas Seite: „Dein Beitrag 110 €" (30 + 80 Backstop), Aggregat „200 € von 200 € gedeckt",
    „Davon 80 € durch Bürgschaft abgesichert", keine offene Lücke."""
    _projekt(session)
    posten = _posten(session, "Tickets sr5-b")
    _link(session, name="Obi", rolle=Rolle.OBERADMIN, token="sr5b-ober")
    for name, tok in [("Anna", "sr5b-anna"), ("Bob", "sr5b-bob"),
                      ("Cleo", "sr5b-cleo"), ("Dora", "sr5b-dora")]:
        _link(session, name=name, rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()

    for tok in ("sr5b-anna", "sr5b-bob", "sr5b-cleo", "sr5b-dora"):
        _setze_bereitschaft(client, tok, posten.id, 30)
    _setze_ziel(client, "sr5b-ober", posten.id, 200)

    # Anna hinterlegt eine Bürgschaft, die die ganze Lücke deckt.
    client.post(
        "/buergschaft?token=sr5b-anna",
        data={"posten_id": str(posten.id), "betrag": "200"},
        follow_redirects=False,
    )

    block = _norm(_block(client.get("/?token=sr5b-anna").text, posten.id))
    assert "Dein Beitrag" in block
    assert "110 €" in block                                  # 30 € Bereitschaft + 80 € Backstop
    assert "200 € von 200 € gedeckt." in block               # voll gedeckt (§7)
    assert "Davon 80 € durch Bürgschaft abgesichert." in block
    assert "Es fehlen noch" not in block                     # keine offene Lücke mehr

    # I-S4 bleibt: keine fremden Namen auf der Seite.
    seite = client.get("/?token=sr5b-anna").text
    for fremd in ("Bob", "Cleo", "Dora"):
        assert fremd not in seite


# --------------------------------------------------------------------------- #
# Regler-UI (§6/I-S7) — aus der Oberfläche ENTFERNT. Die frühere Route `/regler` + das Seitenfeld
# „Deine Gesamt-Obergrenze" gibt es nicht mehr (Eingabe rein pro Posten, Kopf-Anzeige statt Deckel).
# Die Engine-Fähigkeit I-S7 ruht intern und ist weiterhin auf Engine-Ebene getestet
# (`test_engine.py`, `Person(regler_cent=…)`). Hier: nur noch der Negativ-Beweis.
# --------------------------------------------------------------------------- #
def test_regler_ui_entfernt(client, session):
    """Keine Regler-Route (POST `/regler` → 404) und kein Regler-Feld auf der Seite (§6)."""
    _projekt(session)
    _posten(session, "Posten sr5-d")
    _link(session, name="Ina", rolle=Rolle.TEILNEHMER, token="sr5d-ina")
    session.commit()

    assert client.post("/regler?token=sr5d-ina", data={"betrag": "50"}).status_code == 404
    seite = client.get("/?token=sr5d-ina").text
    assert 'action="/regler"' not in seite
    assert 'Deine Gesamt-Obergrenze' not in seite
