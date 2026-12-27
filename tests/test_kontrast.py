"""Kontrast-Gate des Themes.

Das warme Theme darf die Barrierefreiheit (Legacy §17, hart) **nicht** brechen. Dieser Test ist der **automatische,
dokumentierte Kontrast-Check**: er liest die echten `:root`-Tokens aus
`gemeinsam_finanziert/static/app.css`, rechnet die WCAG-2.1-Relativluminanz aus und prüft die
realen Text-/Knopf-Kombinationen gegen **≥ 4,5:1** (Normaltext) bzw. den Fokus-Ring als
UI-Komponente gegen **≥ 3:1**.

Wert: bricht jemand später ein Token (z. B. Knopf-Terrakotta wieder aufhellt), schlägt
genau dieser Test fehl — kein stilles Kontrast-Leck. Tokens werden **aus der CSS geparst**
(nicht hartkodiert), damit Test und Theme nicht auseinanderlaufen."""

import pathlib
import re

import pytest

CSS = pathlib.Path(__file__).resolve().parents[1] / "gemeinsam_finanziert" / "static" / "app.css"

# WCAG-AA-Schwellen
AA_TEXT = 4.5  # Normaltext
AA_UI = 3.0    # UI-Komponenten / grafische Objekte (Fokus-Ring, 1.4.11)


def _root_tokens() -> dict[str, str]:
    """Die `--token: wert`-Paare aus dem ersten `:root { ... }`-Block der app.css."""
    text = CSS.read_text(encoding="utf-8")
    m = re.search(r":root\s*\{(.*?)\}", text, re.S)
    assert m, "kein :root-Block in app.css gefunden"
    tokens: dict[str, str] = {}
    for name, wert in re.findall(r"--([\w-]+)\s*:\s*([^;]+);", m.group(1)):
        tokens[name] = wert.strip()
    return tokens


def _hsl_to_rgb(h: float, s: float, lightness: float) -> tuple[float, float, float]:
    """HSL (h in Grad, s/l in [0,1]) → sRGB-Kanäle in [0,1]."""
    c = (1 - abs(2 * lightness - 1)) * s
    hp = (h % 360) / 60
    x = c * (1 - abs(hp % 2 - 1))
    if hp < 1:
        r, g, b = c, x, 0.0
    elif hp < 2:
        r, g, b = x, c, 0.0
    elif hp < 3:
        r, g, b = 0.0, c, x
    elif hp < 4:
        r, g, b = 0.0, x, c
    elif hp < 5:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    m = lightness - c / 2
    return r + m, g + m, b + m


def _parse_color(value: str, tokens: dict[str, str]) -> tuple[float, float, float]:
    """CSS-Farbwert (#hex | hsl(...) | var(--x)) → sRGB-Kanäle in [0,1]."""
    value = value.strip()
    var = re.fullmatch(r"var\(\s*--([\w-]+)\s*\)", value)
    if var:
        return _parse_color(tokens[var.group(1)], tokens)
    if value.startswith("#"):
        hexv = value[1:]
        if len(hexv) == 3:
            hexv = "".join(ch * 2 for ch in hexv)
        return tuple(int(hexv[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]
    hsl = re.fullmatch(
        r"hsl\(\s*([\d.]+)\s+([\d.]+)%\s+([\d.]+)%\s*(?:/\s*[\d.]+)?\)", value
    )
    if hsl:
        h, s, lightness = float(hsl[1]), float(hsl[2]) / 100, float(hsl[3]) / 100
        return _hsl_to_rgb(h, s, lightness)
    raise ValueError(f"nicht parsebare Farbe: {value!r}")


def _luminanz(rgb: tuple[float, float, float]) -> float:
    """WCAG-2.1-Relativluminanz."""
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _kontrast(a: str, b: str, tokens: dict[str, str]) -> float:
    la = _luminanz(_parse_color(a, tokens))
    lb = _luminanz(_parse_color(b, tokens))
    hell, dunkel = max(la, lb), min(la, lb)
    return (hell + 0.05) / (dunkel + 0.05)


# (Vordergrund-Token, Hintergrund-Token, Schwelle, Beschreibung) — die realen Kombinationen
# aus app.css (Fließtext auf Seite/Karte/Feld, Sekundärtext, Knopf, Fokus-Ring).
PAARE_TEXT = [
    ("text", "seite", AA_TEXT, "Fließtext auf Creme-Seite"),
    ("text", "flaeche", AA_TEXT, "Fließtext auf weißer Karte"),
    ("text", "feld-bg", AA_TEXT, "Text/Anteil-Zahl auf Feld-Füllung"),
    ("muted", "seite", AA_TEXT, "Sekundärtext auf Creme-Seite"),
    ("muted", "flaeche", AA_TEXT, "Sekundärtext auf weißer Karte"),
    ("muted", "feld-bg", AA_TEXT, "Anteil-Label auf Feld-Füllung"),
    ("knopf-text", "knopf-bg", AA_TEXT, "Weiß-auf-Knopf (Terrakotta abgedunkelt)"),
    # Die Projekt-Links der Ankommens-Seite (`.ankommen__links a`) nutzen die abgedunkelte
    # Knopf-Terrakotta als **Textfarbe** auf der Creme-Seite. Die CSS behauptet „≥ 4,5:1" — hier
    # gepinnt, damit ein Aufhellen von --knopf-bg auch dieses Link-Leck rot macht (≈ 5,1:1).
    ("knopf-bg", "seite", AA_TEXT, "Ankommens-Link (abgedunkelte Terrakotta) auf Creme-Seite"),
]
PAARE_UI = [
    ("fokus", "seite", AA_UI, "Fokus-Ring gegen Creme-Seite"),
    ("fokus", "flaeche", AA_UI, "Fokus-Ring gegen weiße Karte"),
    ("fokus", "feld-bg", AA_UI, "Fokus-Ring gegen Feld-Füllung"),
]


@pytest.mark.parametrize("vg, bg, schwelle, was", PAARE_TEXT + PAARE_UI)
def test_kontrast_token_paar(vg, bg, schwelle, was):
    tokens = _root_tokens()
    assert vg in tokens, f"Token --{vg} fehlt in app.css :root"
    assert bg in tokens, f"Token --{bg} fehlt in app.css :root"
    quot = _kontrast(tokens[vg], tokens[bg], tokens)
    assert quot >= schwelle, (
        f"{was}: Kontrast {quot:.2f}:1 < {schwelle}:1 "
        f"(--{vg}={tokens[vg]} auf --{bg}={tokens[bg]})"
    )


def test_referenz_terrakotta_wuerde_durchfallen():
    """Beleg, dass die *helle* Marken-Terrakotta (hsl(14 58% 55%)) als Knopfgrund mit Weiß
    durchfiele (< 4,5:1) — genau darum ist --knopf-bg abgedunkelt (§17)."""
    tokens = {"hell": "hsl(14 58% 55%)", "weiss": "#ffffff"}
    assert _kontrast(tokens["hell"], tokens["weiss"], tokens) < AA_TEXT
