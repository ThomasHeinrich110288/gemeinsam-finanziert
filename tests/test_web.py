"""Web-Tests der Routen & Templates (`gemeinsam_finanziert`).

Kern: **Bereitschaft setzen → eigener Anteil in Phase B
sichtbar; nur eigener Anteil + geschütztes Aggregat (I-S4).** Dazu:
- die Teilnehmer-Seite rendert server-gerendert (ohne JS lauffähig, `<form method=post>`);
- Bereitschaft setzen persistiert und fließt in Anteil + Aggregat;
- in Phase B sieht die Person **nur** die eigene Zahl — **keine** fremden Anteile/Namen (I-S4);
- das Aggregat ist erst ab der Schwelle (4) sichtbar, sonst Wartetext (I-S5/§9);
- `K` setzen nur durch Verantwortliche:n/Oberadmin (I-S6, serverseitig → 403);
- Oberadmin-Aktionen (Posten anlegen, Link minten) nur für den Oberadmin-Link.

Eigene DB via `GF_DB` (vor dem Import gesetzt, wie im Smoke-Test); jeder Test nutzt **eindeutige**
Tokens (`web-…`), ist also robust gegen den geteilten pytest-Prozess und `pytest-randomly`."""


import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import Posten, Projekt, Rolle, Zugang  # noqa: E402


def _frische_verbindung():
    """Stale Pool-Verbindungen fallen lassen (s. Modul-Kopf) + Tabellen idempotent sichern."""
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
    """Get-or-create eines benannten Links — idempotent gegen geteilten Prozess + Re-Runs.

    Markiert das Ankommen als **abgeschlossen** (`onboarding_fertig=True`). Diese Tests prüfen
    die Posten-Seite (`/`), nicht das Ankommens-Tor — ohne das Flag würde `/` auf `/ankommen`
    umleiten. Das Tor selbst prüft `test_ankommen.py` (mit frischen, noch nicht
    angekommenen Links)."""
    zug = session.get(Zugang, token)
    if zug is None:
        zug = Z.link_anlegen(session, name=name, rolle=rolle, token=token)
    zug.onboarding_fertig = True
    session.add(zug)
    return zug


def _projekt(session):
    """Genau ein Projekt sichern (Defaults: Schwelle 4, Rundung 5 € — §5/§9)."""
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
    """Den `<section>`-Block GENAU dieses Postens ausschneiden — die Seite listet alle Posten der
    geteilten Test-DB; per-Posten-Aussagen müssen auf den eigenen Block scoped sein."""
    anker = f'id="posten-{posten_id}"'
    start = html.index(anker)
    ende = html.index("</section>", start)
    return html[start:ende]


def _setze_bereitschaft(client, token: str, posten_id: int, euro: int):
    """Bereitschaft über die Route setzen (Teilnehmer-Pfad, ?token= wie ein Direktlink)."""
    r = client.post(
        f"/bereitschaft?token={token}",
        data={"posten_id": str(posten_id), "betrag": str(euro)},
        follow_redirects=False,
    )
    assert r.status_code == 303  # ohne JS: Redirect zurück auf die Seite
    return r


# --------------------------------------------------------------------------- #
# Hauptgate — Bereitschaft setzen → eigener Anteil in Phase B (I-S4)
# --------------------------------------------------------------------------- #
def test_bereitschaft_setzen_dann_eigener_anteil_und_geschuetztes_aggregat(client, session):
    _projekt(session)
    posten = _posten(session, "Verpflegung web-1")

    # Oberadmin — darf K setzen (Rollen-Vererbung).
    _link(session, name="Toni", rolle=Rolle.OBERADMIN, token="web-ober")
    for name, tok in [("Anna", "web-anna"), ("Bob", "web-bob"),
                      ("Cleo", "web-cleo"), ("Dora", "web-dora")]:
        _link(session, name=name, rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()

    # Vier verschiedene Bereitschaften → distinkte Anteile (B=400 €).
    _setze_bereitschaft(client, "web-anna", posten.id, 200)
    _setze_bereitschaft(client, "web-bob", posten.id, 100)
    _setze_bereitschaft(client, "web-cleo", posten.id, 50)
    _setze_bereitschaft(client, "web-dora", posten.id, 50)

    # Verantwortlichen-Aktion: Oberadmin setzt K = 200 € (Phase A → B).
    r = client.post(
        f"/posten/{posten.id}/ziel?token=web-ober",
        data={"betrag": "200"},
        follow_redirects=False,
    )
    assert r.status_code == 303

    # Anna ruft ihre Seite auf: eigener Anteil 100 €, Aggregat 400 € sichtbar (im Posten-Block).
    seite = client.get("/?token=web-anna").text
    block = _block(seite, posten.id)
    assert "Dein Beitrag" in block
    assert "100 €" in block                        # Annas eigener Anteil (K·200/400 → 5-€-gerundet)
    assert "Bisher gemeinsam zugesagt: <strong>400 €</strong>" in block  # geschütztes Aggregat
    assert "Der Betrag steht fest: <strong>200 €</strong>" in block      # K (öffentlich, kein Einzelbetrag)
    assert "Hallo Anna" in seite                   # eigener Name (steckt im Link, §8)

    # I-S4: KEINE fremden Anteile, KEINE fremden Namen — auf der ganzen Seite.
    assert "50 €" not in seite                     # Bobs Anteil bliebe verborgen
    assert "25 €" not in seite                     # Cleos/Doras Anteil bliebe verborgen
    for fremd in ("Bob", "Cleo", "Dora"):
        assert fremd not in seite
    assert block.count("Dein Beitrag") == 1           # genau der eigene Anteil, einmal


# --------------------------------------------------------------------------- #
# Kleingruppen-Schutz — unter der Schwelle nur Wartetext (I-S5/§9)
# --------------------------------------------------------------------------- #
def test_aggregat_unter_schwelle_zeigt_wartetext(client, session):
    from gemeinsam_finanziert.aggregat import WARTETEXT

    _projekt(session)
    posten = _posten(session, "Materialkasse web-2")
    for name, tok in [("Ida", "web2-ida"), ("Jon", "web2-jon")]:
        _link(session, name=name, rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()

    _setze_bereitschaft(client, "web2-ida", posten.id, 30)
    _setze_bereitschaft(client, "web2-jon", posten.id, 30)

    block = _block(client.get("/?token=web2-ida").text, posten.id)
    assert WARTETEXT in block          # 2 < 4 Beitragende → Wartetext statt Summe (§9)
    assert "Bisher gemeinsam zugesagt" not in block


# --------------------------------------------------------------------------- #
# Progressive Enhancement — ohne JS lauffähig (Formulare, numerische Tastatur, §17)
# --------------------------------------------------------------------------- #
def test_seite_ist_ohne_js_bedienbar(client, session):
    _projekt(session)
    posten = _posten(session, "Tickets web-3")
    _link(session, name="Kim", rolle=Rolle.TEILNEHMER, token="web3-kim")
    session.commit()

    seite = client.get("/?token=web3-kim").text
    assert '<form class="feld" method="post" action="/bereitschaft"' in seite  # echtes POST-Formular
    assert 'inputmode="decimal"' in seite          # numerische Tastatur am Handy (§17)
    assert '<label class="feld__label"' in seite    # beschriftetes Feld (§17/WCAG)


# --------------------------------------------------------------------------- #
# I-S6 — K setzen nur durch Verantwortliche:n oder Oberadmin (serverseitig, §19)
# --------------------------------------------------------------------------- #
def test_K_setzen_nur_verantwortlich_oder_oberadmin(client, session):
    _projekt(session)
    posten = _posten(session, "Posten web-4")
    teil = _link(session, name="Lia", rolle=Rolle.TEILNEHMER, token="web4-teil")
    verant = _link(session, name="Mara", rolle=Rolle.TEILNEHMER, token="web4-verant")
    session.commit()
    Z.verantwortung_zuweisen(session, posten=posten, zugang=verant)
    session.commit()

    # Reine:r Teilnehmer:in → 403, K bleibt None (Phase A).
    r = client.post(f"/posten/{posten.id}/ziel?token=web4-teil",
                    data={"betrag": "120"}, follow_redirects=False)
    assert r.status_code == 403
    session.refresh(posten)
    assert posten.betrag_cent is None

    # Verantwortliche:r → 303, K gesetzt (Phase B).
    r = client.post(f"/posten/{posten.id}/ziel?token=web4-verant",
                    data={"betrag": "120"}, follow_redirects=False)
    assert r.status_code == 303
    session.refresh(posten)
    assert posten.betrag_cent == 12000

    # Leeres Feld → zurück nach Phase A (§4b/§21).
    r = client.post(f"/posten/{posten.id}/ziel?token=web4-verant",
                    data={"betrag": ""}, follow_redirects=False)
    assert r.status_code == 303
    session.refresh(posten)
    assert posten.betrag_cent is None


# --------------------------------------------------------------------------- #
# Oberadmin-Aktionen — Posten anlegen + Link minten (§8); nur Oberadmin
# --------------------------------------------------------------------------- #
def test_admin_nur_fuer_oberadmin(client, session):
    _link(session, name="Nora", rolle=Rolle.TEILNEHMER, token="web5-teil")
    _link(session, name="Chef", rolle=Rolle.OBERADMIN, token="web5-ober")
    session.commit()

    assert client.get("/admin?token=web5-teil").status_code == 403
    assert client.get("/admin?token=web5-ober").status_code == 200


def test_oberadmin_legt_posten_an_und_mintet_link(client, session):
    from sqlmodel import select

    _link(session, name="Chef2", rolle=Rolle.OBERADMIN, token="web6-ober")
    session.commit()

    # Posten anlegen (Phase A).
    r = client.post("/admin/posten?token=web6-ober",
                    data={"titel": "Neuer Posten web-6"}, follow_redirects=False)
    assert r.status_code == 303
    angelegt = session.exec(select(Posten).where(Posten.titel == "Neuer Posten web-6")).first()
    assert angelegt is not None
    assert angelegt.betrag_cent is None

    # Benannten Teilnehmer-Link minten → fertiger Link zum Weiterschicken angezeigt.
    r = client.post("/admin/link?token=web6-ober",
                    data={"name": "Eva", "rolle": "teilnehmer", "posten_id": ""})
    assert r.status_code == 200
    assert "Link für Eva erstellt" in r.text
    # Persönlicher Link: Name (lesbar) + Token im Pfad (§8) — keine alte /z/-Kurzform mehr.
    assert "/persoenlicherlink/Eva/" in r.text


def test_kein_token_kein_zugang(client, session):
    _projekt(session)
    _link(session, name="Test", rolle=Rolle.OBERADMIN, token="web-configured")
    session.commit()
    seite = client.get("/")
    assert "Kein gültiger Zugang" in seite.text


def test_persoenlicher_link_meldet_an(client, session):
    """`/persoenlicherlink/{name}/{token}` setzt das Cookie und führt eingeloggt auf die Seite."""
    _link(session, name="Maria", rolle=Rolle.TEILNEHMER, token="web-maria")
    session.commit()

    r = client.get("/persoenlicherlink/Maria/web-maria", follow_redirects=False)
    assert r.status_code == 303
    # Cookie gesetzt → Folge-Request ist eingeloggt (kein „kein Zugang").
    folge = client.get("/")
    assert "Kein gültiger Zugang" not in folge.text


def test_persoenlicher_link_name_ist_nur_schmuck(client, session):
    """Der Name-Teil im Pfad wird ignoriert — aufgelöst wird nur der Token (ein Token = eine Person)."""
    _link(session, name="Maria", rolle=Rolle.TEILNEHMER, token="web-maria2")
    session.commit()

    # Falscher Name, richtiger Token ⇒ trotzdem eingeloggt.
    r = client.get("/persoenlicherlink/Egal/web-maria2", follow_redirects=False)
    assert r.status_code == 303
    # Unbekannter Token ⇒ kein Zugang (404), egal welcher Name.
    r2 = client.get("/persoenlicherlink/Maria/gibtsnicht", follow_redirects=False)
    assert r2.status_code == 404


def test_z_alias_bleibt_gueltig(client, session):
    """Der Kurz-Alias `/z/{token}` (Seed/Altlinks) wirkt identisch zum persönlichen Link."""
    _link(session, name="Alt", rolle=Rolle.TEILNEHMER, token="web-alt")
    session.commit()

    r = client.get("/z/web-alt", follow_redirects=False)
    assert r.status_code == 303


# --------------------------------------------------------------------------- #
# Kopf-Zusammenfassung (Gesamtbereitschaft + fester Beitrag) statt Regler (Legacy §6/§10)
# --------------------------------------------------------------------------- #
def _kopf(html: str) -> str:
    """Die Kopf-Zusammenfassungs-`<section>` ausschneiden (oben unter „Hallo {Name}")."""
    start = html.index('class="karte zusammenfassung"')
    return html[start:html.index("</section>", start)]


def _reset_bereitschaften(session, *tokens):
    """Alle Bereitschaft-Zeilen der Tokens löschen → saubere Ausgangslage trotz **persistenter**
    Test-DB. Die Kopf-Zusammenfassung summiert über ALLE Posten einer Person, also dürfen keine
    Zeilen aus früheren Läufen (andere Posten-ids) mitzählen (anders als die per-Posten-Tests)."""
    from sqlmodel import select

    from gemeinsam_finanziert.models import Bereitschaft

    for t in tokens:
        for z in session.exec(select(Bereitschaft).where(Bereitschaft.token == t)).all():
            session.delete(z)
    session.commit()


def _setze_buergschaft(client, token: str, posten_id: int, euro: int):
    """Bürgschaft über die Route setzen (nur Phase B wirksam, §7)."""
    return client.post(
        f"/buergschaft?token={token}",
        data={"posten_id": str(posten_id), "betrag": str(euro)},
        follow_redirects=False,
    )


def _setze_K(client, token: str, posten_id: int, euro: int):
    """Ziel K eines Postens setzen (Phase A → B) — als Oberadmin/Verantwortliche:r (I-S6)."""
    r = client.post(
        f"/posten/{posten_id}/ziel?token={token}",
        data={"betrag": str(euro)},
        follow_redirects=False,
    )
    assert r.status_code == 303
    return r


def test_gesamtbereitschaft_erst_ab_zweitem_posten(client, session):
    """„Deine Bereitschaft insgesamt" erscheint erst, wenn auf **≥2 Posten** eine
    Bereitschaft > 0 steht — und summiert die eigenen Posten-Beträge (hier ohne Bürgschaft)."""
    _projekt(session)
    p1 = _posten(session, "Posten ns3a-1")
    p2 = _posten(session, "Posten ns3a-2")
    _link(session, name="Uli", rolle=Rolle.TEILNEHMER, token="web-ns3a-uli")
    session.commit()
    _reset_bereitschaften(session, "web-ns3a-uli")

    # Nur ein Posten mit Bereitschaft → noch keine Kopf-Zusammenfassung.
    _setze_bereitschaft(client, "web-ns3a-uli", p1.id, 30)
    seite = client.get("/?token=web-ns3a-uli").text
    assert 'class="karte zusammenfassung"' not in seite
    assert "Deine Bereitschaft insgesamt" not in seite

    # Zweiter Posten mit Bereitschaft → Zeile erscheint, Summe 30 + 20 = 50 €.
    _setze_bereitschaft(client, "web-ns3a-uli", p2.id, 20)
    kopf = _kopf(client.get("/?token=web-ns3a-uli").text)
    assert "Deine Bereitschaft insgesamt" in kopf
    assert "50 €" in kopf


def test_gesamtbereitschaft_zaehlt_buergschaft_mit(client, session):
    """Die Gesamtbereitschaft enthält auch die eigene hinterlegte **Bürgschaft**
    (Obergrenze über alles). Phase-B-Posten unterdeckt → nur Gesamtbereitschaft, kein fester Beitrag."""
    _projekt(session)
    p1 = _posten(session, "Posten ns3b-1")
    p2 = _posten(session, "Posten ns3b-2")
    _link(session, name="Obi", rolle=Rolle.OBERADMIN, token="web-ns3b-ober")
    _link(session, name="Uta", rolle=Rolle.TEILNEHMER, token="web-ns3b-uta")
    session.commit()
    _reset_bereitschaften(session, "web-ns3b-uta")

    _setze_bereitschaft(client, "web-ns3b-uta", p1.id, 40)
    _setze_bereitschaft(client, "web-ns3b-uta", p2.id, 10)
    # p1 in Phase B bringen (K hoch ⇒ unterdeckt), dann Bürgschaft hinterlegen (nur Phase B, §7).
    _setze_K(client, "web-ns3b-ober", p1.id, 200)
    _setze_buergschaft(client, "web-ns3b-uta", p1.id, 30)

    kopf = _kopf(client.get("/?token=web-ns3b-uta").text)
    assert "Deine Bereitschaft insgesamt" in kopf
    assert "80 €" in kopf                                  # 40 + 10 + 30 (Bürgschaft)
    # Unterdeckter Phase-B-Topf ⇒ KEIN fester Beitrag (zählt nicht).
    assert "ergeben einen Beitrag von" not in kopf


def test_fester_beitrag_nur_ueber_gedeckte_toepfe(client, session):
    """Der feste Beitrag summiert die eigenen Anteile **nur** über gefüllte Töpfe
    (K gesetzt und Zusagen ≥ K). Ein unterdeckter Phase-B-Topf zählt **nicht**."""
    _projekt(session)
    p1 = _posten(session, "Posten ns3c-1")   # wird gedeckt (B ≥ K)
    p2 = _posten(session, "Posten ns3c-2")   # bleibt unterdeckt (B < K)
    _link(session, name="Obo", rolle=Rolle.OBERADMIN, token="web-ns3c-ober")
    _link(session, name="Udo", rolle=Rolle.TEILNEHMER, token="web-ns3c-udo")
    session.commit()
    _reset_bereitschaften(session, "web-ns3c-udo")

    _setze_bereitschaft(client, "web-ns3c-udo", p1.id, 100)
    _setze_bereitschaft(client, "web-ns3c-udo", p2.id, 50)

    # p2 zuerst in Phase B (unterdeckt: B=50 < K=200) → noch KEIN fester Beitrag.
    _setze_K(client, "web-ns3c-ober", p2.id, 200)
    seite = client.get("/?token=web-ns3c-udo").text
    assert "ergeben einen Beitrag von" not in seite

    # p1 in Phase B mit K=100 (gedeckt: B=100 ≥ K) → fester Beitrag = 100 € (nur aus p1, NICHT 150).
    _setze_K(client, "web-ns3c-ober", p1.id, 100)
    kopf = _kopf(client.get("/?token=web-ns3c-udo").text)
    start = kopf.index("ergeben einen Beitrag von")
    zeile = kopf[start:kopf.index("</p>", start)]
    assert "100 €" in zeile
    assert "150 €" not in zeile                            # der unterdeckte p2 (50 €) zählt nicht
    assert "den du einbringst :)" in zeile                 # bewusst freundlicher Wortlaut


def test_regler_sektion_weg_und_route_404(client, session):
    """Keine Regler-Sektion auf der Teilnehmer-Seite, `/regler` ist 404 (§6: Regler nur intern)."""
    _projekt(session)
    _posten(session, "Posten ns3d-1")
    _link(session, name="Vio", rolle=Rolle.TEILNEHMER, token="web-ns3d-vio")
    session.commit()

    seite = client.get("/?token=web-ns3d-vio").text
    assert "Deine Gesamt-Obergrenze" not in seite
    assert 'action="/regler"' not in seite
    assert client.post("/regler?token=web-ns3d-vio", data={"betrag": "50"}).status_code == 404


# --------------------------------------------------------------------------- #
# Wortlaut-Konsistenz + Verwaltungs-Details + Ränder
# --------------------------------------------------------------------------- #
def test_wortlaut_bereitschaft_vs_beitrag_konsistent(client, session):
    """„Bereitschaft" ist das **Eingabe**-Label (Obergrenze, was du gibst), „Du
    zahlst" die Phase-B-Anzeige des **berechneten** Betrags (Beitrag). Die Begriffe bleiben
    durchgängig getrennt — das Eingabefeld heißt nie „Beitrag"."""
    _projekt(session)
    posten = _posten(session, "Posten ns5wort")
    _link(session, name="Ober ns5w", rolle=Rolle.OBERADMIN, token="web-ns5w-ober")
    _link(session, name="Tom ns5w", rolle=Rolle.TEILNEHMER, token="web-ns5w-tom")
    session.commit()

    _setze_bereitschaft(client, "web-ns5w-tom", posten.id, 60)
    _setze_K(client, "web-ns5w-ober", posten.id, 60)  # Phase B, gedeckt

    block = _block(client.get("/?token=web-ns5w-tom").text, posten.id)
    assert "Deine Bereitschaft (€)" in block   # Eingabe-Label = Obergrenze
    assert "Dein Beitrag" in block                # berechneter, real fälliger Beitrag
    assert "Deine Beitrag" not in block        # das Eingabefeld heißt NICHT „Beitrag"


def test_neuer_link_als_kopierfeld_nicht_code(client, session):
    """Der frisch gemintete Link erscheint **handy-freundlich** als read-only-Textfeld
    (markiert sich onfocus selbst, `data-kopierlink`) statt als `<code>`-Block."""
    _link(session, name="ChefA2", rolle=Rolle.OBERADMIN, token="web-ns5a2-ober")
    session.commit()

    r = client.post("/admin/link?token=web-ns5a2-ober",
                    data={"name": "Mara A2", "rolle": "teilnehmer", "posten_id": ""})
    assert r.status_code == 200
    assert "data-kopierlink" in r.text                 # read-only Kopierfeld
    assert 'onfocus="this.select()"' in r.text         # markiert sich beim Antippen
    assert "/persoenlicherlink/Mara-A2/" in r.text     # der Link steckt im value
    assert "<code>" not in r.text                      # kein <code>-Block mehr


def test_admin_zeigt_postenverantwortliche_namen(client, session):
    """Die Posten-Liste auf `/admin` nennt pro Posten den/die **Verantwortliche:n**
    (Name über `verantwortlich_token` → `Zugang.name`). Verwaltungssicht des Oberadmins — ein
    nicht zugewiesener Posten zeigt **keinen** Namen (kein Aggregat-Leck, §9)."""
    _projekt(session)
    mit = _posten(session, "Verpflegung ns5a3")
    _posten(session, "Material ns5a3-frei")           # bleibt ohne Verantwortliche:n
    _link(session, name="Chef ns5a3", rolle=Rolle.OBERADMIN, token="web-ns5a3-ober")
    verant = _link(session, name="Vera ns5a3", rolle=Rolle.TEILNEHMER, token="web-ns5a3-vera")
    session.commit()
    Z.verantwortung_zuweisen(session, posten=mit, zugang=verant)
    session.commit()

    seite = client.get("/admin?token=web-ns5a3-ober").text
    li_mit = seite[seite.index("Verpflegung ns5a3"):seite.index("</li>", seite.index("Verpflegung ns5a3"))]
    assert "Postenverantwortliche:r Vera ns5a3" in li_mit
    li_frei = seite[seite.index("Material ns5a3-frei"):seite.index("</li>", seite.index("Material ns5a3-frei"))]
    assert "Postenverantwortliche:r" not in li_frei   # ohne Zuweisung kein Name


def test_kein_abmelden_link_mehr(client, session):
    """Der Kopf-Link „abmelden" ist von Teilnehmer- UND Admin-Seite entfernt (Links statt Konten)."""
    _projekt(session)
    _posten(session, "Posten ns5ab")
    _link(session, name="Ben ns5ab", rolle=Rolle.OBERADMIN, token="web-ns5ab-ober")
    session.commit()

    assert "abmelden" not in client.get("/?token=web-ns5ab-ober").text       # Teilnehmer-Kopf
    assert "abmelden" not in client.get("/admin?token=web-ns5ab-ober").text   # Admin-Kopf


def test_kein_zugang_zeigt_kontakt(client, session):
    """„Kein Zugang" zeigt den Projekt-Kontakt (frag {Kontakt}), wenn gepflegt.

    Braucht einen bestehenden Oberadmin: solange keiner existiert, leitet `/` ohne Token
    auf den Einrichtungs-Wizard statt auf die „Kein Zugang"-Seite."""
    _link(session, name="Ober kz", rolle=Rolle.OBERADMIN, token="web-keinzugang-ober")
    projekt = _projekt(session)
    projekt.kontakt = "Anna Ansprech kz"
    session.add(projekt)
    session.commit()

    seite = client.get("/").text          # ohne Token ⇒ kein Zugang
    assert "Kein gültiger Zugang" in seite
    assert "Frag Anna Ansprech kz" in seite


# --------------------------------------------------------------------------- #
# „Gespeichert ✓"-Rückmeldung + Eingabe hinter <details> (Feedback nach dem Speichern)
# --------------------------------------------------------------------------- #
def test_speichern_bestaetigung_htmx(client, session):
    """Mit JS (HTMX-Teil-Swap): die Antwort trägt die „Gespeichert ✓"-Rückmeldung und das
    Eingabefeld steckt hinter dem nativen <details>-Aufklapp-Knopf."""
    _projekt(session)
    posten = _posten(session, "Verpflegung save-htmx")
    _link(session, name="Ed", rolle=Rolle.TEILNEHMER, token="save-ed")
    session.commit()

    r = client.post(
        f"/bereitschaft?token=save-ed",
        data={"posten_id": str(posten.id), "betrag": "40"},
        headers={"HX-Request": "true"},
        follow_redirects=False,
    )
    assert r.status_code == 200                       # Teil-Swap, kein Redirect
    assert "Gespeichert" in r.text                    # sichtbare Bestätigung
    assert "<details" in r.text                       # Feld jetzt hinter dem Aufklappen
    assert 'name="betrag"' in r.text                  # Feld weiterhin vorhanden (ohne JS bedienbar)


def test_speichern_bestaetigung_ohne_js(client, session):
    """Ohne JS (Form-POST → 303 → Übersicht): die Bestätigung erscheint nach dem Redirect am
    richtigen Posten (über die einmalige Session-Flash). Das Redirect-Ziel bleibt `/`."""
    _projekt(session)
    posten = _posten(session, "Verpflegung save-nojs")
    _link(session, name="Fee", rolle=Rolle.TEILNEHMER, token="save-fee")
    session.commit()

    r = client.post(
        f"/bereitschaft?token=save-fee",
        data={"posten_id": str(posten.id), "betrag": "40"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/"               # Ziel unverändert (nur Flash gesetzt)

    block = _block(client.get("/?token=save-fee").text, posten.id)
    assert "Gespeichert" in block                     # Bestätigung am eigenen Posten
    assert "Deine Bereitschaft:" in block             # zugeklappte summary zeigt den Stand …
    assert "ändern" in block and "40" in block        # … mit Wert (nicht „eintragen")


def test_abgewiesene_eingabe_keine_bestaetigung(client, session):
    """Eine abgewiesene Eingabe (negativ, §19) speichert nichts → **keine** „Gespeichert"-Meldung."""
    _projekt(session)
    posten = _posten(session, "Verpflegung save-bad")
    _link(session, name="Gil", rolle=Rolle.TEILNEHMER, token="save-gil")
    session.commit()

    r = client.post(
        f"/bereitschaft?token=save-gil",
        data={"posten_id": str(posten.id), "betrag": "-5"},
        headers={"HX-Request": "true"},
        follow_redirects=False,
    )
    assert r.status_code == 200
    assert "Gespeichert" not in r.text


def test_eingabe_hinter_details_ohne_js_bedienbar(client, session):
    """Auf der normalen Seite steckt die Bereitschaft hinter <details>/<summary>, das Feld ist aber
    server-gerendert vorhanden (ohne JS aufklappbar + abschickbar) — kein toter Knopf."""
    _projekt(session)
    posten = _posten(session, "Verpflegung save-collapse")
    _link(session, name="Hed", rolle=Rolle.TEILNEHMER, token="save-hed")
    session.commit()

    block = _block(client.get("/?token=save-hed").text, posten.id)
    assert "<details" in block and "<summary" in block
    assert "Bereitschaft eintragen" in block          # leerer Stand → Einladungstext
    assert 'action="/bereitschaft"' in block          # echtes Formular dahinter


# --------------------------------------------------------------------------- #
# Feier-Anzeige (NS — Fülle sichtbar machen): voll gedeckt ⇒ Fanfare, ≥130 % ⇒ mehr Symbole
# --------------------------------------------------------------------------- #
def test_feier_symbole_bei_voller_deckung_und_fuelle(client, session):
    """NS-Feier: ein voll gedeckter Topf zeigt eine Fanfare 🎉; bei deutlicher Überdeckung
    (zugesagt ≥ 130 % des Ziels) mehr Symbole für die „Fülle". Beide Werte sind ohnehin sichtbar
    (Aggregat + öffentliches K) — kein neuer Personenbezug (I-S4). Vier Beitragende ⇒ Aggregat
    über der Schwelle (4) sichtbar."""
    _projekt(session)
    _link(session, name="Toni", rolle=Rolle.OBERADMIN, token="web-feier-ober")
    for name, tok in [("A", "web-feier-a"), ("B", "web-feier-b"),
                      ("C", "web-feier-c"), ("D", "web-feier-d")]:
        _link(session, name=name, rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()
    teiln = ["web-feier-a", "web-feier-b", "web-feier-c", "web-feier-d"]

    # Topf 1 — voll gedeckt, aber < 130 % (B=120 €, K=100 € → 120 %): nur die Fanfare.
    voll = _posten(session, "Voll web-feier")
    for tok in teiln:
        _setze_bereitschaft(client, tok, voll.id, 30)
    _setze_K(client, "web-feier-ober", voll.id, 100)
    block_voll = _block(client.get("/?token=web-feier-a").text, voll.id)
    assert "Geschafft — voll gedeckt!" in block_voll
    assert "🎉" in block_voll
    assert "Fülle" not in block_voll                    # noch keine Fülle-Stufe

    # Topf 2 — Fülle, ≥ 130 % (B=200 €, K=100 € → 200 %): mehr Symbole.
    fuelle = _posten(session, "Fuelle web-feier")
    for tok in teiln:
        _setze_bereitschaft(client, tok, fuelle.id, 50)
    _setze_K(client, "web-feier-ober", fuelle.id, 100)
    block_fuelle = _block(client.get("/?token=web-feier-a").text, fuelle.id)
    assert "Fülle" in block_fuelle
    assert "🥳" in block_fuelle                          # mehr als die einzelne Fanfare

    # Gegenprobe — unterdeckt (B=40 €, K=100 €): keine Feier, offene Lücke.
    offen = _posten(session, "Offen web-feier")
    for tok in teiln:
        _setze_bereitschaft(client, tok, offen.id, 10)
    _setze_K(client, "web-feier-ober", offen.id, 100)
    block_offen = _block(client.get("/?token=web-feier-a").text, offen.id)
    assert "🎉" not in block_offen                       # keine Feier (das (?)-Glossar nutzt „voll
    assert "Geschafft — voll gedeckt!" not in block_offen  # gedeckt" im Erklärtext — daher Emoji prüfen)
    assert "Es fehlen noch" in block_offen


# --------------------------------------------------------------------------- #
# Offene Posten als Beitrags-Spanne im Kopf
# --------------------------------------------------------------------------- #
def test_offene_posten_spanne_im_kopf(client, session):
    """Der Kopf weist Posten, die noch **nicht** in den festen Beitrag einfließen (Phase A oder
    Phase B noch unterdeckt), als **Spanne** aus: min = fester Beitrag (kein weiterer Posten
    schließt), max = + Σ eigener Bereitschaft auf den offenen Posten (alle voll gedeckt ⇒ je Posten
    höchstens die eigene Bereitschaft, §5/I-S1)."""
    _projekt(session)
    _link(session, name="Toni", rolle=Rolle.OBERADMIN, token="web-span-ober")
    for name, tok in [("A", "web-span-a"), ("B", "web-span-b"),
                      ("C", "web-span-c"), ("D", "web-span-d")]:
        _link(session, name=name, rolle=Rolle.TEILNEHMER, token=tok)
    session.commit()
    _reset_bereitschaften(session, "web-span-a", "web-span-b", "web-span-c", "web-span-d")

    # Posten 1 — überdeckt (B=200 € > K=100 €): web-span-a zahlt fair 25 € (50·100/200) → fester Beitrag.
    gedeckt = _posten(session, "Gedeckt web-span")
    for tok in ["web-span-a", "web-span-b", "web-span-c", "web-span-d"]:
        _setze_bereitschaft(client, tok, gedeckt.id, 50)
    _setze_K(client, "web-span-ober", gedeckt.id, 100)

    # Posten 2 — Phase A (offen, noch kein Betrag): web-span-a Bereitschaft 40 €.
    offen_a = _posten(session, "Offen-A web-span")
    _setze_bereitschaft(client, "web-span-a", offen_a.id, 40)

    # Posten 3 — Phase B, unterdeckt (K=300 € > Zusagen): web-span-a Bereitschaft 30 €.
    offen_b = _posten(session, "Offen-B web-span")
    _setze_bereitschaft(client, "web-span-a", offen_b.id, 30)
    _setze_K(client, "web-span-ober", offen_b.id, 300)

    kopf = _kopf(client.get("/?token=web-span-a").text)
    # Fester Beitrag = 25 € (nur der gedeckte Posten).
    assert "ergeben einen Beitrag von" in kopf and "25 €" in kopf
    # Zwei offene Posten, Spanne 25 € … 95 € (fester 25 + 40 + 30).
    assert "2 Posten sind noch offen" in kopf
    assert "zwischen" in kopf
    assert "95 €" in kopf                                # max = 25 + 40 + 30
    assert 'data-hilfe-titel="Warum eine Spanne?"' in kopf  # (?)-Erklärung daneben


def test_offene_posten_spanne_nur_mit_aktivem_kopf(client, session):
    """Die Spanne ist eine Verfeinerung des Kopfes, **kein** eigener Auslöser: ein einzelner frischer
    Phase-A-Posten zeigt **keinen** Kopf (bewusste Zurückhaltung) — also auch keine Spanne."""
    _projekt(session)
    p1 = _posten(session, "Solo web-span2")
    _link(session, name="Eli", rolle=Rolle.TEILNEHMER, token="web-span2-eli")
    session.commit()
    _reset_bereitschaften(session, "web-span2-eli")

    _setze_bereitschaft(client, "web-span2-eli", p1.id, 30)  # nur 1 Posten, nichts gedeckt
    seite = client.get("/?token=web-span2-eli").text
    assert 'class="karte zusammenfassung"' not in seite      # Kopf bleibt leer
    assert "noch offen" not in seite
