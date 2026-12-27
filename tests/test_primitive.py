"""Property-Tests der reinen Geld-Primitive (`gemeinsam_finanziert/primitive.py`, Legacy §5/§7).

Die zwei mathematischen Bausteine der Abrechnung, getestet gegen ihre Verträge:
- `groesste_reste` (Largest-Remainder): Σ Ergebnis == summe (cent-exakt, I-S8-Baustein);
  jedes Ergebnis in `[floor(soll_i), ceil(soll_i)]`; leere Liste; Determinismus (I-S9).
- `verbuergt_wirksam` (§7): nie mehr als die Lücke, nie mehr als Σ der Höhen; 0 ohne
  Lücke oder ohne Bürgen; reichen alle Bürgen einzeln für `Lücke/n`, ist die Lücke voll
  gedeckt.

Beträge wie überall in **Cent** (`int`), Sollwerte als exakte `Fraction` — kein Float."""

from __future__ import annotations

import math
from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from gemeinsam_finanziert.primitive import groesste_reste, verbuergt_wirksam


# --------------------------------------------------------------------------- #
# groesste_reste — Largest-Remainder (Hamilton)
# --------------------------------------------------------------------------- #
@st.composite
def soll_mit_summe(draw):
    """Ein gültiger Input: rationale Soll-Anteile, deren Summe **exakt** die ganzzahlige
    Cent-Summe ist (die Voraussetzung der Funktion). Konstruiert über Gewichte:
    soll_i = summe · g_i / Σg — damit ist Σ soll == summe per Konstruktion."""
    gewichte = draw(
        st.lists(st.integers(min_value=0, max_value=10_000), min_size=1, max_size=12)
        .filter(lambda g: sum(g) > 0)
    )
    summe = draw(st.integers(min_value=0, max_value=500_000))  # bis 5 000 € in Cent
    gesamt = sum(gewichte)
    soll = [Fraction(summe * g, gesamt) for g in gewichte]
    return soll, summe


@given(soll_mit_summe())
def test_groesste_reste_summe_exakt(paar):
    soll, summe = paar
    assert sum(groesste_reste(soll, summe)) == summe


@given(soll_mit_summe())
def test_groesste_reste_jede_position_zwischen_floor_und_ceil(paar):
    soll, summe = paar
    for s, r in zip(soll, groesste_reste(soll, summe)):
        assert math.floor(s) <= r <= math.ceil(s)


@given(soll_mit_summe())
def test_groesste_reste_deterministisch(paar):
    soll, summe = paar
    assert groesste_reste(soll, summe) == groesste_reste(list(soll), summe)


def test_groesste_reste_leere_liste():
    assert groesste_reste([], 0) == []


def test_groesste_reste_tie_break_kleinerer_index_zuerst():
    """Gleiche Reste: die zusätzlichen Cent gehen an die kleineren Indizes — die Aufrufer
    ordnen nach stabiler Personen-Kennung, damit das Ergebnis deterministisch ist (I-S9)."""
    drittel = [Fraction(100, 3)] * 3  # je 33⅓, Summe 100
    assert groesste_reste(drittel, 100) == [34, 33, 33]


# --------------------------------------------------------------------------- #
# verbuergt_wirksam — Bürgschaft gegen die Deckungs-Lücke (§7)
# --------------------------------------------------------------------------- #
luecken = st.fractions(min_value=-1_000, max_value=100_000, max_denominator=1_000)
hoehen_listen = st.lists(st.integers(min_value=0, max_value=1_000_000), max_size=10)


@given(luecke=luecken, hoehen=hoehen_listen)
def test_verbuergt_nie_mehr_als_luecke_und_hoehen(luecke, hoehen):
    wirksam = verbuergt_wirksam(luecke, hoehen)
    assert 0 <= wirksam <= max(luecke, 0)
    assert wirksam <= sum(hoehen)


@given(luecke=st.fractions(max_value=0, min_value=-100_000), hoehen=hoehen_listen)
def test_verbuergt_null_ohne_luecke(luecke, hoehen):
    assert verbuergt_wirksam(luecke, hoehen) == 0


@given(luecke=luecken)
def test_verbuergt_null_ohne_buergen(luecke):
    assert verbuergt_wirksam(luecke, []) == 0


@given(
    luecke=st.fractions(min_value=Fraction(1, 100), max_value=100_000, max_denominator=1_000),
    aufschlaege=st.lists(st.integers(min_value=0, max_value=1_000), min_size=1, max_size=10),
)
def test_verbuergt_deckt_luecke_wenn_alle_genug_buergen(luecke, aufschlaege):
    """Bürgt jede:r mindestens Lücke/n, ist die Lücke **voll** gedeckt (kein Deckel greift)."""
    n = len(aufschlaege)
    hoehen = [math.ceil(luecke / n) + extra for extra in aufschlaege]
    assert verbuergt_wirksam(luecke, hoehen) == luecke
