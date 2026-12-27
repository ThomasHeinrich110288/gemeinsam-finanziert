"""Das (?)-Erklärsystem — alle Hilfetexte gebündelt in
`gemeinsam_finanziert/templates/_hilfetexte.html`.

Geprüft wird der **beobachtbare** Output (gerendertes HTML), nicht das Browser-Verhalten — das
Öffnen/Schließen bringt das native <dialog> mit (base.html #app-hilfe, dialog.js). Gesichert wird:
- der Dispatcher `hilfetext(thema)` erzeugt für **jeden** bekannten Schlüssel ein echtes (?)-Symbol
  mit nicht-leerem Inhalt (Leitsatz: „Die Seite erklärt sich sehr genau selbst"),
- **kein Template ruft ein totes (?)-Ziel** (jeder platzierte `hilfetext("…")` nutzt einen
  bekannten Schlüssel),
- **kein verwaistes Thema** (jeder definierte Schlüssel ist auch irgendwo platziert),
- der **Bürgschafts-Text** ist auf die Mechanik geeicht (füllt bis 100 %/K, nicht darüber —
  Legacy §7/§12),
- das Glossar nutzt **keine fachfremden Begriffe** (Variante/Farbe/Haken/Rolle/Termin),
- der geteilte Hilfe-Dialog ist **ohne JS schließbar** (`<form method="dialog">`, Legacy §17).
"""

from __future__ import annotations

import re
from pathlib import Path

import gemeinsam_finanziert
from gemeinsam_finanziert.templating import templates

_TPL_DIR = Path(gemeinsam_finanziert.__file__).resolve().parent / "templates"

# Kanonische Themen-Liste = die Schlüssel, die _hilfetexte.html kennt. Neues Thema dort ergänzen
# UND hier eintragen — sonst schlägt test_kein_totes_ziel / test_jedes_thema_genutzt an.
THEMEN = [
    "bereitschaft", "beitrag", "gesamtbereitschaft", "fester_beitrag", "rundung", "buergschaft",
    "betrag_K", "gedeckt", "anonymitaet", "kleingruppen", "offene_posten",
]

# Begriffe, die in dieser Mechanik nichts zu suchen haben (ein Betrag je Posten,
# keine Varianten/Sicherheitsfarbe/Haken/Kategorie/Rolle/Termin).
FREMD_JARGON = ["Variante", "grüne Farbe", "grüner Haken", "essenziell", "Rolle", "Termin", "dabei"]


def _render(thema: str) -> str:
    return templates.env.from_string(
        '{% from "_hilfetexte.html" import hilfetext %}{{ hilfetext(thema) }}'
    ).render(thema=thema)


# --- jeder bekannte Schlüssel erzeugt ein echtes, gefülltes (?) ------------------------- #

def test_jedes_thema_erzeugt_gefuelltes_hilfe_symbol():
    for thema in THEMEN:
        html = _render(thema)
        assert 'class="hilfe"' in html, f"{thema}: kein (?)-Symbol"
        assert 'aria-haspopup="dialog"' in html, f"{thema}: nicht als Dialog-Öffner ausgewiesen"
        assert "unbekanntes thema" not in html, f"{thema}: Fallback statt Inhalt"
        # Ein Titel ist gesetzt (Dialog-Überschrift) …
        m = re.search(r'data-hilfe-titel="([^"]+)"', html)
        assert m and m.group(1).strip(), f"{thema}: kein Hilfe-Titel"
        # … und der Inhalt im <template> ist substanziell (keine leere Hülle = totes Ziel).
        inhalt = re.search(r'<template class="hilfe__inhalt">(.*)</template>', html, re.S)
        assert inhalt, f"{thema}: kein <template>-Inhalt"
        assert "<p>" in inhalt.group(1) and len(inhalt.group(1)) > 80, f"{thema}: Inhalt zu dünn"


def test_unbekanntes_thema_faellt_sichtbar_zurueck():
    """Ein unbekannter Schlüssel rendert KEIN (?), sondern einen sichtbaren Kommentar-Marker."""
    html = _render("gibt-es-nicht")
    assert 'class="hilfe"' not in html
    assert "unbekanntes thema" in html


# --- Wortlaut auf die Mechanik geeicht ------------------------------------------------ #

def test_buergschaft_hilfetext_fuellt_bis_100_prozent():
    """Bürgschaft füllt bis zum realen Bedarf (100 %/K), nicht darüber (Legacy §7/§12)."""
    html = _render("buergschaft")
    assert "100" in html
    assert "130" not in html
    assert "Soll" not in html  # es gibt kein „Soll" über dem realen Bedarf


def test_glossar_meidet_fremden_jargon():
    """Kein Schlüssel benennt Mechanik, die es hier nicht gibt (ein Betrag je Posten)."""
    for thema in THEMEN:
        html = _render(thema)
        for wort in FREMD_JARGON:
            assert wort not in html, f"{thema}: fachfremder Begriff {wort!r} im Glossar"


# --- keine toten (?)-Ziele: jeder Aufruf in den Templates nutzt einen bekannten Schlüssel - #

def _alle_aufrufe() -> list[tuple[str, str]]:
    """(Dateiname, Schlüssel) für jeden `hilfetext("…")`-Aufruf in allen Templates."""
    treffer = []
    for pfad in _TPL_DIR.glob("*.html"):
        if pfad.name == "_hilfetexte.html":
            continue  # die Definitions-Datei selbst (ihr Doc-Kommentar nennt die Aufruf-Form)
        for schluessel in re.findall(
            r'hilfetext\(\s*["\']([^"\']+)["\']', pfad.read_text(encoding="utf-8")
        ):
            treffer.append((pfad.name, schluessel))
    return treffer


def test_kein_totes_ziel_in_templates():
    """Jeder im Markup platzierte hilfetext("X") nutzt ein bekanntes Thema (sonst leeres (?))."""
    unbekannt = [(f, k) for (f, k) in _alle_aufrufe() if k not in THEMEN]
    assert not unbekannt, f"Unbekannte (?)-Schlüssel im Markup: {unbekannt}"


def test_jedes_thema_genutzt():
    """Kein verwaistes Thema: jeder definierte Schlüssel wird auch irgendwo platziert."""
    genutzt = {k for (_f, k) in _alle_aufrufe()}
    verwaist = [k for k in THEMEN if k not in genutzt]
    assert not verwaist, f"Definierte, aber ungenutzte (?)-Themen: {verwaist}"


# --- das (?)-Fundament: geteilter Dialog, ohne JS schließbar (Legacy §17) ---------------- #

def test_geteilter_hilfe_dialog_in_base():
    """base.html trägt den EINEN geteilten Hilfe-Dialog (#app-hilfe) + lädt dialog.js."""
    base = (_TPL_DIR / "base.html").read_text(encoding="utf-8")
    assert 'id="app-hilfe"' in base
    assert 'id="app-hilfe-koerper"' in base
    assert "/static/dialog.js" in base


def test_dialog_ohne_js_schliessbar():
    """Das × sitzt in <form method="dialog"> → schließt auch ohne JavaScript (Progressive
    Enhancement, Legacy §17)."""
    base = (_TPL_DIR / "base.html").read_text(encoding="utf-8")
    assert 'method="dialog"' in base
