"""Geschütztes Aggregat (Legacy §9).

Verdichtet die Abrechnung (`engine.rechne`) zu der **einzigen** öffentlich sichtbaren
Größe je Posten: der **laufenden Summe der Bereitschaften** — aber erst ab einer
**Schwelle** (Default 4 Beitragende, §9) sichtbar; darunter ein **Wartetext** statt
eines Werts (Kleingruppen-Schutz, **I-S5**). Keine Namen, keine Einzelbeträge — für
niemanden, auch Oberadmin/Verantwortliche nicht (**I-S4**).

**Reine Funktion** über dem Engine-Ergebnis (DB-/web-frei wie die Engine, §17): die
Web-Schicht (`web.py`) verkettet DB → Snapshot → `rechne` → `aggregiere`. Einzige Quelle
der effektiven Beträge bleibt die Engine (kein zweiter Rechenweg).

Schwelle und Rundung begrenzen Rückschlüsse. Beobachtete Änderungen, einzelne
Bürgschaften und Zusatzwissen können trotzdem Beträge erkennen lassen.
"""

from __future__ import annotations

from dataclasses import dataclass

from gemeinsam_finanziert.engine import Abrechnung

# §9 — exakter Wortlaut des Wartetexts (zentral, damit Templates ihn nicht duplizieren, §16).
WARTETEXT = (
    "Wir warten mit dem Anzeigen der bereits geteilten Zusagen noch, bis mehrere Menschen "
    "ihre Bereitschaft erklärt haben."
)

SCHWELLE_DEFAULT = 4  # §9 — ab so vielen Beitragenden wird die Summe gezeigt
_RUNDUNG_CENT = 100   # veröffentlichte Summe auf ganze Euro runden (Sekundär-Disclosure, §9/§16)


@dataclass(frozen=True)
class PostenAggregat:
    """Die geschützte Aggregat-Sicht eines Postens (§9).

    Trägt **bewusst** keine Zeitstempel und keine personen-aufgelösten Beträge — nur die
    aggregierte (gerundete) Summe und ob sie sichtbar ist. `summe_cent` ist `None`, solange
    `n_beitragende < schwelle` (dann steht `wartetext`); ab der Schwelle die gerundete Summe."""

    posten_id: str
    n_beitragende: int        # distinkte Beitragende (effektive Bereitschaft > 0) — Schwellen-Gate
    sichtbar: bool            # n_beitragende >= schwelle (I-S5)
    summe_cent: int | None    # gerundete laufende Summe; None solange unter der Schwelle (I-S5)
    wartetext: str | None     # §9-Wartetext, gesetzt genau dann, wenn nicht sichtbar


@dataclass(frozen=True)
class AggregatSicht:
    """Das geschützte Aggregat über alle Posten (§9). Schwelle mitgeführt für die Anzeige."""

    posten: tuple[PostenAggregat, ...] = ()
    schwelle: int = SCHWELLE_DEFAULT

    def fuer(self, posten_id: str) -> PostenAggregat | None:
        """PostenAggregat nach Posten-Kennung (oder None)."""
        for pa in self.posten:
            if pa.posten_id == posten_id:
                return pa
        return None


def _runde(cent: int, granularitaet_cent: int) -> int:
    """Ganzzahlig auf die Granularität runden (HALF_UP, kein Float)."""
    if granularitaet_cent <= 1:
        return cent
    return (cent + granularitaet_cent // 2) // granularitaet_cent * granularitaet_cent


def deckung_gerundet(
    K_cent: int,
    luecke_cent: int,
    buergschaft_wirksam_cent: int,
    aggregat_rundung_cent: int = _RUNDUNG_CENT,
) -> tuple[int, int, int]:
    """Die **abgeleiteten** öffentlichen Deckungs-Zahlen eines Phase-B-Postens, vergröbert auf
    die Aggregat-Granularität (Sekundär-Disclosure-Maßnahme 3, §9/I-S5).

    Cent-genau wären sie ein Umgehungsweg um die gerundete Summe: `gedeckt − Bürgschaft` ergäbe
    B auf den Cent, und jede Einzel-Änderung wäre cent-genau beobachtbar. Darum:
    - **Lücke aufgerundet** (eine echte Lücke wird nie versteckt — `0` nur bei echter `0`,
      damit die „voll gedeckt"-Feier nicht lügt), gedeckelt auf K;
    - **gedeckt = K − Lücke** (die angezeigte Identität „gedeckt + fehlt = K" bleibt exakt;
      K selbst ist öffentlich);
    - **Bürgschaft abgerundet** (kein Über-Versprechen der Absicherung).
    Rückgabe: `(gedeckt_cent, luecke_cent, buergschaft_wirksam_cent)`."""
    g = max(1, aggregat_rundung_cent)
    luecke = min(-(-luecke_cent // g) * g, K_cent)  # aufrunden, höchstens K
    buerg = buergschaft_wirksam_cent // g * g
    return K_cent - luecke, luecke, buerg


def aggregiere(
    abrechnung: Abrechnung,
    schwelle: int = SCHWELLE_DEFAULT,
    aggregat_rundung_cent: int = _RUNDUNG_CENT,
) -> AggregatSicht:
    """Verdichtet die Engine-Abrechnung zur geschützten Aggregat-Sicht (§9).

    Je Posten: `n_beitragende` = Personen mit **effektiver** Bereitschaft > 0 (nach dem
    Gesamt-Regler, §6 — konservativ: wer effektiv 0 beiträgt, zählt nicht zur Schwelle).
    Unter `schwelle` ⇒ Wartetext, kein Wert (**I-S5**); ab `schwelle` ⇒ gerundete Summe.

    Gilt für Phase A **und** B (die laufende Summe ist in beiden Phasen die öffentliche Größe);
    der eigene Anteil (Phase B) ist **persönlich** und gehört nicht ins Aggregat (**I-S4**)."""
    sichten: list[PostenAggregat] = []
    for pa in abrechnung.posten:
        n = sum(1 for c in pa.eff_je_person.values() if c > 0)
        if n < schwelle:
            sichten.append(
                PostenAggregat(
                    posten_id=pa.posten_id,
                    n_beitragende=n,
                    sichtbar=False,
                    summe_cent=None,
                    wartetext=WARTETEXT,
                )
            )
        else:
            sichten.append(
                PostenAggregat(
                    posten_id=pa.posten_id,
                    n_beitragende=n,
                    sichtbar=True,
                    summe_cent=_runde(pa.summe_eff_cent, aggregat_rundung_cent),
                    wartetext=None,
                )
            )
    return AggregatSicht(posten=tuple(sichten), schwelle=schwelle)
