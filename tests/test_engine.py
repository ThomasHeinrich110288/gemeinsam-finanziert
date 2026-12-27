"""Tests der reinen Abrechnungs-Engine
(`gemeinsam_finanziert/engine.py`, Kanon `docs/BAUPLAN.md` §5/§6).

Testgetrieben gegen die Invarianten I-S1…I-S9 (§13):
- **I-S1** je Person ≤ effektive Bereitschaft einschließlich Oberadmin.
- **I-S2** Σ Anteil ≤ K (nie mehr verteilt als das Ziel).
- **I-S3** Unterdeckung ⇒ Lücke `K − B` offen ausgewiesen (die Bürgschaft füllt sie erst
  in Phase B — test_buergschaft.py).
- **I-S7** Gesamt-Regler skaliert alle Posten einer Person proportional (`eff = roh·min(1, R/Σroh)`).
- **I-S8** Rundung auf ganze/5 €; bei Bedarf bis auf Cent ⇒ Σ = K exakt.
- **I-S9** Determinismus — gleicher Snapshot ⇒ identisches Ergebnis (kein Zufall).

I-S4/I-S5/I-S6 (nur eigener Anteil sichtbar · Kleingruppen-Schwelle · Wer darf K setzen) sind
**Anzeige-/Zugriffs**-Invarianten der Web-/Aggregat-Schicht und werden dort getestet
(test_zugang/test_aggregat/test_web), nicht in der reinen Engine. I-S10 (Bürgschaft nur
Phase B) prüft test_buergschaft.py.

Betraege durchgehend in **Cent** (`int`, kein Float), wie das Datenmodell (§12)."""

from __future__ import annotations

from fractions import Fraction

from hypothesis import given, settings
from hypothesis import strategies as st

from gemeinsam_finanziert.engine import (
    Abrechnung,
    Bereitschaft,
    Person,
    Posten,
    Snapshot,
    rechne,
)

EUR = 100  # 1 € = 100 Cent


def _ein_posten(betraege_cent, K_cent, oberadmin_index=0, rundung_euro=5):
    """Snapshot mit genau einem Posten „x" und je Person eine Roh-Bereitschaft (kein Regler,
    also eff = roh). `oberadmin_index` variiert die Rolle ohne Einfluss auf Anteile."""
    personen = tuple(
        Person(id=f"p{i}", ist_oberadmin=(i == oberadmin_index))
        for i in range(len(betraege_cent))
    )
    bereit = tuple(
        Bereitschaft(person_id=f"p{i}", posten_id="x", roh_cent=c)
        for i, c in enumerate(betraege_cent)
    )
    return Snapshot(
        posten=(Posten(id="x", K_cent=K_cent),),
        personen=personen,
        bereitschaften=bereit,
        rundung_euro=rundung_euro,
    )


# --------------------------------------------------------------------------- #
# Fall 2 — Überdeckung: Σ = K exakt, kaufmännisch gerundet (Largest-Remainder
# auf dem Raster); bei Bedarf bis auf Cent (I-S8, I-S1)
# REVIDIERT 2026-06-23: zuvor trug der/die Oberadmin die GANZE Abrundungssumme
# (konnte über die eigene Bereitschaft steigen); jetzt rundet jede:r kaufmännisch.
# --------------------------------------------------------------------------- #
def test_ueberdeckung_summe_exakt_K_kaufmaennisch_gerundet():
    """3 × 50 € auf K=100 €, Rundung 5 €: a_i = 33,33 € → kaufmännisch auf das 5-€-Raster.
    Die 2 fehlenden 5-€-Schritte (Σ abgerundet 90 € → 100 €) gehen an die größten Reste; bei
    gleichen Resten nach id: p0, p1 → 35 €, p2 (Oberadmin) bleibt bei 30 €. Σ = 100 € exakt.
    Der/die Oberadmin trägt **nicht mehr** als den eigenen fairen Anteil (≤ Bereitschaft)."""
    pa = rechne(_ein_posten([50 * EUR, 50 * EUR, 50 * EUR], 100 * EUR, oberadmin_index=2)).fuer("x")
    assert pa.ueberdeckung is True
    assert pa.anteil_je_person == {"p0": 35 * EUR, "p1": 35 * EUR, "p2": 30 * EUR}
    assert sum(pa.anteil_je_person.values()) == 100 * EUR  # I-S8 Σ = K exakt
    assert pa.anteil_je_person["p2"] <= pa.eff_je_person["p2"]  # Oberadmin jetzt ≤ Bereitschaft
    assert pa.luecke_cent == 0


def test_groesster_rest_rundet_auf():
    """Rundung 5 €: p0 (Teilnehmer) 70 €, p1 (Oberadmin) 50 €, K=100 €. B=120 € > K ⇒
    a_p0 = 58,33 € → base 55 €, a_p1 = 41,67 € → base 40 €; ein 5-€-Schritt fehlt (Σ base 95 €)
    und geht an den größten Rest (p0: 58,33−55 > p1: 41,67−40) → p0 = 60 €, Oberadmin p1 = 40 €.
    Σ = 100 €. p0 glatt ≤ 70 €; der/die Oberadmin zahlt den eigenen Anteil, nicht den ganzen Rest."""
    pa = rechne(_ein_posten([70 * EUR, 50 * EUR], 100 * EUR, oberadmin_index=1)).fuer("x")
    assert pa.anteil_je_person == {"p0": 60 * EUR, "p1": 40 * EUR}
    assert sum(pa.anteil_je_person.values()) == 100 * EUR
    assert pa.anteil_je_person["p0"] % (5 * EUR) == 0  # glatt auf 5 €
    assert pa.anteil_je_person["p1"] <= pa.eff_je_person["p1"]  # Oberadmin ≤ Bereitschaft


def test_oberadmin_ohne_eigene_bereitschaft_zahlt_null():
    """§21 (revidiert): Oberadmin ohne eigene Bereitschaft trägt keinen Rest.
    3 Teilnehmer je 50 € (K=100 €, Rundung 5 €): base je 30 €, die 2 fehlenden 5-€-Schritte gehen
    an p0, p1 (größte Reste nach id) → 35 €; K ist glatt auf 5 € ⇒ Sub-Rest 0 ⇒ Oberadmin zahlt 0
    (taucht als 0 € nicht in der Liste auf). Σ = 100 €. (Früher trug der/die Oberadmin hier 10 €.)"""
    personen = (
        Person(id="p0"),
        Person(id="p1"),
        Person(id="p2"),
        Person(id="admin", ist_oberadmin=True),  # keine Bereitschaft
    )
    bereit = tuple(
        Bereitschaft(person_id=f"p{i}", posten_id="x", roh_cent=50 * EUR) for i in range(3)
    )
    snap = Snapshot(posten=(Posten(id="x", K_cent=100 * EUR),), personen=personen, bereitschaften=bereit)
    pa = rechne(snap).fuer("x")
    assert pa.anteil_je_person == {"p0": 35 * EUR, "p1": 35 * EUR, "p2": 30 * EUR}
    assert "admin" not in pa.anteil_je_person  # 0 € — nicht in der Liste
    assert sum(pa.anteil_je_person.values()) == 100 * EUR


def test_rundung_ganze_euro_statt_5():
    """Rundung 1 € (RUNDUNG_EURO=1): 3 × 50 € auf K=100 € → a_i = 33,33 € → base 33 €; ein
    1-€-Schritt fehlt (Σ base 99 €) und geht an den größten Rest (alle gleich → p0 nach id) →
    p0 = 34 €, p1 = p2 (Oberadmin) = 33 €. Σ = 100 €; alle auf ganze Euro."""
    pa = rechne(_ein_posten([50 * EUR, 50 * EUR, 50 * EUR], 100 * EUR, oberadmin_index=2, rundung_euro=1)).fuer("x")
    assert pa.anteil_je_person == {"p0": 34 * EUR, "p1": 33 * EUR, "p2": 33 * EUR}
    assert sum(pa.anteil_je_person.values()) == 100 * EUR


def test_einzelner_voll_geber_ist_ueberdeckung_zahlt_K():
    """Ein einzelner Geber mit mehr als K: B > K ⇒ Überdeckung. Ist er Oberadmin, zahlt er K;
    sonst abgerundet + (fehlender) Oberadmin — hier Geber = Oberadmin, also genau K."""
    pa = rechne(_ein_posten([150 * EUR], 100 * EUR, oberadmin_index=0)).fuer("x")
    assert pa.anteil_je_person == {"p0": 100 * EUR}
    assert pa.ueberdeckung is True


# --------------------------------------------------------------------------- #
# Fall 1 — Unterdeckung: jede:r zahlt voll, Lücke offen (I-S3)
# --------------------------------------------------------------------------- #
def test_unterdeckung_jede_zahlt_voll_luecke_offen():
    """B = 50 € ≤ K = 100 €: jede:r zahlt die volle Bereitschaft; Lücke 50 € offen (I-S3).
    Keine Abbuchung über die Zusage hinaus, kein Rundungsrest (Bürgschaft: test_buergschaft)."""
    pa = rechne(_ein_posten([30 * EUR, 20 * EUR], 100 * EUR, oberadmin_index=1)).fuer("x")
    assert pa.ueberdeckung is False
    assert pa.anteil_je_person == {"p0": 30 * EUR, "p1": 20 * EUR}
    assert pa.luecke_cent == 50 * EUR  # I-S3 offene Lücke
    assert sum(pa.anteil_je_person.values()) == 50 * EUR


def test_genau_gedeckt_keine_luecke_keine_ueberdeckung():
    """B = K exakt (Grenzfall B ≤ K): jede:r zahlt voll, Σ = K, Lücke 0, keine Überdeckung."""
    pa = rechne(_ein_posten([60 * EUR, 40 * EUR], 100 * EUR, oberadmin_index=1)).fuer("x")
    assert pa.ueberdeckung is False
    assert pa.luecke_cent == 0
    assert sum(pa.anteil_je_person.values()) == 100 * EUR


# --------------------------------------------------------------------------- #
# Edge-Cases (§21) — K=0, B=0 bei K>0, Phase A, Regler=0
# --------------------------------------------------------------------------- #
def test_K_null_niemand_zahlt():
    """§21: K = 0 (Phase B) ⇒ niemand zahlt; Anteile leer, Σ = 0."""
    pa = rechne(_ein_posten([50 * EUR, 50 * EUR], 0, oberadmin_index=0)).fuer("x")
    assert pa.phase == "B"
    assert pa.anteil_je_person == {}
    assert sum(pa.anteil_je_person.values()) == 0


def test_keine_beitragenden_keine_division_durch_null():
    """§21: B = 0 bei K > 0 ⇒ keine Division durch 0; volle Lücke offen, keine Anteile."""
    personen = (Person(id="admin", ist_oberadmin=True),)
    snap = Snapshot(posten=(Posten(id="x", K_cent=100 * EUR),), personen=personen, bereitschaften=())
    pa = rechne(snap).fuer("x")
    assert pa.summe_eff_cent == 0
    assert pa.luecke_cent == 100 * EUR
    assert pa.anteil_je_person == {}


def test_phase_A_kein_K_keine_abrechnung_aber_summe():
    """Posten ohne K (Phase A): keine Abrechnung, aber laufende Summe B sichtbar (§4)."""
    pa = rechne(_ein_posten([30 * EUR, 20 * EUR], None)).fuer("x")
    assert pa.phase == "A"
    assert pa.K_cent is None
    assert pa.anteil_je_person == {}
    assert pa.summe_eff_cent == 50 * EUR


def test_bereitschaft_null_ist_rueckzug():
    """§21: Bereitschaft 0 zulässig (= Rückzug) — zählt 0 €, taucht nicht in den Anteilen auf."""
    pa = rechne(_ein_posten([0, 100 * EUR], 60 * EUR, oberadmin_index=1)).fuer("x")
    # B = 100 € > 60 €: Überdeckung; p0 (0 €) zahlt 0 und ist nicht in der Liste.
    assert "p0" not in pa.anteil_je_person
    assert sum(pa.anteil_je_person.values()) == 60 * EUR


# --------------------------------------------------------------------------- #
# Schritt 0 — Gesamt-Regler skaliert proportional über alle Posten (I-S7)
# --------------------------------------------------------------------------- #
def test_regler_skaliert_alle_posten_proportional():
    """§6/I-S7: 15 € + 30 € (Σ 45 €) bei Regler 30 € → 10 € + 20 € (alle Posten gleich anteilig)."""
    snap = Snapshot(
        posten=(Posten(id="a", K_cent=None), Posten(id="b", K_cent=None)),
        personen=(Person(id="p", regler_cent=30 * EUR),),
        bereitschaften=(
            Bereitschaft(person_id="p", posten_id="a", roh_cent=15 * EUR),
            Bereitschaft(person_id="p", posten_id="b", roh_cent=30 * EUR),
        ),
    )
    abr = rechne(snap)
    assert abr.fuer("a").eff_je_person["p"] == 10 * EUR
    assert abr.fuer("b").eff_je_person["p"] == 20 * EUR


def test_regler_ueber_summe_aendert_nichts():
    """Regler über der Summe ⇒ `min(1, …) = 1`, nichts wird skaliert."""
    snap = Snapshot(
        posten=(Posten(id="a", K_cent=None),),
        personen=(Person(id="p", regler_cent=1000 * EUR),),
        bereitschaften=(Bereitschaft(person_id="p", posten_id="a", roh_cent=40 * EUR),),
    )
    assert rechne(snap).fuer("a").eff_je_person["p"] == 40 * EUR


def test_regler_null_alle_effektiv_null():
    """§21: Regler = 0 ⇒ alle effektiven Beträge 0 (wie „nichts zugesagt")."""
    snap = Snapshot(
        posten=(Posten(id="a", K_cent=None), Posten(id="b", K_cent=None)),
        personen=(Person(id="p", regler_cent=0),),
        bereitschaften=(
            Bereitschaft(person_id="p", posten_id="a", roh_cent=15 * EUR),
            Bereitschaft(person_id="p", posten_id="b", roh_cent=30 * EUR),
        ),
    )
    abr = rechne(snap)
    assert abr.fuer("a").eff_je_person["p"] == 0
    assert abr.fuer("b").eff_je_person["p"] == 0


# --------------------------------------------------------------------------- #
# Property-Tests (Hypothesis) — Invarianten über zufälligen Szenarien
# --------------------------------------------------------------------------- #
@settings(max_examples=400)
@given(
    betraege=st.lists(st.integers(min_value=0, max_value=50000), min_size=1, max_size=8),
    K=st.integers(min_value=0, max_value=50000),
    rundung=st.sampled_from([1, 5]),
)
def test_property_ein_posten_invarianten(betraege, K, rundung):
    """[I-S1, I-S2, I-S3, I-S8] Ein Posten, p0 = Oberadmin. Über-/Unterdeckung-Fallunterscheidung;
    Σ ≤ K immer, Σ = K bei Überdeckung, alle ≤ Bereitschaft, Lücke offen."""
    pa = rechne(_ein_posten(betraege, K, oberadmin_index=0, rundung_euro=rundung)).fuer("x")
    B = sum(betraege)
    G = rundung * EUR
    summe = sum(pa.anteil_je_person.values())

    assert summe <= K  # I-S2: nie mehr als das Ziel
    for pid, c in pa.anteil_je_person.items():
        assert c <= pa.eff_je_person.get(pid, 0)  # I-S1: ≤ eigene Bereitschaft

    if B > K:
        assert pa.ueberdeckung is True
        assert summe == K  # I-S8: Σ = K exakt
        assert pa.luecke_cent == 0
        assert pa == rechne(_ein_posten(betraege, K, oberadmin_index=None, rundung_euro=rundung)).fuer("x")
    else:
        assert pa.ueberdeckung is False
        assert summe == B  # Unterdeckung: jede:r zahlt voll
        assert pa.luecke_cent == K - B  # I-S3: offene Lücke


@settings(max_examples=300)
@given(
    roh=st.lists(st.integers(min_value=0, max_value=30000), min_size=1, max_size=6),
    regler=st.integers(min_value=0, max_value=30000),
)
def test_property_regler_obergrenze(roh, regler):
    """[I-S7] Σ der effektiven Bereitschaften einer Person über alle Posten = min(Σroh, Regler),
    cent-genau (kein Float-Drift); je Posten proportional skaliert."""
    posten = tuple(Posten(id=f"x{i}", K_cent=None) for i in range(len(roh)))
    bereit = tuple(
        Bereitschaft(person_id="p", posten_id=f"x{i}", roh_cent=r) for i, r in enumerate(roh)
    )
    snap = Snapshot(posten=posten, personen=(Person(id="p", regler_cent=regler),), bereitschaften=bereit)
    abr = rechne(snap)
    eff_gesamt = sum(pa.eff_je_person.get("p", 0) for pa in abr.posten)
    assert eff_gesamt == min(sum(roh), regler)


@settings(max_examples=200)
@given(
    betraege=st.lists(st.integers(min_value=0, max_value=50000), min_size=1, max_size=8),
    K=st.integers(min_value=0, max_value=50000),
    rundung=st.sampled_from([1, 5]),
)
def test_property_determinismus(betraege, K, rundung):
    """[I-S9] Gleicher Snapshot ⇒ identisches Ergebnis (kein Zufall, reproduzierbar)."""
    snap = _ein_posten(betraege, K, oberadmin_index=0, rundung_euro=rundung)
    assert rechne(snap) == rechne(snap)


@settings(max_examples=300)
@given(
    eff=st.lists(st.integers(min_value=0, max_value=50000), min_size=2, max_size=8),
    K=st.integers(min_value=1, max_value=50000),
    rundung=st.sampled_from([1, 5]),
)
def test_property_kaufmaennisch_benachbarter_rasterpunkt(eff, K, rundung):
    """Each result must be a neighbouring quota on the coarsest feasible grid."""
    if sum(eff) <= K:
        return  # nur Überdeckung prüfen
    snap = _ein_posten(eff, K, oberadmin_index=0, rundung_euro=rundung)
    pa = rechne(snap).fuer("x")
    B = sum(eff)
    for G in sorted({rundung * EUR, EUR, 1}, reverse=True):
        quotas = [Fraction(K * e, B * G) for e in eff]
        maximum = sum(min(e // G, -(-q // 1)) * G for e, q in zip(eff, quotas))
        if not K % G and maximum >= K:
            break

    assert sum(pa.anteil_je_person.values()) == K  # I-S8 Σ = K exakt
    for i, e in enumerate(eff):
        c = pa.anteil_je_person.get(f"p{i}", 0)
        base = (Fraction(K * e, B) // G) * G  # ⌊a_i/G⌋·G
        assert c in (base, base + G)  # benachbarter Rasterpunkt (kaufmännisch)
        assert c % G == 0  # glatt auf die Granularität
        assert c <= e  # I-S1: nie über die eigene Bereitschaft


# --------------------------------------------------------------------------- #
# Mehrere Posten settlen unabhängig (kein Quer-Effekt außer Regler) — I-S7
# --------------------------------------------------------------------------- #
def test_posten_settlen_unabhaengig_ohne_regler():
    """Ohne Regler settlet jeder Posten völlig unabhängig (keine Priorität/Kaskade, §6)."""
    snap = Snapshot(
        posten=(Posten(id="a", K_cent=100 * EUR), Posten(id="b", K_cent=80 * EUR)),
        personen=(Person(id="p0", ist_oberadmin=True), Person(id="p1")),
        bereitschaften=(
            Bereitschaft(person_id="p0", posten_id="a", roh_cent=80 * EUR),
            Bereitschaft(person_id="p1", posten_id="a", roh_cent=80 * EUR),
            Bereitschaft(person_id="p1", posten_id="b", roh_cent=40 * EUR),
        ),
    )
    abr = rechne(snap)
    # Posten a: B=160 € > 100 € Überdeckung; Posten b: B=40 € ≤ 80 € Unterdeckung (Lücke 40 €).
    assert abr.fuer("a").ueberdeckung is True
    assert sum(abr.fuer("a").anteil_je_person.values()) == 100 * EUR
    assert abr.fuer("b").ueberdeckung is False
    assert abr.fuer("b").luecke_cent == 40 * EUR


def test_abrechnung_ist_dataclass_vergleichbar():
    """Strukturelle Gleichheit der Ausgabe (Basis Determinismus-Property)."""
    snap = _ein_posten([50 * EUR, 50 * EUR], 80 * EUR, oberadmin_index=0)
    assert isinstance(rechne(snap), Abrechnung)
    assert rechne(snap) == rechne(snap)


def test_small_pledges_do_not_charge_the_administrator():
    pa = rechne(_ein_posten([0, 400, 400, 400, 400], 1500)).fuer("x")
    assert pa.anteil_je_person == {"p1": 400, "p2": 400, "p3": 400, "p4": 300}
    pa = rechne(_ein_posten([0, 400, 400, 400, 400], 1501)).fuer("x")
    assert pa.anteil_je_person == {"p1": 376, "p2": 375, "p3": 375, "p4": 375}
