"""Jinja2-Umgebung + Geld-Helfer.

Bewusst **dünn** — geboten ist nur, was die Mobile-Templates brauchen:

- `euro` — Cent → Anzeige-String. Glatt „45 €" bei vollen Euro (Legacy §16: Geld ganzzahlig
  anzeigen), „45,50 €" oder „45.50 €" bei Centbeträgen.
- `euro_cent` — Euro-Eingabe (Formular) → ganze Cent ≥ 0, **lenient** (leer/unlesbar/negativ → 0,
  über der Obergrenze gekappt). Bequeme Form ohne Abweisungs-Bedarf.
- `euro_cent_strikt` — dieselbe I/O-Kante, aber **§19/§21-strikt**: gibt ganze Cent in
  `[0, MAX_CENT]` **oder `None` (abgewiesen)** zurück. Leer, unlesbar, negativ oder über der
  Obergrenze ⇒ `None`; die Routen lassen einen abgewiesenen Wert **unverändert** (kein stilles
  Nullsetzen einer Zusage). Danach kennt die App nur geprüfte `int`-Cent (kein Float; §16).
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from fastapi.templating import Jinja2Templates
from markupsafe import Markup

_BASIS = Path(__file__).resolve().parent
_ICON_DIR = _BASIS / "static" / "icons"


language = ContextVar("language", default="de")


def t(de: str, en: str) -> str:
    """Per request, including macros imported without Jinja context."""
    return en if language.get() == "en" else de


def _theme_kontext(_request) -> dict:
    """Context-Processor: reicht die gewählte **Darstellung** (`Projekt.theme`) an jedes
    Template — base.html hängt daran das `data-theme`-Attribut und lädt `waldtal.css` nur,
    wenn das Wald-Design gewählt ist. Läuft je Render (eine winzige SQLite-Abfrage); solange
    kein Projekt existiert (frische Instanz, Wizard), gilt der Default. Unbekannte Werte in
    der DB (z. B. von Hand editiert) fallen auf den Default zurück — das Template bekommt
    nur bekannte Theme-Namen zu sehen."""
    from sqlmodel import select

    from gemeinsam_finanziert import db
    from gemeinsam_finanziert.models import THEMES, Projekt

    with db.session() as s:
        projekt = s.exec(select(Projekt).order_by(Projekt.id)).first()
    theme = projekt.theme if projekt else THEMES[0]
    return {"theme": theme if theme in THEMES else THEMES[0], "lang": language.get()}


templates = Jinja2Templates(
    directory=str(_BASIS / "templates"), context_processors=[_theme_kontext]
)

# §19 „sinnvolle Obergrenze": 1 000 000 € als ganze Cent. Großzügig genug für jeden Posten,
# fängt aber Tippfehler/Missbrauch ab und hält die Engine fern von absurd großen Ints.
MAX_CENT = 1_000_000_00

# Reine Tausender-Schreibweise ('1.234' / '12,345,678'): Gruppen zu je 3 Ziffern. Alles andere
# mit mehrfachen/deplatzierten Trennern ('12,3,4') ist kein lesbarer Betrag → abweisen.
_TAUSENDER_DE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_TAUSENDER_EN = re.compile(r"^\d{1,3}(?:,\d{3})+$")


def euro(cent: int | None) -> str:
    """Ganzzahl Cent → Anzeige-String (Legacy §16: Geld ganzzahlig, deutsche Konvention).

    Volle Euro werden glatt gezeigt (`4500 → '45 €'`); nur krumme Cent erhalten zwei Nachkommastellen
    (`5550 → '55,50 €'`). `None` → '—' (kein Wert)."""
    if cent is None:
        return "—"
    if cent % 100 == 0:
        return f"{cent // 100} €"
    return f"{cent // 100}{t(',', '.')}{cent % 100:02d} €"


def _dezimal_zu_cent(text: str | None) -> int | None:
    """Ganze Euro, Dezimalpunkt/-komma oder konsistente DE/EN-Gruppierung."""
    if not text or len(text) > 64:
        return None
    raw = text.strip().removesuffix("€").strip()
    if _TAUSENDER_DE.fullmatch(raw) or re.fullmatch(r"[0-9]{1,3}(?:[.][0-9]{3})+,[0-9]{1,2}", raw):
        raw = raw.replace(".", "")
    elif _TAUSENDER_EN.fullmatch(raw) or re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+[.][0-9]{1,2}", raw):
        raw = raw.replace(",", "")
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]{1,2})?", raw):
        return None
    euros, _, fraction = raw.replace(",", ".").partition(".")
    return int(euros) * 100 + int(fraction.ljust(2, "0"))


def euro_cent(text: str | None) -> int:
    """Euro-Eingabe → ganze Cent ≥ 0 (**lenient**): leer/unlesbar/negativ → 0, über der
    Obergrenze gekappt. Bequeme Form für Stellen ohne Abweisungs-Bedarf — die Routen nutzen die
    **strikte** Form `euro_cent_strikt` (§19/§21), die Müll **abweist** statt auf 0 zu quetschen."""
    cent = _dezimal_zu_cent(text)
    if cent is None:
        return 0
    return max(0, min(cent, MAX_CENT))


def euro_cent_strikt(text: str | None) -> int | None:
    """Strikte §19/§21-Validierung → ganze Cent in **[0, MAX_CENT]** oder **`None` = abgewiesen**.

    Leer, unlesbar, negativ oder über der Obergrenze ⇒ `None`. Im Gegensatz zu `euro_cent` (das
    Unlesbares/Negatives auf 0 *quetscht*) **weist** diese Form ab — die Route lässt einen
    abgewiesenen Wert dann **unverändert** stehen (kein stilles Nullsetzen einer Zusage, §21).
    `0` ist ein **gültiger** Betrag (Rückzug/„niemand zahlt", §21) und kommt als `0` zurück, nicht
    als `None` (das `None` ist allein die Abweisung)."""
    cent = _dezimal_zu_cent(text)
    if cent is None or cent < 0 or cent > MAX_CENT:
        return None
    return cent


def eurozahl(cent: int | None) -> str:
    """Cent → reiner Zahlenwert fürs `value`-Attribut eines `<input type=number>` (Punkt-Dezimal,
    HTML-Konvention). Glatte Euro ohne Nachkomma (`4500 → '45'`), sonst zwei Stellen
    (`4550 → '45.50'`). `None` → '' (leeres Feld) — `0` aber → '0': bei K ist 0 ein gültiger,
    von „kein Wert" verschiedener Zustand („niemand zahlt", §21); ein leeres Feld würde beim
    unveränderten Abschicken den Posten still nach Phase A zurückwerfen."""
    if cent is None:
        return ""
    if cent % 100 == 0:
        return str(cent // 100)
    return f"{cent // 100}.{cent % 100:02d}"


@lru_cache(maxsize=16)
def _svg_roh(name: str) -> str:
    """Rohes SVG einer vendorten Lucide-Ikone (gecacht). Leerer String, wenn unbekannt."""
    pfad = _ICON_DIR / f"{name}.svg"
    return pfad.read_text(encoding="utf-8") if pfad.is_file() else ""


def icon(name: str, size: int = 20, css_class: str = "icon") -> Markup:
    """Inlined eine Lucide-Ikone (`currentColor`, einstellbare Größe + CSS-Klasse).

    Fürs (?)-Erklärsystem: eigene **Vendor-Kopie** der nötigen SVGs unter `static/icons/`
    (offline, kein Runtime-Dep, kein CDN — Legacy §17). Bewusst schlank: nur die zwei
    Symbole, die das (?)-System braucht (`circle-help`, `x`). Unbekannter Name → leere,
    unsichtbare Markierung (bricht das Layout nicht)."""
    roh = _svg_roh(name)
    if not roh:
        return Markup("")
    # Größe/Klasse setzen; das SVG selbst nutzt stroke="currentColor".
    roh = roh.replace(
        "<svg",
        f'<svg width="{size}" height="{size}" class="{css_class}" aria-hidden="true"',
        1,
    )
    return Markup(roh)


templates.env.filters["euro"] = euro
templates.env.filters["eurozahl"] = eurozahl
# Das (?)-System (base.html #app-hilfe, _dialog.html, _hilfetexte.html) nutzt `icon`.
templates.env.globals["icon"] = icon
templates.env.globals["t"] = t
