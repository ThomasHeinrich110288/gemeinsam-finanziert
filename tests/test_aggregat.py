"""Tests des geschützten Aggregats
(`gemeinsam_finanziert/aggregat.py`, Kanon `docs/BAUPLAN.md` §9).

Kern: **< Schwelle (4) Beitragende → Wartetext, kein Wert;
≥ Schwelle → Summe sichtbar.** Dazu die §9-Eigenschaften:
- **I-S5** Aggregat erst ab der Schwelle sichtbar (sonst Wartetext).
- **I-S4** keine Einzelbeträge/Namen im Aggregat — für niemanden (strukturell: die Ausgabe
  trägt keine personen-aufgelösten Felder).
- **Sekundär-Disclosure (§9):** keine öffentlichen Zeitstempel/Reihenfolge (strukturell);
  veröffentlichte Summe auf ganze Euro gerundet (kein Cent-Differenzieren).

Betraege in **Cent** (`int`), wie das Datenmodell (§12)."""

from __future__ import annotations

from dataclasses import fields

from hypothesis import given
from hypothesis import strategies as st

from gemeinsam_finanziert.aggregat import (
    WARTETEXT,
    AggregatSicht,
    PostenAggregat,
    aggregiere,
)
from gemeinsam_finanziert.engine import Bereitschaft, Person, Posten, Snapshot, rechne

EUR = 100  # 1 € = 100 Cent


def _abrechnung(betraege_cent, K_cent=None, rundung_euro=5):
    """Engine-Abrechnung für genau einen Posten „x" mit je Person einer Roh-Bereitschaft
    (kein Regler ⇒ eff = roh). p0 ist Oberadmin."""
    personen = tuple(
        Person(id=f"p{i}", ist_oberadmin=(i == 0)) for i in range(len(betraege_cent))
    )
    bereit = tuple(
        Bereitschaft(person_id=f"p{i}", posten_id="x", roh_cent=c)
        for i, c in enumerate(betraege_cent)
    )
    snap = Snapshot(
        posten=(Posten(id="x", K_cent=K_cent),),
        personen=personen,
        bereitschaften=bereit,
        rundung_euro=rundung_euro,
    )
    return rechne(snap)


# --------------------------------------------------------------------------- #
# Test-Gate: Schwelle 4 — darunter Wartetext (kein Wert), darüber Summe sichtbar
# --------------------------------------------------------------------------- #
def test_unter_schwelle_wartetext_kein_wert():
    """3 Beitragende (< Default-Schwelle 4) ⇒ kein Wert, nur der Wartetext (I-S5)."""
    sicht = aggregiere(_abrechnung([50 * EUR, 50 * EUR, 50 * EUR]))
    pa = sicht.fuer("x")
    assert pa.n_beitragende == 3
    assert pa.sichtbar is False
    assert pa.summe_cent is None          # KEIN Wert unter der Schwelle
    assert pa.wartetext == WARTETEXT


def test_ab_schwelle_summe_sichtbar():
    """4 Beitragende (= Default-Schwelle 4) ⇒ Summe sichtbar, kein Wartetext."""
    sicht = aggregiere(_abrechnung([50 * EUR, 50 * EUR, 50 * EUR, 50 * EUR]))
    pa = sicht.fuer("x")
    assert pa.n_beitragende == 4
    assert pa.sichtbar is True
    assert pa.summe_cent == 200 * EUR     # 4 × 50 €
    assert pa.wartetext is None


def test_schwelle_grenze_exakt():
    """Die Schwelle ist inklusiv: genau `schwelle` Beitragende reichen, einer weniger nicht."""
    drei = aggregiere(_abrechnung([10 * EUR] * 3)).fuer("x")
    vier = aggregiere(_abrechnung([10 * EUR] * 4)).fuer("x")
    assert drei.sichtbar is False and drei.summe_cent is None
    assert vier.sichtbar is True and vier.summe_cent == 40 * EUR


def test_schwelle_konfigurierbar():
    """Die Schwelle ist ein Flag (§9/§18 `KLEINGRUPPEN_SCHWELLE`) — hier 2 statt 4."""
    sicht = aggregiere(_abrechnung([10 * EUR, 10 * EUR]), schwelle=2)
    pa = sicht.fuer("x")
    assert sicht.schwelle == 2
    assert pa.sichtbar is True
    assert pa.summe_cent == 20 * EUR


# --------------------------------------------------------------------------- #
# Beitragende = effektive Bereitschaft > 0 (konservativ; Regler/0-Beträge zählen nicht)
# --------------------------------------------------------------------------- #
def test_null_beitrag_zaehlt_nicht_zur_schwelle():
    """Eine 0-€-Bereitschaft (Rückzug) ist kein:e Beitragende:r — 3 echte + 1 Null ⇒ unter 4."""
    sicht = aggregiere(_abrechnung([50 * EUR, 50 * EUR, 50 * EUR, 0]))
    pa = sicht.fuer("x")
    assert pa.n_beitragende == 3
    assert pa.sichtbar is False
    assert pa.summe_cent is None


def test_regler_null_macht_unsichtbar():
    """Regler = 0 zieht alle effektiven Beträge auf 0 ⇒ niemand zählt als Beitragende:r."""
    personen = tuple(Person(id=f"p{i}", regler_cent=0) for i in range(5))
    bereit = tuple(
        Bereitschaft(person_id=f"p{i}", posten_id="x", roh_cent=50 * EUR) for i in range(5)
    )
    snap = Snapshot(posten=(Posten(id="x"),), personen=personen, bereitschaften=bereit)
    pa = aggregiere(rechne(snap)).fuer("x")
    assert pa.n_beitragende == 0
    assert pa.sichtbar is False


# --------------------------------------------------------------------------- #
# Phase A und Phase B gleich geschützt (die laufende Summe ist in beiden öffentlich)
# --------------------------------------------------------------------------- #
def test_phase_b_aggregat_zeigt_summe_nicht_anteile():
    """Auch in Phase B (K gesetzt, Überdeckung) ist die öffentliche Größe die laufende Summe;
    individuelle Anteile bleiben außen vor (I-S4)."""
    sicht = aggregiere(_abrechnung([60 * EUR] * 4, K_cent=100 * EUR))
    pa = sicht.fuer("x")
    assert pa.sichtbar is True
    assert pa.summe_cent == 240 * EUR     # B = Σ Bereitschaften, NICHT K (=100 €)


# --------------------------------------------------------------------------- #
# I-S4 + Sekundär-Disclosure: keine Einzelbeträge, keine Zeitstempel/Reihenfolge
# --------------------------------------------------------------------------- #
def test_aggregat_traegt_keine_personen_oder_zeit_felder():
    """Strukturelle Garantie: die Aggregat-Ausgabe hat genau die geschützten Felder — keine
    personen-aufgelöste Liste (I-S4), kein Zeitstempel/keine Reihenfolge (§9)."""
    erlaubt = {"posten_id", "n_beitragende", "sichtbar", "summe_cent", "wartetext"}
    assert {f.name for f in fields(PostenAggregat)} == erlaubt
    # kein Feld trägt eine Sammlung von Einzelwerten (dict/list) → kein Einzelbetrag durchsickerbar
    pa = aggregiere(_abrechnung([60 * EUR] * 4, K_cent=100 * EUR)).fuer("x")
    for f in fields(PostenAggregat):
        assert not isinstance(getattr(pa, f.name), (dict, list, set, tuple))


def test_summe_auf_ganze_euro_gerundet():
    """Sekundär-Disclosure (§9): die veröffentlichte Summe ist auf ganze Euro gerundet —
    kein Cent-genaues Differenzieren. 4 × 50,33 € = 201,32 € → 201 €."""
    pa = aggregiere(_abrechnung([5033, 5033, 5033, 5033])).fuer("x")
    assert pa.summe_cent == 201 * EUR     # 20132 Cent → 20100 Cent


# --------------------------------------------------------------------------- #
# Determinismus + Mehr-Posten
# --------------------------------------------------------------------------- #
def test_deterministisch():
    """Reine Funktion: gleiche Abrechnung ⇒ identische Aggregat-Sicht."""
    abr = _abrechnung([50 * EUR] * 4)
    assert aggregiere(abr) == aggregiere(abr)
    assert isinstance(aggregiere(abr), AggregatSicht)


def test_mehrere_posten_unabhaengig():
    """Jeder Posten wird unabhängig geschützt — der eine über, der andere unter der Schwelle."""
    personen = tuple(Person(id=f"p{i}", ist_oberadmin=(i == 0)) for i in range(4))
    bereit = (
        # Posten „voll": 4 Beitragende
        *(Bereitschaft(person_id=f"p{i}", posten_id="voll", roh_cent=10 * EUR) for i in range(4)),
        # Posten „klein": nur 2 Beitragende
        *(Bereitschaft(person_id=f"p{i}", posten_id="klein", roh_cent=10 * EUR) for i in range(2)),
    )
    snap = Snapshot(
        posten=(Posten(id="voll"), Posten(id="klein")),
        personen=personen,
        bereitschaften=bereit,
    )
    sicht = aggregiere(rechne(snap))
    assert sicht.fuer("voll").sichtbar is True
    assert sicht.fuer("voll").summe_cent == 40 * EUR
    assert sicht.fuer("klein").sichtbar is False
    assert sicht.fuer("klein").summe_cent is None


# --------------------------------------------------------------------------- #
# Property: das Schwellen-Gate hält über beliebige Gruppengrößen/Schwellen (I-S5)
# --------------------------------------------------------------------------- #
@given(
    n=st.integers(min_value=0, max_value=12),
    schwelle=st.integers(min_value=1, max_value=8),
)
def test_schwelle_gate_property(n, schwelle):
    """Für jede Gruppengröße n und Schwelle: sichtbar ⇔ n ≥ schwelle; unsichtbar ⇒ kein Wert."""
    pa = aggregiere(_abrechnung([50 * EUR] * n), schwelle=schwelle).fuer("x")
    assert pa.n_beitragende == n
    assert pa.sichtbar is (n >= schwelle)
    if pa.sichtbar:
        assert pa.summe_cent == n * 50 * EUR
        assert pa.wartetext is None
    else:
        assert pa.summe_cent is None
        assert pa.wartetext == WARTETEXT
