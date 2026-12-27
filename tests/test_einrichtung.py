"""Web-Tests des Einrichtungs-Wizards (`/einrichten`, Legacy §8/§19).

Kern: der Wizard läuft **nur auf einer frischen Instanz** (kein Oberadmin) und sperrt sich
danach dauerhaft — sonst würde er jedem Besucher einen Admin-Zugang schenken (§19). Dazu:
- frische Instanz: `/` leitet in die Einrichtung, `/einrichten` zeigt das Formular;
- der Abschluss legt genau ein Projekt + einen Oberadmin an, zeigt den persönlichen Link
  einmalig und meldet den Browser direkt an (Session-Cookie → `/admin` ist offen);
- Eingaben werden serverseitig geklemmt (Rundung ∈ {1, 5}, Schwelle ∈ [1, 99], Längen-Limits);
- unvollständige Eingaben: 400 mit **erhaltenen** Feldern, nichts angelegt;
- sobald ein Oberadmin existiert: 403 für GET **und** POST (auch manipulierte Requests legen
  nichts mehr an), `/` leitet nicht mehr in die Einrichtung.

Anders als die übrigen Web-Tests (geteilte Test-DB, eindeutige Tokens) brauchen diese hier
**globale Abwesenheit** (kein Oberadmin in der ganzen DB) — das verträgt sich nicht mit dem
geteilten pytest-Prozess. Darum bekommt jeder Test eine **eigene frische Engine** auf einer
tmp-DB (Fixture `frisch`): `db._engine` wird per monkeypatch getauscht (Routen und
`db.session()` lesen die Engine bei jedem Aufruf neu) und nach dem Test zurückgestellt."""


# Gleiche geteilte Test-DB wie die übrigen Module — nur als Default für den App-Import;
# die Tests selbst laufen auf der je-Test-Engine der Fixture `frisch`.

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import create_engine, select  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert import zugang as Z  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import Projekt, Rolle, Zugang  # noqa: E402


@pytest.fixture
def frisch(tmp_path, monkeypatch):
    """Ein Client auf einer **frischen, leeren Instanz**: eigene Engine auf einer tmp-DB,
    `db._engine` für die Dauer des Tests getauscht (monkeypatch stellt zurück)."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'einrichtung.db'}",
        connect_args={"check_same_thread": False},
    )
    monkeypatch.setattr(db, "_engine", engine)
    db.init_db()
    yield TestClient(app)
    engine.dispose()


def _einrichten(client, **felder):
    """POST auf den Wizard mit sinnvollen Defaults; einzelne Felder überschreibbar."""
    daten = {
        "titel": "Gemeinschaftsgarten",
        "name": "Maria",
        "beschreibung": "Ein gemeinsames Vorhaben.",
        "kontakt": "Maria (Gruppenchat)",
        "rundung": "5",
        "schwelle": "4",
    }
    daten.update(felder)
    return client.post("/einrichten", data=daten)


def _projekt_und_zugaenge(session):
    projekte = session.exec(select(Projekt)).all()
    zugaenge = session.exec(select(Zugang)).all()
    return projekte, zugaenge


# --------------------------------------------------------------------------- #
# Frische Instanz: Tor offen
# --------------------------------------------------------------------------- #
def test_frische_instanz_leitet_zur_einrichtung(frisch):
    antwort = frisch.get("/", follow_redirects=False)
    assert antwort.status_code == 303
    assert antwort.headers["location"] == "/einrichten"


def test_einrichten_zeigt_formular(frisch):
    antwort = frisch.get("/einrichten")
    assert antwort.status_code == 200
    for feld in ("titel", "name", "kontakt", "rundung", "schwelle"):
        assert f'name="{feld}"' in antwort.text


# --------------------------------------------------------------------------- #
# Abschluss: genau ein Projekt + ein Oberadmin, Link gezeigt, direkt angemeldet
# --------------------------------------------------------------------------- #
def test_abschluss_legt_projekt_und_oberadmin_an(frisch):
    antwort = _einrichten(frisch)
    assert antwort.status_code == 200
    with db.session() as s:
        projekte, zugaenge = _projekt_und_zugaenge(s)
        assert len(projekte) == 1 and projekte[0].titel == "Gemeinschaftsgarten"
        assert projekte[0].kontakt == "Maria (Gruppenchat)"
        assert len(zugaenge) == 1
        ober = zugaenge[0]
        assert ober.rolle == Rolle.OBERADMIN.value
        assert ober.name == "Maria"
        assert ober.onboarding_fertig is True  # wer einrichtet, muss nicht mehr „ankommen"
        # Der persönliche Link steht einmalig im HTML — der einzige Zugang (§8).
        assert Z.link_pfad(ober) in antwort.text
    # Der teilbare öffentliche Überblick steht gleich mit dabei (GF4-Durchklick-Befund).
    assert "/uebersicht" in antwort.text
    # Direkt angemeldet: das Session-Cookie trägt den Token → Verwaltung ist offen.
    assert frisch.get("/admin").status_code == 200


@pytest.mark.parametrize(
    ("rundung", "erwartet"),
    [("7", 5), ("abc", 5), ("1", 1), ("5", 5)],
)
def test_rundung_wird_geklemmt(frisch, rundung, erwartet):
    _einrichten(frisch, rundung=rundung)
    with db.session() as s:
        (projekt,) = s.exec(select(Projekt)).all()
        assert projekt.rundung_euro == erwartet  # ∈ {1, 5} (§5)


@pytest.mark.parametrize(
    ("schwelle", "erwartet"),
    [("0", 1), ("-3", 1), ("150", 99), ("abc", 4), ("4", 4)],
)
def test_schwelle_wird_geklemmt(frisch, schwelle, erwartet):
    _einrichten(frisch, schwelle=schwelle)
    with db.session() as s:
        (projekt,) = s.exec(select(Projekt)).all()
        assert projekt.kleingruppen_schwelle == erwartet  # ∈ [1, 99] (§9)


def test_laengen_limits(frisch):
    _einrichten(
        frisch,
        titel="T" * 500,
        name="N" * 500,
        beschreibung="B" * 5000,
        kontakt="K" * 500,
    )
    with db.session() as s:
        (projekt,) = s.exec(select(Projekt)).all()
        (ober,) = s.exec(select(Zugang)).all()
        assert len(projekt.titel) == 120
        assert len(ober.name) == 120
        assert len(projekt.beschreibung) == 3000
        assert len(projekt.kontakt) == 300


# --------------------------------------------------------------------------- #
# Unvollständige Eingaben: 400, Felder erhalten, nichts angelegt
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("fehlend", ["titel", "name"])
def test_ohne_pflichtfeld_400_und_nichts_angelegt(frisch, fehlend):
    antwort = _einrichten(frisch, **{fehlend: "   "})  # nur Whitespace = leer (strip)
    assert antwort.status_code == 400
    # Die übrigen Eingaben bleiben im Formular erhalten (kein Neutippen).
    erhalten = "Gemeinschaftsgarten" if fehlend == "name" else "Maria"
    assert erhalten in antwort.text
    with db.session() as s:
        projekte, zugaenge = _projekt_und_zugaenge(s)
        assert projekte == [] and zugaenge == []
    # Das Tor ist weiter offen: der nächste Versuch darf abschließen.
    assert frisch.get("/einrichten").status_code == 200


# --------------------------------------------------------------------------- #
# Sperre: sobald ein Oberadmin existiert, ist der Wizard dauerhaft zu (§19)
# --------------------------------------------------------------------------- #
def test_wizard_gesperrt_sobald_oberadmin_existiert(frisch):
    assert _einrichten(frisch).status_code == 200
    fremd = TestClient(app)  # neuer Besucher, kein Cookie
    antwort = fremd.get("/einrichten")
    assert antwort.status_code == 403
    # Der 403 erklärt sich (GF4-Durchklick-Befund): „schon eingerichtet" statt nur
    # des generischen „öffne deinen Einladungslink"-Texts.
    assert "schon eingerichtet" in antwort.text
    # Auch ein manipulierter POST (gültige Felder) legt nichts mehr an.
    antwort = fremd.post(
        "/einrichten", data={"titel": "Kaperversuch", "name": "Eindringling"}
    )
    assert antwort.status_code == 403
    with db.session() as s:
        projekte, zugaenge = _projekt_und_zugaenge(s)
        assert len(zugaenge) == 1 and zugaenge[0].name == "Maria"
        assert len(projekte) == 1 and projekte[0].titel == "Gemeinschaftsgarten"


def test_startseite_leitet_nach_einrichtung_nicht_mehr_um(frisch):
    _einrichten(frisch)
    fremd = TestClient(app)  # ohne Token: jetzt „kein Zugang" statt Wizard-Redirect
    antwort = fremd.get("/", follow_redirects=False)
    assert antwort.status_code == 200
    assert "/einrichten" not in antwort.headers.get("location", "")
    # Die „Kein Zugang"-Seite zeigt den gepflegten Kontakt-Hinweis (§9-konform, Freitext).
    assert "Maria (Gruppenchat)" in antwort.text
