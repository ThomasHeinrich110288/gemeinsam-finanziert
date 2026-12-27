"""Web-Sicht — DB → Snapshot → Engine → Aggregat.

Die **eine** Verkettung, die die `aggregat.py`-Doku ankündigt: lädt den DB-Zustand, baut den
reinen Engine-`Snapshot`, ruft `engine.rechne` und `aggregat.aggregiere` und verdichtet das
Ergebnis zu **Anzeige-Sichten** je Posten. Die Engine/das Aggregat bleiben rein (DB-/web-frei,
Legacy §17); hier lebt der einzige DB-Bezug der Rechen-Strecke.

**I-S4 strukturell.** Die `PostenSicht` trägt **nur** den **eigenen** Anteil (eine Skalar-Zahl,
`mein_anteil_cent`) und das **geschützte Aggregat** (Summe/Wartetext, ohne Personenbezug). Die
volle `anteil_je_person`-Abbildung der Engine — die *alle* Anteile kennt — wird **nie** an ein
Template gereicht. So sind fremde Einzelbeträge nicht nur „nicht angezeigt", sondern erreichen
die Schablone gar nicht erst (§9).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlmodel import Session, select

from gemeinsam_finanziert import aggregat as A
from gemeinsam_finanziert import engine as E
from gemeinsam_finanziert import zugang as Z
from gemeinsam_finanziert.models import Bereitschaft, Posten, Projekt, Rolle, Seite, Zugang


# --------------------------------------------------------------------------- #
# Anzeige-Sichten (genau das, was die Templates sehen dürfen — I-S4)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PostenSicht:
    """Was eine Person über **einen** Posten sehen darf (§9/§10).

    `phase` "A" = nur sammeln, "B" = Abrechnung läuft (§4). `summe_cent`/`wartetext` sind das
    geschützte Aggregat (§9, ab Schwelle sichtbar). `mein_anteil_cent` ist die **eigene** Zahl
    (Phase B; `None` in Phase A) — nie die Anteile anderer (I-S4). `meine_bereitschaft_cent`
    füllt das Eingabefeld vor. `darf_ziel_setzen` blendet die K-Aktion ein (I-S6, serverseitig
    zusätzlich geprüft)."""

    id: int
    titel: str
    phase: str                      # "A" | "B"
    K_cent: int | None              # gesetztes Ziel (Phase B) oder None
    summe_cent: int | None          # geschütztes Aggregat: Summe (None unter Schwelle)
    wartetext: str | None           # §9-Wartetext, gesetzt genau wenn Aggregat nicht sichtbar
    n_beitragende: int              # nur fürs Verständnis im Template (keine Personen!)
    luecke_cent: int                # offene Unterdeckung — vergröbert, nur bei sichtbarem Aggregat (§9)
    gedeckt_cent: int               # K − Lücke (Phase B; Aggregat §7) — vergröbert wie die Summe (§9)
    buergschaft_wirksam_cent: int   # Σ wirksame Bürgschaft (Aggregat §7) — vergröbert, nur mit Summe
    mein_anteil_cent: int | None    # eigene Zahl (Phase B) = Bereitschaft + eigene Bürgschaft — §10/I-S4
    meine_buergschaft_aktiv_cent: int  # davon aus der **eigenen** Bürgschaft (Phase B; eigene Zahl)
    meine_bereitschaft_cent: int    # eigener roh-Beitrag (Vorbefüllung)
    meine_buergschaft_cent: int     # eigene hinterlegte Bürgschaft (Vorbefüllung; Phase B, §7)
    target_revision: int
    darf_ziel_setzen: bool          # darf diese Person hier K setzen? (I-S6)


@dataclass(frozen=True)
class Sicht:
    """Die ganze Seite einer Person: Projekt-Kopf, eigener Zugang, Posten-Sichten + Kopf-
    Zusammenfassung.

    Die **Kopf-Zusammenfassung** (oben unter „Hallo {Name}"):
    - `gesamt_bereitschaft_cent` = Σ eigener Roh-Bereitschaft über alle Posten **+** Σ eigener
      hinterlegter Bürgschaft (die angezeigte „Bereitschaft insgesamt"; eine **Obergrenze**, nicht
      was man zahlt). Sichtbar erst ab dem 2. Posten mit Bereitschaft (`gesamt_bereitschaft_sichtbar`).
    - `fester_beitrag_cent` = Σ eigener Anteile über **gefüllte** Töpfe (K gesetzt, K > 0 und
      Zusagen ≥ K — also durch Zusagen gedeckt, **ohne** Bürgschaft). Sichtbar, sobald ≥ 1 solcher
      Topf existiert (`fester_beitrag_sichtbar`); ein unterdeckter Phase-B-Topf zählt **nicht**.
    - **Offene Posten** (Phase A oder Phase B noch unterdeckt) mit **eigener** Bereitschaft zählen
      noch **nicht** zum festen Beitrag, können ihn aber erhöhen. `beitrag_min_cent` = der feste
      Beitrag (kein weiterer Posten schließt), `beitrag_max_cent` = + Σ eigener Zusagen einschließlich Bürgschaften auf
      diesen offenen Posten (alle voll gedeckt; je Posten zahlt man **höchstens** die eigene
      Bereitschaft, §5/I-S1). `offene_posten_anzahl`/`offene_posten_sichtbar` steuern die Hinweis-
      Zeile (sichtbar, sobald ≥ 1 solcher offener Posten existiert).

    Alle Werte sind **eigene** Werte (kein Fremdbezug, I-S4). I-S7 (Regler) ist nur noch intern in
    der Engine; es gibt **keine** Regler-UI mehr (`regler_cent` immer None)."""

    projekt: Projekt | None
    zugang: Zugang
    ist_oberadmin: bool
    posten: tuple[PostenSicht, ...]
    gesamt_bereitschaft_cent: int = 0
    gesamt_bereitschaft_sichtbar: bool = False
    fester_beitrag_cent: int = 0
    fester_beitrag_sichtbar: bool = False
    offene_posten_anzahl: int = 0
    beitrag_min_cent: int = 0
    beitrag_max_cent: int = 0
    offene_posten_sichtbar: bool = False
    # Inhaltsseiten (Anreise/Programm …) für die Seiten-Navigation. Reine
    # Anzeige-Verknüpfung (pfad + titel) — kein Geld, kein Personenbezug.
    seiten: tuple[Seite, ...] = ()


@dataclass(frozen=True)
class OeffentlichePostenSicht:
    """Was **jede:r öffentlich** (ohne Link) über einen Posten sehen darf — **nur** das geschützte
    Aggregat (§9): laufende Summe/Deckung oder Wartetext. Bewusst **ohne** jedes personen-aufgelöste
    Feld (kein eigener/fremder Anteil) — I-S4 strukturell, wie `aggregat.py`. Deckung/Lücke/
    Bürgschaft/Deckungsgrad sind **nur** gesetzt, wenn das Aggregat über der Schwelle sichtbar ist
    (sonst ließe sich die Summe zurückrechnen — I-S5 strukturell)."""

    id: int
    titel: str
    phase: str                      # "A" (nur sammeln) | "B" (Betrag steht fest)
    K_cent: int | None              # öffentliches Ziel (Phase B) oder None — kein Aggregat (§4b)
    summe_cent: int | None          # geschütztes Aggregat: Summe (None unter Schwelle, I-S5)
    wartetext: str | None           # §9-Wartetext, gesetzt genau wenn das Aggregat nicht sichtbar ist
    gedeckt_cent: int               # Phase B & sichtbar: K − Lücke (B + wirksame Bürgschaft, §7); sonst 0
    luecke_cent: int                # Phase B & sichtbar: nach Bürgschaft offene Lücke; sonst 0
    buergschaft_wirksam_cent: int   # Phase B & sichtbar: Σ wirksame Bürgschaft (§7); sonst 0
    deckungsgrad_prozent: int | None  # Phase B & sichtbar & K>0: gerundete Deckung÷K·100; sonst None


@dataclass(frozen=True)
class OeffentlicheSicht:
    """Die öffentliche Transparenz-Übersicht (read-only): Projekt-Kopf, kurze Status-Zähler und je
    Posten die geschützte Aggregat-Sicht. **Kein** Personenbezug, **keine** eigene Zahl (I-S4).

    Die Zähler oben (`anzahl_…`) beschreiben den Stand grob: wie viele Posten noch offen sind
    (Phase A), wie viele ein festes Ziel haben (Phase B) und wie viele davon **voll gedeckt** sind.
    `anzahl_gedeckt` zählt **nur sichtbare** (über der Schwelle) Posten — die Deckung eines
    Kleingruppen-Postens bleibt verborgen (I-S5)."""

    projekt: Projekt | None
    posten: tuple[OeffentlichePostenSicht, ...]
    anzahl_posten: int = 0
    anzahl_offen: int = 0       # Phase A (kein festes Ziel)
    anzahl_mit_ziel: int = 0    # Phase B (Betrag steht fest)
    anzahl_gedeckt: int = 0     # Phase B, sichtbar und voll gedeckt (Lücke 0, K > 0)


# --------------------------------------------------------------------------- #
# Laden + Verketten
# --------------------------------------------------------------------------- #
def projekt_holen(session: Session) -> Projekt | None:
    """Das eine Projekt (niedrigste id), oder None solange keins existiert."""
    return session.exec(select(Projekt).order_by(Projekt.id)).first()


# --------------------------------------------------------------------------- #
# Inhaltsseiten — benannte Seiten unter eigenem Pfad (§19: Anzeige-Text)
# --------------------------------------------------------------------------- #
def seiten_slug(text: str | None) -> str:
    """Freitext (Titel oder Wunsch-Pfad) → URL-sicherer **klein**geschriebener Slug für
    `/seite/{pfad}`. Deutsche Umlaute werden transliteriert (ä→ae …), alles Übrige auf
    `[a-z0-9]` reduziert und mit `-` verbunden. Leeres Ergebnis ⇒ `"seite"` (nie ein leerer
    Pfad). Rein, deterministisch, testbar."""
    s = (text or "").strip().lower()
    for roh, ersatz in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(roh, ersatz)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "seite"


def seiten_liste(session: Session) -> tuple[Seite, ...]:
    """Alle Inhaltsseiten in Anlege-Reihenfolge (id) — für die Navigation + die Admin-Liste."""
    return tuple(session.exec(select(Seite).order_by(Seite.id)))


def seite_holen(session: Session, pfad: str | None) -> Seite | None:
    """Die Inhaltsseite zu einem Pfad-Slug (oder None bei leerem/unbekanntem Pfad)."""
    if not pfad:
        return None
    return session.exec(select(Seite).where(Seite.pfad == pfad)).first()


def freier_slug(session: Session, wunsch: str, *, ausser_id: int | None = None) -> str:
    """Ein **eindeutiger** Slug zum Wunsch: ist `wunsch` schon vergeben, hängt `-2`, `-3` … an,
    bis er frei ist. `ausser_id` lässt die eigene Seite beim Bearbeiten außen vor (sonst kollidiert
    eine Seite mit sich selbst). Reibungsfrei statt Fehlermeldung — der Oberadmin tippt einen Titel,
    nicht einen Datenbank-Schlüssel."""
    basis = seiten_slug(wunsch)
    kandidat, n = basis, 1
    while True:
        vorhanden = session.exec(select(Seite).where(Seite.pfad == kandidat)).first()
        if vorhanden is None or vorhanden.id == ausser_id:
            return kandidat
        n += 1
        kandidat = f"{basis}-{n}"


def _snapshot(
    projekt: Projekt | None,
    posten_rows: list[Posten],
    zugaenge: list[Zugang],
    bereitschaften: list[Bereitschaft],
) -> E.Snapshot:
    """Baut den reinen Engine-Snapshot aus dem DB-Zustand (Posten-id als `str`-Kennung)."""
    personen = tuple(
        E.Person(
            id=z.token,
            regler_cent=z.regler_cent,
        )
        for z in zugaenge
    )
    posten = tuple(E.Posten(id=str(p.id), K_cent=p.betrag_cent) for p in posten_rows)
    bs = tuple(
        E.Bereitschaft(
            person_id=b.token,
            posten_id=str(b.posten_id),
            roh_cent=b.betrag_cent,
            buergschaft_cent=(b.buergschaft_cent or 0),  # §7 — Backstop-Höhe (ungeskaliert)
        )
        for b in bereitschaften
    )
    rundung = projekt.rundung_euro if projekt else 5
    return E.Snapshot(posten=posten, personen=personen, bereitschaften=bs, rundung_euro=rundung)


def lade_sicht(session: Session, zugang: Zugang) -> Sicht:
    """Vollständige Anzeige-Sicht für **diese** Person (§9/§10).

    Verkettet DB → `_snapshot` → `engine.rechne` → `aggregat.aggregiere` und projiziert je
    Posten auf das, was die Person sehen darf: eigenes Anteils-Skalar + geschütztes Aggregat
    (I-S4). Die `anteil_je_person`-Abbildung verlässt diese Funktion **nicht**."""
    projekt = projekt_holen(session)
    posten_rows = list(session.exec(select(Posten).order_by(Posten.id)))
    zugaenge = list(session.exec(select(Zugang)))
    bereitschaften = list(session.exec(select(Bereitschaft)))

    snapshot = _snapshot(projekt, posten_rows, zugaenge, bereitschaften)
    abrechnung = E.rechne(snapshot)
    schwelle = projekt.kleingruppen_schwelle if projekt else A.SCHWELLE_DEFAULT
    aggregat = A.aggregiere(abrechnung, schwelle=schwelle)

    meine = [b for b in bereitschaften if b.token == zugang.token]
    meine_bs = {b.posten_id: b.betrag_cent for b in meine}
    meine_buerg = {b.posten_id: (b.buergschaft_cent or 0) for b in meine}

    sichten: list[PostenSicht] = []
    fester_beitrag_cent = 0   # Σ eigener Anteile über gefüllte Töpfe (§10)
    offene_posten_anzahl = 0  # offene Posten mit eigener Bereitschaft (zählen noch nicht zum festen)
    offene_max_cent = 0       # Σ eigener Bereitschaft darauf = mögliche Erhöhung bis zur Obergrenze
    for p in posten_rows:
        pa = abrechnung.fuer(str(p.id))
        ag = aggregat.fuer(str(p.id))
        in_b = pa is not None and pa.phase == "B"
        # Eigene Zahl (Phase B) = Bereitschafts-Anteil + eigene wirksame Bürgschaft (beides die
        # **eigenen** Werte, I-S4). Die Bürgschaft ist ein expliziter Zusatz über die Bereitschaft
        # hinaus (§7) — daher addiert, nicht in `anteil_je_person` versteckt.
        mein_b_anteil = pa.anteil_je_person.get(zugang.token, 0) if in_b else 0
        meine_buerg_aktiv = pa.buergschaft_je_person.get(zugang.token, 0) if in_b else 0
        # „Gefüllt" für den festen Beitrag (§10): Phase B, K > 0 und Zusagen ≥ K — der Topf ist
        # **durch Zusagen** gedeckt (B ≥ K ⇒ keine wirksame Bürgschaft). Ein nur durch Bürgschaft
        # geschlossener oder unterdeckter Topf zählt **nicht** (dort kann live noch dazukommen). Der
        # eigene Anteil (0, wenn man hier nichts zugesagt hat) summiert sich zum festen Beitrag.
        gefuellt = (
            in_b and pa.K_cent is not None and pa.K_cent > 0 and pa.summe_eff_cent >= pa.K_cent
        )
        # Deckungs-Zahlen (gedeckt/Lücke/Bürgschaft) nur mit **sichtbarem** Aggregat und auf die
        # Aggregat-Granularität **vergröbert** (§9/I-S5): cent-genau wäre B über
        # `gedeckt − Bürgschaft` zurückrechenbar — das Template zeigt sie zwar ohnehin nur im
        # Summe-Block, aber die Sicht trägt die exakten Werte gar nicht erst (strukturell, I-S4).
        if in_b and pa.K_cent is not None and ag is not None and ag.sichtbar:
            gedeckt, luecke, buerg = A.deckung_gerundet(
                pa.K_cent, pa.luecke_cent, pa.buergschaft_wirksam_cent
            )
        else:
            gedeckt, luecke, buerg = 0, 0, 0
        meine_b_hier = meine_bs.get(p.id, 0)
        if gefuellt:
            fester_beitrag_cent += mein_b_anteil + meine_buerg_aktiv
        elif not in_b or pa.K_cent > 0:
            limit = meine_b_hier
            if in_b:
                limit = min(pa.K_cent, limit + meine_buerg.get(p.id, 0))
            if limit:
                offene_posten_anzahl += 1
                offene_max_cent += limit
        sichten.append(
            PostenSicht(
                id=p.id,
                titel=p.titel,
                phase=(pa.phase if pa else "A"),
                K_cent=p.betrag_cent,
                summe_cent=(ag.summe_cent if ag else None),
                wartetext=(ag.wartetext if ag else None),
                n_beitragende=(ag.n_beitragende if ag else 0),
                luecke_cent=luecke,
                # K − Lücke = B + wirksame Bürgschaft (das öffentlich „gedeckte", §7) — nur Phase B.
                gedeckt_cent=gedeckt,
                buergschaft_wirksam_cent=buerg,
                # Phase B: stets die eigene Zahl (auch 0 €, §21/§10); Phase A: keine.
                mein_anteil_cent=((mein_b_anteil + meine_buerg_aktiv) if in_b else None),
                meine_buergschaft_aktiv_cent=meine_buerg_aktiv,
                meine_bereitschaft_cent=meine_bs.get(p.id, 0),
                meine_buergschaft_cent=meine_buerg.get(p.id, 0),
                target_revision=p.target_revision,
                darf_ziel_setzen=Z.darf_betrag_setzen(session, zugang.token, p),
            )
        )

    # Kopf-Zusammenfassung (§10) — beides aus **eigenen** Werten (I-S4):
    #   Gesamtbereitschaft = Σ eigener Bereitschaft + Σ eigener Bürgschaft (eine Obergrenze);
    #     sichtbar ab dem 2. Posten mit Bereitschaft > 0 (zwei Posten ⇒ „insgesamt" lohnt sich).
    #   Fester Beitrag: sichtbar, sobald er > 0 ist — also man selbst aus einem gedeckten Topf
    #     wirklich etwas einbringt („den du einbringst :)" mit 0 € wäre sinnlos; ein gedeckter Topf
    #     ohne eigenen Anteil löst die Zeile nicht aus).
    n_bereit = sum(1 for b in meine if b.betrag_cent or b.buergschaft_cent)
    # Die offene-Posten-Spanne ist eine **Verfeinerung** des Kopfes, kein eigener Auslöser: sie
    # erscheint nur, wenn der Kopf ohnehin schon etwas zeigt (Gesamtbereitschaft ab 2 Posten oder
    # ein fester Beitrag) — sonst bliebe der Kopf bewusst leer.
    kopf_aktiv = (n_bereit >= 2) or (fester_beitrag_cent > 0)
    return Sicht(
        projekt=projekt,
        zugang=zugang,
        ist_oberadmin=(zugang.rolle == Rolle.OBERADMIN.value),
        posten=tuple(sichten),
        gesamt_bereitschaft_cent=sum(meine_bs.values()) + sum(meine_buerg.values()),
        gesamt_bereitschaft_sichtbar=(n_bereit >= 2),
        fester_beitrag_cent=fester_beitrag_cent,
        fester_beitrag_sichtbar=(fester_beitrag_cent > 0),
        offene_posten_anzahl=offene_posten_anzahl,
        beitrag_min_cent=fester_beitrag_cent,
        beitrag_max_cent=fester_beitrag_cent + offene_max_cent,
        offene_posten_sichtbar=(offene_posten_anzahl > 0 and kopf_aktiv),
        seiten=seiten_liste(session),
    )


def lade_oeffentliche_sicht(session: Session) -> OeffentlicheSicht:
    """Öffentliche, **read-only** Transparenz-Sicht (§9) — **ohne** Person/Token.

    Dieselbe Rechen-Strecke wie `lade_sicht` (DB → `_snapshot` → `engine.rechne` →
    `aggregat.aggregiere`, das die Kleingruppen-Schwelle erzwingt), aber **ohne** jede personen-
    aufgelöste Projektion: die Sicht trägt strukturell kein eigenes/fremdes Anteils-Feld (I-S4).
    Deckung/Lücke/Bürgschaft/Deckungsgrad erscheinen **nur**, wenn das Aggregat über der Schwelle
    sichtbar ist (sonst wäre die Summe zurückrechenbar — I-S5 strukturell)."""
    projekt = projekt_holen(session)
    posten_rows = list(session.exec(select(Posten).order_by(Posten.id)))
    zugaenge = list(session.exec(select(Zugang)))
    bereitschaften = list(session.exec(select(Bereitschaft)))

    snapshot = _snapshot(projekt, posten_rows, zugaenge, bereitschaften)
    abrechnung = E.rechne(snapshot)
    schwelle = projekt.kleingruppen_schwelle if projekt else A.SCHWELLE_DEFAULT
    aggregat = A.aggregiere(abrechnung, schwelle=schwelle)

    sichten: list[OeffentlichePostenSicht] = []
    anzahl_offen = 0
    anzahl_mit_ziel = 0
    anzahl_gedeckt = 0
    for p in posten_rows:
        pa = abrechnung.fuer(str(p.id))
        ag = aggregat.fuer(str(p.id))
        in_b = pa is not None and pa.phase == "B"
        sichtbar = ag is not None and ag.sichtbar  # Aggregat über der Schwelle (I-S5)
        if in_b:
            anzahl_mit_ziel += 1
            # „voll gedeckt" leitet sich aus der Summe ab → nur zählen, wenn das Aggregat sichtbar
            # ist (sonst verriete der Zähler den Stand eines Kleingruppen-Postens, I-S5).
            if sichtbar and pa.K_cent and pa.luecke_cent == 0:
                anzahl_gedeckt += 1
        else:
            anzahl_offen += 1
        # Deckung/Lücke/Bürgschaft NUR mit sichtbarem Aggregat (sonst zurückrechenbar) — und
        # **vergröbert** wie die Summe (§9-Maßnahme 3): cent-genau wäre B über
        # `gedeckt − Bürgschaft` trotz gerundeter Summe exakt ablesbar — I-S5.
        if in_b and sichtbar and pa.K_cent is not None:
            gedeckt, luecke, buerg = A.deckung_gerundet(
                pa.K_cent, pa.luecke_cent, pa.buergschaft_wirksam_cent
            )
        else:
            gedeckt, luecke, buerg = 0, 0, 0
        # Deckungsgrad = gedeckt ÷ Ziel (einschließlich Bürgschaften). Ganzzahlig (kein Float),
        # wie die Feier-Schwelle in `_posten.html`. Nur Phase B, sichtbar und K > 0.
        if in_b and sichtbar and ag.summe_cent is not None and pa.K_cent and pa.K_cent > 0:
            grad = gedeckt * 100 // pa.K_cent
        else:
            grad = None
        sichten.append(
            OeffentlichePostenSicht(
                id=p.id,
                titel=p.titel,
                phase=(pa.phase if pa else "A"),
                K_cent=p.betrag_cent,
                summe_cent=(ag.summe_cent if ag else None),
                wartetext=(ag.wartetext if ag else None),
                gedeckt_cent=gedeckt,
                luecke_cent=luecke,
                buergschaft_wirksam_cent=buerg,
                deckungsgrad_prozent=grad,
            )
        )

    return OeffentlicheSicht(
        projekt=projekt,
        posten=tuple(sichten),
        anzahl_posten=len(posten_rows),
        anzahl_offen=anzahl_offen,
        anzahl_mit_ziel=anzahl_mit_ziel,
        anzahl_gedeckt=anzahl_gedeckt,
    )


def eine_posten_sicht(session: Session, zugang: Zugang, posten_id: int) -> PostenSicht | None:
    """Sicht eines einzelnen Postens (für den HTMX-Teil-Swap nach Bereitschaft/K-Änderung)."""
    sicht = lade_sicht(session, zugang)
    for ps in sicht.posten:
        if ps.id == posten_id:
            return ps
    return None
