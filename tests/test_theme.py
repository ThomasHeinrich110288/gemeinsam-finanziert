"""Tests der wählbaren Darstellung (Theme „klassisch"/„waldtal", Legacy §10/§17/§19).

Kern: die Darstellung wird **im Einrichtungs-Wizard gewählt** (Teil des ersten Besuchs),
liegt am Projekt (`Projekt.theme`) und gilt für alle Seiten — base.html hängt daran das
`data-theme`-Attribut und lädt `waldtal.css` **nur** bei gewähltem Wald-Design. Dazu:
- Wizard: Radiogruppe vorhanden (fieldset/legend — Screenreader lesen die Gruppen-Frage),
  Wahl wird gespeichert, Unbekanntes auf den Default geklemmt (§19);
- Umschalten in der Verwaltung (`POST /admin/theme`): nur Oberadmin (serverseitig, §19);
- Live-DB-Migration: eine Bestands-DB ohne `theme`-Spalte bekommt sie additiv (db._migriere);
- Waldtal-Deko (Deckungs-Ranke) ist strikt `aria-hidden` und erscheint nur im Waldtal;
- Packaging: waldtal.css + lokale Schriften liegen im Paket, kein CDN-Verweis (§17).

Gleiches Isolations-Muster wie test_einrichtung.py: je Test eine frische Engine auf einer
tmp-DB (der Wizard braucht globale Abwesenheit des Oberadmins)."""

import pathlib
import re


import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import create_engine, select  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402
from gemeinsam_finanziert.models import THEMES, Projekt  # noqa: E402

_STATIC = pathlib.Path(db.__file__).resolve().parent / "static"


@pytest.fixture
def frisch(tmp_path, monkeypatch):
    """Client auf einer frischen, leeren Instanz (eigene Engine auf tmp-DB, s. Modul-Doku)."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'theme.db'}", connect_args={"check_same_thread": False}
    )
    monkeypatch.setattr(db, "_engine", engine)
    db.init_db()
    yield TestClient(app)
    engine.dispose()


def _einrichten(client, **felder):
    daten = {"titel": "Gemeinschaftsgarten", "name": "Maria", "rundung": "5", "schwelle": "4"}
    daten.update(felder)
    return client.post("/einrichten", data=daten)


def _theme_in_db():
    with db.session() as s:
        (projekt,) = s.exec(select(Projekt)).all()
        return projekt.theme


# --------------------------------------------------------------------------- #
# Wizard: Wahl anbieten, speichern, klemmen
# --------------------------------------------------------------------------- #
def test_wizard_zeigt_theme_radiogruppe(frisch):
    antwort = frisch.get("/einrichten")
    assert antwort.status_code == 200
    # Zugängliche Radiogruppe: fieldset/legend + beide Optionen, klassisch vorgewählt.
    assert "<fieldset" in antwort.text and "<legend" in antwort.text
    assert 'name="theme" value="klassisch"' in antwort.text.replace("\n", " ")
    assert 'name="theme" value="waldtal"' in antwort.text.replace("\n", " ")
    klassisch = re.search(r'value="klassisch"\s*(\w*)', antwort.text)
    assert klassisch and "checked" in klassisch.group(0)


def test_wizard_speichert_waldtal(frisch):
    antwort = _einrichten(frisch, theme="waldtal")
    assert antwort.status_code == 200
    assert _theme_in_db() == "waldtal"
    # Die Abschluss-Seite lädt schon im gewählten Gewand.
    assert 'data-theme="waldtal"' in antwort.text
    assert "/static/waldtal.css" in antwort.text


def test_wizard_default_ist_klassisch(frisch):
    antwort = _einrichten(frisch)  # kein theme-Feld im POST
    assert antwort.status_code == 200
    assert _theme_in_db() == "klassisch"
    assert 'data-theme="klassisch"' in antwort.text
    assert "/static/waldtal.css" not in antwort.text


def test_wizard_klemmt_unbekanntes_theme(frisch):
    _einrichten(frisch, theme="disco-neon")
    assert _theme_in_db() == THEMES[0] == "klassisch"


def test_wizard_erhaelt_wahl_bei_abgewiesener_eingabe(frisch):
    # Pflichtfeld fehlt → 400 mit erhaltenen Feldern: auch die Theme-Wahl bleibt stehen.
    antwort = _einrichten(frisch, name="   ", theme="waldtal")
    assert antwort.status_code == 400
    waldtal = re.search(r'value="waldtal"\s*(\w*)', antwort.text)
    assert waldtal and "checked" in waldtal.group(0)


# --------------------------------------------------------------------------- #
# Wirkung: alle Sichten tragen das gewählte Theme
# --------------------------------------------------------------------------- #
def test_waldtal_wirkt_auf_uebersicht_und_startseite(frisch):
    _einrichten(frisch, theme="waldtal")
    for pfad in ("/", "/uebersicht", "/admin"):
        antwort = frisch.get(pfad)
        assert antwort.status_code == 200
        assert 'data-theme="waldtal"' in antwort.text, pfad
        assert "/static/waldtal.css" in antwort.text, pfad


def test_klassisch_laedt_kein_waldtal_css(frisch):
    _einrichten(frisch)
    for pfad in ("/", "/uebersicht"):
        antwort = frisch.get(pfad)
        assert 'data-theme="klassisch"' in antwort.text, pfad
        assert "/static/waldtal.css" not in antwort.text, pfad


# --------------------------------------------------------------------------- #
# Verwaltung: Umschalten nur für den Oberadmin (§19)
# --------------------------------------------------------------------------- #
def test_admin_wechselt_theme(frisch):
    _einrichten(frisch)  # klassisch
    assert "Darstellung" in frisch.get("/admin").text
    antwort = frisch.post("/admin/theme", data={"theme": "waldtal"}, follow_redirects=True)
    assert antwort.status_code == 200
    assert _theme_in_db() == "waldtal"
    assert 'data-theme="waldtal"' in antwort.text
    # Und zurück — die Wahl ist jederzeit umkehrbar.
    frisch.post("/admin/theme", data={"theme": "klassisch"})
    assert _theme_in_db() == "klassisch"


def test_admin_theme_klemmt_unbekanntes(frisch):
    _einrichten(frisch, theme="waldtal")
    frisch.post("/admin/theme", data={"theme": "disco-neon"})
    assert _theme_in_db() == THEMES[0]


def test_admin_theme_nur_oberadmin(frisch):
    _einrichten(frisch, theme="klassisch")
    fremd = TestClient(app)  # kein Cookie, kein Token
    antwort = fremd.post("/admin/theme", data={"theme": "waldtal"})
    assert antwort.status_code == 403
    assert _theme_in_db() == "klassisch"  # nichts geändert


# --------------------------------------------------------------------------- #
# Live-DB-Migration: Bestands-DB ohne theme-Spalte bekommt sie additiv
# --------------------------------------------------------------------------- #
def test_migration_zieht_theme_spalte_nach(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'alt.db'}", connect_args={"check_same_thread": False}
    )
    # Bestands-Zustand simulieren: projekt-Tabelle OHNE theme-Spalte (Vor-Theme-Ära) + Zeile.
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE projekt (id INTEGER PRIMARY KEY, titel TEXT)")
        conn.exec_driver_sql("INSERT INTO projekt (id, titel) VALUES (1, 'Bestand')")
    monkeypatch.setattr(db, "_engine", engine)
    db.init_db()  # muss die Spalte additiv nachziehen (live-DB-sicher)
    with engine.begin() as conn:
        spalten = {r[1] for r in conn.exec_driver_sql("PRAGMA table_info(projekt)")}
        assert "theme" in spalten
        (wert,) = conn.exec_driver_sql("SELECT theme FROM projekt WHERE id = 1").fetchone()
        assert wert == "klassisch"  # Default für Bestands-Zeilen
    engine.dispose()


# --------------------------------------------------------------------------- #
# Waldtal-Deko: Deckungs-Ranke nur im Waldtal, strikt aria-hidden
# --------------------------------------------------------------------------- #
def _posten_mit_deckung(client, bereitschaft="50"):
    """Posten anlegen, Ziel 100 € setzen (Oberadmin darf, Rollen-Vererbung I-S6) und die
    eigene Bereitschaft eintragen — Schwelle 1 macht das Aggregat sofort sichtbar (§9)."""
    client.post("/admin/posten", data={"titel": "Material"})
    client.post("/posten/1/ziel", data={"betrag": "100"})
    client.post("/bereitschaft", data={"posten_id": "1", "betrag": bereitschaft})


def test_deckungs_ranke_nur_im_waldtal(frisch):
    _einrichten(frisch, theme="waldtal", schwelle="1")
    _posten_mit_deckung(frisch, bereitschaft="50")
    for pfad in ("/", "/uebersicht"):
        text = frisch.get(pfad).text
        ranke = re.search(r'<div class="ranke" (aria-hidden="true")>', text)
        assert ranke is not None, pfad  # Ranke da — und nur als Deko (aria-hidden)
        assert "ranke__fuellung--voll" not in text  # halb gedeckt ⇒ noch keine Blüte
    # Voll gedeckt ⇒ die Ranke blüht (Gold-Füllung).
    frisch.post("/bereitschaft", data={"posten_id": "1", "betrag": "100"})
    assert "ranke__fuellung--voll" in frisch.get("/uebersicht").text


def test_keine_ranke_im_klassischen_theme(frisch):
    _einrichten(frisch, schwelle="1")
    _posten_mit_deckung(frisch)
    for pfad in ("/", "/uebersicht"):
        assert 'class="ranke"' not in frisch.get(pfad).text, pfad


# --------------------------------------------------------------------------- #
# Barrierefreiheit + Packaging (§17)
# --------------------------------------------------------------------------- #
def test_skip_link_und_inhalt_anker(frisch):
    _einrichten(frisch, theme="waldtal")
    for pfad in ("/", "/uebersicht", "/admin", "/ankommen"):
        text = frisch.get(pfad).text
        assert 'class="skip-link" href="#inhalt"' in text, pfad
        assert 'id="inhalt"' in text, pfad


def test_waldtal_assets_liegen_im_paket():
    """waldtal.css + die lokalen Schriften sind Teil des Pakets (package-data) — und das
    Stylesheet lädt NICHTS von externen Hosts (kein CDN, Legacy §17)."""
    css = _STATIC / "waldtal.css"
    assert css.is_file()
    inhalt = css.read_text(encoding="utf-8")
    assert "https://" not in inhalt and "http://" not in inhalt
    for schrift in ("baloo-2.woff2", "nunito.woff2", "caveat.woff2"):
        assert (_STATIC / "fonts" / schrift).is_file()
        assert f"/static/fonts/{schrift}" in inhalt
    # Bewegung nur bei erlaubter Bewegung: alle Animationen hinter prefers-reduced-motion.
    assert "prefers-reduced-motion: no-preference" in inhalt
    kopf = inhalt.split("@media (prefers-reduced-motion: no-preference)")[0]
    assert "animation" not in kopf  # keine Animation außerhalb des Motion-Blocks


def test_theme_wird_statisch_ausgeliefert(frisch):
    _einrichten(frisch, theme="waldtal")
    antwort = frisch.get("/static/waldtal.css")
    assert antwort.status_code == 200
    schrift = frisch.get("/static/fonts/baloo-2.woff2")
    assert schrift.status_code == 200 and schrift.content[:4] == b"wOF2"
