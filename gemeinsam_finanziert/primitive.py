"""Reine Geld-Primitive — die zwei mathematischen Bausteine der Abrechnung.

Beide Funktionen sind **rein, deterministisch und seiteneffektfrei** (kein DB-/Web-Import)
und rechnen **ohne Float**: exakte Rationalzahlen (`fractions.Fraction`) als Soll, ganze
Cent (`int`) als Ergebnis. Sie werden von `engine.py` benutzt (Legacy §5/§7).

- `groesste_reste` — Largest-Remainder (Hamilton): teilt eine Summe exakt auf, möglichst
  nahe an rationalen Soll-Anteilen. Der Baustein hinter jeder fairen Cent-Aufteilung.
- `verbuergt_wirksam` — wirksame Bürgschaft gegen eine Deckungs-Lücke: proportionale zweite Runde,
  je Bürge an der eigenen Höhe gedeckelt, insgesamt an der Lücke (Legacy §7).
"""

from __future__ import annotations

from fractions import Fraction


def groesste_reste(soll: list[Fraction], summe: int) -> list[int]:
    """Largest-Remainder (Hamilton): verteilt `summe` Cent exakt auf len(soll)
    Positionen, möglichst nahe an den rationalen Soll-Anteilen `soll`.

    Voraussetzung der Aufrufer: `sum(soll) == summe` (exakt, als `Fraction`). Dann
    gilt `floor(soll_i) <= Ergebnis_i <= ceil(soll_i)` und `Σ Ergebnis == summe`.
    Kein Float, kein Negativ-Rest-Pflaster: der Rest ist per Konstruktion in `[0, n]`.
    Tie-Break der Restverteilung: kleinerer Index zuerst — die Aufrufer ordnen ihre
    Listen nach stabiler Personen-Kennung, damit das Ergebnis deterministisch ist (I-S9).
    """
    n = len(soll)
    if n == 0:
        return []
    # Fraction-Floor: floor(p/q) == p // q (Python-Floor-Division, auch für 0).
    floors = [s.numerator // s.denominator for s in soll]
    rest = summe - sum(floors)
    assert 0 <= rest <= n, f"Largest-Remainder-Rest {rest} außerhalb [0,{n}] (Σsoll != summe?)"
    if rest:
        # die `rest` Cent an die größten Nachkommareste; Gleichstand -> kleinerer Index.
        ordnung = sorted(range(n), key=lambda i: (soll[i] - floors[i], -i), reverse=True)
        for k in range(rest):
            floors[ordnung[k]] += 1
    return floors


def verbuergt_wirksam(luecke: Fraction, hoehen: list[int]) -> Fraction:
    """Total available for round two, before apportioning it to individuals."""
    return max(Fraction(0), min(luecke, Fraction(sum(hoehen))))
