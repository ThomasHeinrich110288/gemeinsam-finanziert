"""Edge-Cases (§21) + Eingabe-Validierung/Autoescape/CSRF (§19).

Drei Schichten, getrennt nach Reinheit:

1. **Engine (rein, isoliert, §21):** `K=0`, `B=0` bei `K>0` (keine Division durch 0), `Regler=0`,
   `Bereitschaft 0`, Phase-Rückfall (`K` geleert ⇒ Anteile/Bürgschaften inaktiv). Reine
   Snapshot→Abrechnung-Aufrufe — kein DB-/Web-Bezug, deshalb pro Test vollständig isoliert.
2. **Validierung (rein, §19/§21):** `euro_cent_strikt` **weist** Negatives/Unlesbares/zu Großes
   **ab** (`None`) statt es auf 0 zu quetschen; `euro_cent` bleibt lenient; `0 €` zeigt „0 €".
3. **Web (§19/§21):** abgewiesene Eingaben lassen die gespeicherte Zeile **unverändert** (kein
   stilles Nullsetzen einer Zusage); Phase-Rückfall deaktiviert die Bürgschaft; Jinja-Autoescape
   gegen Injektion; das Session-Cookie ist `SameSite=Lax` (pragmatischer CSRF-Schutz, §19).

Die Web-Tests teilen sich die `GF_DB` mit den übrigen Test-Modulen (geteilter
pytest-Prozess) — daher **eindeutige** `edge-…`-Tokens, Zustands-Prüfung an der **DB-Zeile**
(nicht an der ganzen Seite, die alle Posten listet) und seiten-Aussagen auf den **eigenen**
Posten-Block gescoped. Robust gegen `pytest-randomly`-Reihenfolge und Re-Runs."""

from __future__ import annotations



import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.engine import (  # noqa: E402
    Bereitschaft,
    Person,
    Posten,
    Snapshot,
    rechne,
)
from gemeinsam_finanziert.models import Bereitschaft as DBBereitschaft  # noqa: E402
from gemeinsam_finanziert.models import Posten as DBPosten  # noqa: E402
from gemeinsam_finanziert.models import Projekt, Rolle, Zugang  # noqa: E402
from gemeinsam_finanziert.templating import MAX_CENT, euro, euro_cent, euro_cent_strikt  # noqa: E402

EUR = 100  # 1 € = 100 Cent


# =========================================================================== #
# 1 — Engine-Edge-Cases (§21), rein und isoliert
# =========================================================================== #
def _snap(betraege_cent, K_cent, *, regler=None, buergschaften=None, oberadmin_index=0):
    """Ein-Posten-Snapshot: je Person eine Roh-Bereitschaft (+ optional Regler/Bürgschaft).
    `regler`/`buergschaften` als Liste gleicher Länge wie `betraege_cent` (oder None)."""
    n = len(betraege_cent)
    regler = regler or [None] * n
    buerg = buergschaften or [0] * n
    personen = tuple(
        Person(id=f"p{i}", regler_cent=regler[i], ist_oberadmin=(i == oberadmin_index))
        for i in range(n)
    )
    bereit = tuple(
        Bereitschaft(person_id=f"p{i}", posten_id="x", roh_cent=c, buergschaft_cent=buerg[i])
        for i, c in enumerate(betraege_cent)
    )
    return Snapshot(
        posten=(Posten(id="x", K_cent=K_cent),), personen=personen, bereitschaften=bereit
    )


def test_K_null_niemand_zahlt():
    """`K = 0` (Phase B): niemand zahlt — alle Anteile 0, keine Lücke. Anzeige „0 €" (§21)."""
    pa = rechne(_snap([50 * EUR, 50 * EUR], K_cent=0)).fuer("x")
    assert pa.phase == "B"
    assert pa.anteil_je_person == {}      # 0-Beträge stehen nicht in der Liste (nichts zu zahlen)
    assert pa.luecke_cent == 0
    assert euro(pa.K_cent) == "0 €"        # die Anzeige-Kante (§21)


def test_K_null_keine_buergschaft_abgebucht():
    """`K = 0` mit hinterlegter Bürgschaft: keine Lücke ⇒ Bürgschaft **nie** abgebucht (§7)."""
    pa = rechne(_snap([0, 0], K_cent=0, buergschaften=[500 * EUR, 500 * EUR])).fuer("x")
    assert pa.buergschaft_wirksam_cent == 0
    assert pa.buergschaft_je_person == {}
    assert pa.luecke_cent == 0


def test_B_null_bei_K_positiv_keine_division_durch_null():
    """**Keine Beitragenden / `B = 0` bei `K > 0`** ⇒ keine Division durch 0 (Guard, §21):
    Fall 1 (Unterdeckung), die volle Lücke `K` offen, keine Anteile."""
    pa = rechne(_snap([0, 0], K_cent=200 * EUR)).fuer("x")
    assert pa.phase == "B"
    assert pa.ueberdeckung is False
    assert pa.summe_eff_cent == 0
    assert pa.anteil_je_person == {}
    assert pa.luecke_cent == 200 * EUR     # volle Lücke offen (keine Bürgschaft hinterlegt)


def test_B_null_bei_K_positiv_buergschaft_fuellt():
    """`B = 0`, `K > 0`, aber Bürgschaft hinterlegt: der Backstop füllt die Lücke (keine Division,
    §21/§7) — die Lücke schrumpft um die wirksame Bürgschaft."""
    pa = rechne(_snap([0], K_cent=100 * EUR, buergschaften=[100 * EUR])).fuer("x")
    assert pa.summe_eff_cent == 0
    assert pa.buergschaft_wirksam_cent == 100 * EUR
    assert pa.luecke_cent == 0


def test_regler_null_alle_eff_null():
    """**Regler = 0** ⇒ alle effektiven Beträge 0 (wie „nichts zugesagt", §21) — keine Division,
    keine Anteile, volle Lücke."""
    pa = rechne(_snap([80 * EUR, 40 * EUR], K_cent=100 * EUR, regler=[0, 0])).fuer("x")
    assert pa.summe_eff_cent == 0
    assert all(v == 0 for v in pa.eff_je_person.values())
    assert pa.anteil_je_person == {}
    assert pa.luecke_cent == 100 * EUR


def test_bereitschaft_null_zulaessig_rueckzug():
    """**Bereitschaft 0** zulässig (= Rückzug, §21): die Person trägt 0, die anderen rechnen
    normal weiter."""
    pa = rechne(_snap([0, 60 * EUR, 60 * EUR], K_cent=100 * EUR, oberadmin_index=2)).fuer("x")
    assert pa.eff_je_person["p0"] == 0
    assert "p0" not in pa.anteil_je_person   # zahlt nichts (0 € nicht in der Liste)
    assert sum(pa.anteil_je_person.values()) == 100 * EUR  # Überdeckung: Σ = K trotz Rückzug


def test_phase_rueckfall_K_geleert_anteile_und_buergschaft_inaktiv():
    """**Phase-Rückfall (§21):** derselbe Snapshot einmal mit `K` (Phase B), einmal ohne (`K=None`,
    Phase A). In Phase A sind **Anteile und Bürgschaften inaktiv** — kein Anteil, keine wirksame
    Bürgschaft, keine ausgewiesene Lücke."""
    bs = [40 * EUR]
    buerg = [100 * EUR]
    pa_b = rechne(_snap(bs, K_cent=200 * EUR, buergschaften=buerg)).fuer("x")
    assert pa_b.phase == "B"
    assert pa_b.anteil_je_person == {"p0": 40 * EUR}    # zahlt die volle Bereitschaft
    assert pa_b.buergschaft_wirksam_cent > 0            # Bürgschaft aktiv (Lücke 160 €)

    pa_a = rechne(_snap(bs, K_cent=None, buergschaften=buerg)).fuer("x")
    assert pa_a.phase == "A"
    assert pa_a.anteil_je_person == {}                  # Anteile inaktiv
    assert pa_a.buergschaft_wirksam_cent == 0           # Bürgschaft inaktiv (§7/I-S10)
    assert pa_a.buergschaft_je_person == {}
    assert pa_a.luecke_cent == 0


# =========================================================================== #
# 2 — Eingabe-Validierung (§19/§21), rein
# =========================================================================== #
@pytest.mark.parametrize(
    "text,cent",
    [
        ("45", 45 * EUR),
        ("45,50", 4550),
        ("45.50", 4550),
        ("0", 0),                       # 0 ist GÜLTIG (Rückzug/„niemand zahlt", §21)
        ("1.000", 1000 * EUR),          # Tausendertrenner
        ("1000000", MAX_CENT),          # exakt an der Obergrenze (§19) — noch gültig
    ],
)
def test_euro_cent_strikt_gueltig(text, cent):
    assert euro_cent_strikt(text) == cent


@pytest.mark.parametrize(
    "text",
    [
        "",            # leer → abgewiesen (die Route gibt „leer" eine eigene Bedeutung)
        "   ",         # nur Whitespace
        None,
        "-5",          # negativ (§21) → abgewiesen
        "-0,01",       # knapp negativ
        "abc",         # unlesbar (§21)
        "12,3,4",      # Unsinn
        "1000001",     # über der Obergrenze (§19)
        "5e9",         # riesig (Decimal lesbar, aber > MAX_CENT)
    ],
)
def test_euro_cent_strikt_weist_ab(text):
    assert euro_cent_strikt(text) is None


def test_euro_cent_lenient_quetscht_statt_abzuweisen():
    """`euro_cent` bleibt die bequeme, lenient Form: Negatives/Unlesbares → 0, über der
    Obergrenze gekappt (kein `None`). Die Routen nutzen bewusst die strikte Form."""
    assert euro_cent("-5") == 0
    assert euro_cent("abc") == 0
    assert euro_cent("") == 0
    assert euro_cent("45") == 45 * EUR
    assert euro_cent("1000001") == MAX_CENT   # gekappt (lenient), nicht abgewiesen


def test_euro_zeigt_null_euro():
    """Anzeige-Kante: 0 → „0 €" (§21 „Anzeige 0 €"); None → „—"."""
    assert euro(0) == "0 €"
    assert euro(None) == "—"


# =========================================================================== #
# 3 — Web-Validierung & Härtung (§19/§21)
# =========================================================================== #
def _frische_verbindung():
    """Stale Pool-Verbindungen fallen lassen (geteilter Prozess) + Tabellen idempotent sichern."""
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


def _posten(session, titel: str) -> DBPosten:
    p = DBPosten(titel=titel)
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


def _block(html: str, posten_id: int) -> str:
    """Den `<section>`-Block GENAU dieses Postens ausschneiden (die Seite listet alle Posten)."""
    anker = f'id="posten-{posten_id}"'
    start = html.index(anker)
    ende = html.index("</section>", start)
    return html[start:ende]


def _bereitschaft_zeile(session, token: str, posten_id: int) -> DBBereitschaft | None:
    from sqlmodel import select

    return session.exec(
        select(DBBereitschaft).where(
            DBBereitschaft.token == token, DBBereitschaft.posten_id == posten_id
        )
    ).first()


# --------------------------------------------------------------------------- #
# §19/§21 — abgewiesene Eingabe lässt die gespeicherte Zusage UNVERÄNDERT
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("muell", ["-5", "abc", "12,3,4"])
def test_negative_oder_unlesbare_bereitschaft_abgewiesen(client, session, muell):
    """Erst eine gültige Bereitschaft (50 €) setzen, dann Müll posten: die DB-Zeile bleibt **50 €**
    — kein stilles Nullsetzen (§19/§21). Geprüft an der **Zeile** (nicht der Seite)."""
    _projekt(session)
    posten = _posten(session, "Edge-Validierung 1")
    _link(session, name="EdgeVal", rolle=Rolle.TEILNEHMER, token="edge-val")
    session.commit()

    r = client.post("/bereitschaft?token=edge-val",
                    data={"posten_id": str(posten.id), "betrag": "50"}, follow_redirects=False)
    assert r.status_code == 303
    zeile = _bereitschaft_zeile(session, "edge-val", posten.id)
    assert zeile is not None and zeile.betrag_cent == 50 * EUR

    # Müll → abgewiesen, Zeile unverändert.
    r = client.post("/bereitschaft?token=edge-val",
                    data={"posten_id": str(posten.id), "betrag": muell}, follow_redirects=False)
    assert r.status_code == 303
    session.expire_all()
    zeile = _bereitschaft_zeile(session, "edge-val", posten.id)
    assert zeile.betrag_cent == 50 * EUR     # UNVERÄNDERT (nicht 0)


def test_leere_bereitschaft_ist_rueckzug_null(client, session):
    """Leeres Feld = Rückzug → 0 (Bereitschaft 0 zulässig, §21) — bewusst KEIN Abweisen."""
    _projekt(session)
    posten = _posten(session, "Edge-Validierung 2")
    _link(session, name="EdgeLeer", rolle=Rolle.TEILNEHMER, token="edge-leer")
    session.commit()

    client.post("/bereitschaft?token=edge-leer",
                data={"posten_id": str(posten.id), "betrag": "30"}, follow_redirects=False)
    client.post("/bereitschaft?token=edge-leer",
                data={"posten_id": str(posten.id), "betrag": ""}, follow_redirects=False)
    session.expire_all()
    zeile = _bereitschaft_zeile(session, "edge-leer", posten.id)
    assert zeile.betrag_cent == 0            # leer = Rückzug


def test_regler_route_entfernt(client, session):
    """Die Teilnehmer-Regler-Route `/regler` ist **entfernt** (Eingabe rein pro Posten,
    Kopf-Anzeige statt Deckel) — ein POST darauf trifft kein Handler mehr (404). Die Spalte
    `regler_cent` bleibt im Modell stehen (live-DB-sicher) und bleibt None."""
    # Frischer Token: „edge-reg" trug in Altläufen einen Regler-Wert in der persistenten
    # Test-DB — ein neuer Token startet sauber (Modell-Default None) und beweist: keine Schreibroute.
    _link(session, name="EdgeRegNs3", rolle=Rolle.TEILNEHMER, token="edge-reg-ns3")
    session.commit()

    r = client.post("/regler?token=edge-reg-ns3", data={"betrag": "100"}, follow_redirects=False)
    assert r.status_code == 404
    session.expire_all()
    assert session.get(Zugang, "edge-reg-ns3").regler_cent is None   # nie gesetzt — keine UI mehr


def test_muell_K_abgewiesen_bestehendes_bleibt(client, session):
    """K-Müll (negativ/unlesbar) wird abgewiesen — das bestehende `K` bleibt; leer ⇒ Phase A."""
    _projekt(session)
    posten = _posten(session, "Edge-Validierung K")
    _link(session, name="EdgeKOber", rolle=Rolle.OBERADMIN, token="edge-k-ober")
    session.commit()

    client.post(f"/posten/{posten.id}/ziel?token=edge-k-ober",
                data={"betrag": "120"}, follow_redirects=False)
    session.expire_all()
    assert session.get(DBPosten, posten.id).betrag_cent == 120 * EUR

    # Müll → abgewiesen, K bleibt 120 €.
    client.post(f"/posten/{posten.id}/ziel?token=edge-k-ober",
                data={"betrag": "-9"}, follow_redirects=False)
    session.expire_all()
    assert session.get(DBPosten, posten.id).betrag_cent == 120 * EUR


# --------------------------------------------------------------------------- #
# §21 — Phase-Rückfall: K geleert ⇒ Anteil + Bürgschaft verschwinden (über die Routen)
# --------------------------------------------------------------------------- #
def test_phase_rueckfall_ueber_routen_buergschaft_inaktiv(client, session):
    """Phase B mit Lücke + Bürgschaft ⇒ Anna sieht „Dein Beitrag" inkl. Backstop. `K` geleert ⇒
    Phase A ⇒ kein Anteil mehr sichtbar (Bürgschaft inaktiv), `K` ist `None` (§21)."""
    _projekt(session)
    posten = _posten(session, "Edge-Rückfall")
    _link(session, name="EdgeROber", rolle=Rolle.OBERADMIN, token="edge-r-ober")
    _link(session, name="EdgeRAnna", rolle=Rolle.TEILNEHMER, token="edge-r-anna")
    session.commit()

    # Phase B: K = 200 €, Anna sagt 40 € zu und hinterlegt 100 € Bürgschaft (nur Phase B möglich).
    client.post(f"/posten/{posten.id}/ziel?token=edge-r-ober",
                data={"betrag": "200"}, follow_redirects=False)
    client.post("/bereitschaft?token=edge-r-anna",
                data={"posten_id": str(posten.id), "betrag": "40"}, follow_redirects=False)
    r = client.post("/buergschaft?token=edge-r-anna",
                    data={"posten_id": str(posten.id), "betrag": "100"}, follow_redirects=False)
    assert r.status_code == 303

    block = _block(client.get("/?token=edge-r-anna").text, posten.id)
    assert "Dein Beitrag" in block                       # eigener Anteil sichtbar (Phase B)
    assert "140 €" in block                            # 40 € Zusage + 100 € wirksame Bürgschaft
    # „deiner Bürgschaft" markiert die Aktiv-Zeile eindeutig (das Formular-Label heißt „Deine
    # Bürgschaft") — der Backstop ist aktiv (Lücke offen).
    assert "deiner Bürgschaft" in block

    # Phase-Rückfall: K leeren → Phase A.
    r = client.post(f"/posten/{posten.id}/ziel?token=edge-r-ober",
                    data={"betrag": ""}, follow_redirects=False)
    assert r.status_code == 303
    session.expire_all()
    assert session.get(DBPosten, posten.id).betrag_cent is None   # zurück in Phase A

    block = _block(client.get("/?token=edge-r-anna").text, posten.id)
    assert "Dein Beitrag" not in block                    # Anteil inaktiv
    assert "deiner Bürgschaft" not in block             # Bürgschaft inaktiv (Aktiv-Zeile weg)
    # Entscheidung 27.12.2026: Bei Rückkehr nach A erlischt die Bürgschaft.
    zeile = _bereitschaft_zeile(session, "edge-r-anna", posten.id)
    assert zeile.buergschaft_cent is None
    client.post(f"/posten/{posten.id}/ziel?token=edge-r-ober",
                data={"betrag": "200"}, follow_redirects=False)
    block = _block(client.get("/?token=edge-r-anna").text, posten.id)
    assert "40 €" in block and "140 €" not in block


# --------------------------------------------------------------------------- #
# §19 — Jinja-Autoescape gegen Injektion (Freitext Posten-Titel)
# --------------------------------------------------------------------------- #
def test_autoescape_postentitel(client, session):
    """Ein HTML-haltiger Posten-Titel wird **escaped** gerendert (Jinja-Autoescape, §19) — der
    rohe Tag erreicht das DOM nicht."""
    _projekt(session)
    posten = _posten(session, "<b>edge-esc</b>")
    _link(session, name="EdgeEsc", rolle=Rolle.TEILNEHMER, token="edge-esc-tok")
    session.commit()

    block = _block(client.get("/?token=edge-esc-tok").text, posten.id)
    assert "&lt;b&gt;edge-esc&lt;/b&gt;" in block       # escaped
    assert "<b>edge-esc</b>" not in block               # NICHT roh ins DOM


def test_autoescape_personenname(client, session):
    """Auch der (Freitext-)Name wird escaped — die Begrüßung darf kein rohes HTML einschleusen."""
    _link(session, name="<i>EdgeName</i>", rolle=Rolle.TEILNEHMER, token="edge-name-tok")
    session.commit()
    seite = client.get("/?token=edge-name-tok").text
    assert "&lt;i&gt;EdgeName&lt;/i&gt;" in seite
    assert "<i>EdgeName</i>" not in seite


# --------------------------------------------------------------------------- #
# §19 — CSRF-Pragmatik: Session-Cookie ist SameSite=Lax
# --------------------------------------------------------------------------- #
def test_session_cookie_ist_samesite_lax(client, session):
    """Das Token-Cookie (merkt sich den Capability-Link) wird als `SameSite=Lax` gesetzt — der
    pragmatische CSRF-Schutz der zustandsändernden POSTs (§19)."""
    _link(session, name="EdgeCsrf", rolle=Rolle.TEILNEHMER, token="edge-csrf-tok")
    session.commit()

    r = client.get("/z/edge-csrf-tok", follow_redirects=False)
    assert r.status_code == 303
    set_cookie = r.headers.get("set-cookie", "").lower()
    assert "session=" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "httponly" in set_cookie        # zusätzlich: kein JS-Zugriff aufs Token-Cookie
