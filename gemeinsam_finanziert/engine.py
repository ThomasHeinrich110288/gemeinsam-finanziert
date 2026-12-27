"""Deterministic allocation in integer cents. See docs/BLUEPRINT.md §§5–7."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction

from gemeinsam_finanziert.primitive import groesste_reste


# --------------------------------------------------------------------------- #
# Eingabe — schlanker Snapshot (DB-/web-frei, Legacy §17)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Person:
    """Eine Person im Snapshot. `regler_cent` = Gesamt-Deckel (§6); None = kein Deckel.
    `ist_oberadmin` bleibt für frühere Aufrufer erhalten, ohne Rechenwirkung."""

    id: str
    regler_cent: int | None = None
    ist_oberadmin: bool = False


@dataclass(frozen=True)
class Posten:
    """Ein Geld-Posten. `K_cent` None ⇒ Phase A (nur sammeln), gesetzt ⇒ Phase B (Abrechnung,
    §4). K = 0 ist gültiges Phase-B-Ziel (§21: „niemand zahlt")."""

    id: str
    K_cent: int | None = None


@dataclass(frozen=True)
class Bereitschaft:
    """Roh-Bereitschaft einer Person auf einem Posten (vor Regler-Normierung, §4/§6).
    Genau eine je (person_id, posten_id) — wie im Datenmodell (§12).

    `buergschaft_cent` ist die hinterlegte **Bürgschafts-Höhe** (§7) — ein **separates**
    Versprechen „ich springe bis hierher ein, falls die Zusagen das Ziel nicht decken". Es wird
    **nicht** vom Gesamt-Regler skaliert (der Regler deckelt nur die Roh-Bereitschaft, §6); die
    Bürgschaft greift **nur in Phase B** (Posten mit `K`) und **nur bei Unterdeckung** (I-S10/§7).
    0 = keine Bürgschaft hinterlegt."""

    person_id: str
    posten_id: str
    roh_cent: int = 0
    buergschaft_cent: int = 0


@dataclass(frozen=True)
class Snapshot:
    """Eingabe-Snapshot der Abrechnung (alles, was `rechne` braucht)."""

    posten: tuple[Posten, ...] = ()
    personen: tuple[Person, ...] = ()
    bereitschaften: tuple[Bereitschaft, ...] = ()
    rundung_euro: int = 5  # §5 — Granularität ∈ {1, 5}, Default 5


# --------------------------------------------------------------------------- #
# Ausgabe — Abrechnungsstand je Posten (cent-genau, erklärbar)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PostenAbrechnung:
    """Abrechnungsstand eines Postens (Legacy §5/§7).

    `anteil_je_person` trägt in Phase B den **Bereitschafts-Anteil** jeder Person (Σ ≤ K, I-S2;
    `Anteil_i ≤ b_i`, I-S1) — die Bürgschaft ist hier **nicht** enthalten.
    `buergschaft_je_person` trägt zusätzlich, was jede:r aus der eigenen **Bürgschaft** beisteuert
    (nur Phase-B-Unterdeckung, §7); was eine Person **insgesamt** zahlt („Dein Beitrag") ist die
    Summe beider (die Web-Schicht addiert sie — die Bürgschaft ist ein **expliziter** Zusatz über
    die Bereitschaft hinaus, daher kein I-S1-Bruch). `buergschaft_wirksam_cent` = Σ davon (der
    Backstop, „davon Z € durch Bürgschaft abgesichert", §7). `luecke_cent` ist die **nach** der
    Bürgschaft noch offen ausgewiesene Unterdeckung (Fall 1, I-S3); volle Deckung (`B ≥ K`) ⇒
    Bürgschaft = 0, Lücke = 0."""

    posten_id: str
    K_cent: int | None  # None = Phase A
    phase: str  # "A" (kein K) | "B" (K gesetzt)
    summe_eff_cent: int  # B = Σ effektiver Bereitschaften auf diesem Posten
    ueberdeckung: bool  # B > K (nur Phase B)
    luecke_cent: int  # max(0, K − B − Bürgschaft) — nach Bürgschaft offene Lücke (Phase B); I-S3
    buergschaft_wirksam_cent: int = 0  # Σ wirksame Bürgschaft (Backstop, §7); 0 bei voller Deckung
    eff_je_person: dict[str, int] = field(default_factory=dict)  # effektive Bereitschaft je Person
    anteil_je_person: dict[str, int] = field(default_factory=dict)  # Bereitschafts-Anteil (Phase B); Σ ≤ K
    buergschaft_je_person: dict[str, int] = field(default_factory=dict)  # wirksame Bürgschaft je Bürge (§7)


@dataclass(frozen=True)
class Abrechnung:
    """Ausgabe der Engine über alle Posten."""

    posten: tuple[PostenAbrechnung, ...] = ()

    def fuer(self, posten_id: str) -> PostenAbrechnung | None:
        """PostenAbrechnung nach Posten-Kennung (oder None)."""
        for pa in self.posten:
            if pa.posten_id == posten_id:
                return pa
        return None


# --------------------------------------------------------------------------- #
# Schritt 0 — Regler-Normierung je Person (§6)
# --------------------------------------------------------------------------- #
def _normiere(snapshot: Snapshot) -> dict[tuple[str, str], int]:
    """Effektive Bereitschaft je (person_id, posten_id) nach dem Gesamt-Regler (§6).

    `eff = roh · min(1, Regler / Σroh)`: liegt der Regler über der Summe der Roh-Beträge
    der Person, passiert nichts; liegt er darunter, schrumpfen **alle** Posten der Person
    gleich anteilig — cent-genau über exaktes Fraction-Soll + Largest-Remainder
    (kein Float, kein Drift). Stabile Person-Reihenfolge ⇒ Determinismus (I-S9)."""
    regler = {p.id: p.regler_cent for p in snapshot.personen}
    je_person: dict[str, list[Bereitschaft]] = defaultdict(list)
    for b in snapshot.bereitschaften:
        je_person[b.person_id].append(b)

    eff: dict[tuple[str, str], int] = {}
    for pid in sorted(je_person):  # stabile Reihenfolge (Tie-Break, I-S9)
        bs = je_person[pid]
        roh = [b.roh_cent for b in bs]
        summe_roh = sum(roh)
        cap = regler.get(pid)
        if cap is not None and summe_roh > cap and summe_roh > 0:
            soll = [Fraction(r * cap, summe_roh) for r in roh]
            verteilt = groesste_reste(soll, cap)
        else:
            verteilt = roh
        for b, e in zip(bs, verteilt):
            eff[(pid, b.posten_id)] = e
    return eff


# --------------------------------------------------------------------------- #
def _verteile_ueberdeckung(eff_hier: dict[str, int], K: int, G: int) -> dict[str, int]:
    """Largest remainders with a hard cap for everyone, including administrators.

    Retry the entire allocation on a finer grid if exact settlement would
    otherwise fail. At one cent each nonintegral quota can always round up
    within its integer pledge. Ties use stable person IDs.
    """
    total = sum(eff_hier.values())
    for step in (G, 100, 1) if G == 500 else (100, 1):
        if K % step:
            continue
        parts = {}
        candidates = []
        for pid, pledge in eff_hier.items():
            units, remainder = divmod(K * pledge, total * step)
            parts[pid] = units * step
            if remainder and parts[pid] + step <= pledge:
                candidates.append((-remainder, pid))
        missing = (K - sum(parts.values())) // step
        if missing <= len(candidates):
            for _, pid in sorted(candidates)[:missing]:
                parts[pid] += step
            return parts
    raise AssertionError("Cent allocation must be feasible")


def _round(offers: dict[str, int], need: int, step: int) -> dict[str, int]:
    """One allocation rule for both pledges and guarantees."""
    if need <= 0:
        return {}
    if sum(offers.values()) <= need:
        return {key: cents for key, cents in offers.items() if cents}
    shares = _verteile_ueberdeckung(offers, need, step)
    return {key: cents for key, cents in shares.items() if cents}


# --------------------------------------------------------------------------- #
# Hauptfunktion — Abrechnung über alle Posten
# --------------------------------------------------------------------------- #
def _validate(snapshot: Snapshot) -> None:
    def valid(value):
        return type(value) is int and value >= 0

    people = {p.id for p in snapshot.personen}
    items = {p.id for p in snapshot.posten}
    if (len(people) != len(snapshot.personen) or len(items) != len(snapshot.posten)
            or any(not isinstance(key, str) or not key for key in people | items)):
        raise ValueError("Expected distinct non-empty identifiers")
    if not valid(snapshot.rundung_euro) or snapshot.rundung_euro not in (1, 5):
        raise ValueError("Expected a 1 or 5 euro grid")
    if any(p.K_cent is not None and not valid(p.K_cent) for p in snapshot.posten):
        raise ValueError("Invalid target")
    if any(p.regler_cent is not None and not valid(p.regler_cent) for p in snapshot.personen):
        raise ValueError("Invalid cap")
    seen = set()
    for b in snapshot.bereitschaften:
        key = (b.person_id, b.posten_id)
        if key in seen or b.person_id not in people or b.posten_id not in items:
            raise ValueError("Duplicate or unknown pledge reference")
        if not valid(b.roh_cent) or not valid(b.buergschaft_cent):
            raise ValueError("Expected non-negative integer cents")
        seen.add(key)


def rechne(snapshot: Snapshot) -> Abrechnung:
    """Berechnet je Posten die Abrechnung (Phase B) bzw. die laufende Summe (Phase A) aus
    dem Snapshot (Legacy §5/§6). Reine, deterministische Funktion (I-S9).

    Der Gesamt-Regler wirkt **über alle Posten** einer Person (§6), daher rechnet die
    Engine über den ganzen Snapshot statt je Posten einzeln. Posten settlen ansonsten
    **unabhängig** — keine Priorität, keine Kaskade (§6/I-S7).
    """
    _validate(snapshot)
    eff = _normiere(snapshot)  # Schritt 0
    G = snapshot.rundung_euro * 100  # Granularität in Cent (§5)

    ergebnisse: list[PostenAbrechnung] = []
    for posten in snapshot.posten:
        eff_hier = {
            b.person_id: eff[(b.person_id, posten.id)]
            for b in snapshot.bereitschaften
            if b.posten_id == posten.id
        }
        B = sum(eff_hier.values())
        K = posten.K_cent

        if K is None:  # Phase A — nur sammeln, keine Abrechnung, keine Bürgschaft (§4/I-S10)
            ergebnisse.append(
                PostenAbrechnung(
                    posten_id=posten.id,
                    K_cent=None,
                    phase="A",
                    summe_eff_cent=B,
                    ueberdeckung=False,
                    luecke_cent=0,
                    eff_je_person=dict(eff_hier),
                    anteil_je_person={},
                )
            )
            continue

        # Phase B: first ordinary pledges, then guarantees on the gap alone.
        anteil = _round(eff_hier, K, G)
        luecke_roh = K - sum(anteil.values())
        hoehen = {
            b.person_id: min(b.buergschaft_cent, K)
            for b in snapshot.bereitschaften
            if b.posten_id == posten.id and b.buergschaft_cent > 0
        }
        buergschaft_je_person = _round(hoehen, luecke_roh, G)
        buergschaft_wirksam = sum(buergschaft_je_person.values())
        luecke = luecke_roh - buergschaft_wirksam
        ueber = B > K

        ergebnisse.append(
            PostenAbrechnung(
                posten_id=posten.id,
                K_cent=K,
                phase="B",
                summe_eff_cent=B,
                ueberdeckung=ueber,
                luecke_cent=luecke,
                buergschaft_wirksam_cent=buergschaft_wirksam,
                eff_je_person=dict(eff_hier),
                # nur tatsächlich zu zahlende Beträge ausweisen (0 € = nicht in der Liste)
                anteil_je_person=anteil,
                buergschaft_je_person=buergschaft_je_person,
            )
        )
    return Abrechnung(posten=tuple(ergebnisse))
