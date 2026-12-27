"""Routen — Einrichtung · Teilnehmer:in · Verantwortliche:r · Oberadmin.

Server-gerendert, **ohne JavaScript voll funktionsfähig** (Progressive Enhancement, Legacy §17):
jede zustandsändernde Aktion ist ein normales `POST`-Formular und antwortet ohne JS mit einem
`303`-Redirect auf die Seite. Trägt der Request den `HX-Request`-Header (HTMX vorhanden),
antwortet dieselbe Route stattdessen mit dem **Teil-Template** des betroffenen Postens — Live-
Update ohne Reload, reine Verbesserung.

**Zugang** über den persönlichen Capability-Link `GET /persoenlicherlink/{name}/{token}` (Name =
lesbarer Schmuck, aufgelöst wird nur der Token; setzt ihn ins Session-Cookie, §8). `GET /z/{token}`
bleibt als Kurz-Alias. Bequemlichkeits-`?token=` für Direktlinks/Tests (`_deps`).

**Rollen-Check serverseitig** (§19): `K` setzen prüft `zugang.darf_betrag_setzen` (I-S6), die
Oberadmin-Aktionen prüfen `zugang.ist_oberadmin` — **vor** jeder Mutation, kein Vertrauen auf
UI-Verstecken.
"""

from __future__ import annotations

import os
import re
import secrets

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from starlette.status import HTTP_303_SEE_OTHER, HTTP_403_FORBIDDEN, HTTP_404_NOT_FOUND

from gemeinsam_finanziert import db, web
from gemeinsam_finanziert import zugang as Z
from gemeinsam_finanziert.models import (
    THEMES,
    Bereitschaft,
    Posten,
    Projekt,
    Rolle,
    Seite,
    Zugang,
)
from gemeinsam_finanziert.templating import euro_cent_strikt, templates, t

router = APIRouter()


# --------------------------------------------------------------------------- #
# Zugangs-Auflösung (Session-Cookie · ?token=) — §8/§19
# --------------------------------------------------------------------------- #
def _form_amount(value: str) -> int | None:
    """HTML number fields have no grouping. Never reinterpret 1.000 as 1000."""
    raw = value.strip()
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]{1,2})?", raw):
        return None
    return euro_cent_strikt(raw)


def aktiver_token(request: Request) -> str | None:
    """Token aus Session-Cookie (Vorrang) oder Query-Parameter `?token=` (Direktlink/Test)."""
    return request.session.get("token") or request.query_params.get("token")


def zugang_von_request(request: Request, session: Session) -> Zugang | None:
    """Der `Zugang` (Capability-Link) zur Anfrage, oder None bei fehlendem/unbekanntem Token."""
    return Z.zugang_aus_token(session, aktiver_token(request))


def _ist_htmx(request: Request) -> bool:
    """Trägt der Request den HTMX-Header? Dann Teil-Swap statt Vollseite/Redirect."""
    return request.headers.get("HX-Request") == "true"


def _basis_url(request: Request) -> str:
    """Öffentliche Basis-URL für verschickfertige absolute Links. Hinter einem Reverse-Proxy
    sieht die App nur den internen Host — darum hat `GF_BASE_URL` Vorrang (z. B.
    https://topf.beispiel.org); sonst der tatsächliche Request-Host."""
    return os.environ.get("GF_BASE_URL", "").rstrip("/") or str(request.base_url).rstrip("/")


def _kein_zugang(
    request: Request, session: Session, status_code: int = 200, hinweis: str | None = None
) -> HTMLResponse:
    """Die „Kein Zugang"-Seite — **mit Kontakt-Hinweis**: ist im Projekt ein
    `kontakt` gepflegt, zeigt die Seite „frag {Kontakt}". Zentralisiert **alle** Render-Stellen
    (Eintritt 404, Start/Ankommen ohne Token, die 403-Sperren), damit der Hinweis überall
    gleich erscheint. Kein Personenbezug — `kontakt` ist Projekt-Freitext, kein Aggregat (§9).

    `hinweis` erklärt den konkreten Fall (z. B. den gesperrten Einrichtungs-Assistenten) —
    er erscheint vor dem generischen „nur über deinen Einladungslink"-Text."""
    projekt = web.projekt_holen(session)
    return templates.TemplateResponse(
        request,
        "kein_zugang.html",
        {"kontakt": projekt.kontakt if projekt else "", "hinweis": hinweis},
        status_code=status_code,
    )


# --------------------------------------------------------------------------- #
# Eintritt / Austritt über den benannten Link (§8)
# --------------------------------------------------------------------------- #
def _zugang_eintreten(
    token: str, request: Request, session: Session
) -> HTMLResponse | RedirectResponse:
    """Gemeinsamer Eintritts-Kern: gültiger Token ⇒ ins Session-Cookie + auf die Startseite;
    unbekannter Token ⇒ „kein Zugang" (kein Cookie gesetzt). Aufgelöst wird **nur** der Token."""
    zug = Z.zugang_aus_token(session, token)
    if zug is None:
        return _kein_zugang(request, session, status_code=HTTP_404_NOT_FOUND)
    request.session["token"] = token
    return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)


@router.get("/persoenlicherlink/{name}/{token}", response_class=HTMLResponse)
def eintreten_benannt(
    name: str, token: str, request: Request, session: Session = Depends(db.get_session)
):
    """Persönlicher Link `/persoenlicherlink/{name}/{token}` (§8): der Name-Teil ist lesbarer
    Schmuck zur Wiedererkennung beim Öffnen — aufgelöst wird ausschließlich der **Token**. Ein
    abweichender Name-Teil ändert nichts (ein Token = eine Person)."""
    return _zugang_eintreten(token, request, session)


@router.get("/z/{token}", response_class=HTMLResponse)
def eintreten(token: str, request: Request, session: Session = Depends(db.get_session)):
    """Kurz-Alias des persönlichen Links (ohne Namens-Teil) — bleibt für bereits
    verschickte Altlinks gültig; identische Wirkung wie `/persoenlicherlink/{name}/{token}`."""
    return _zugang_eintreten(token, request, session)


@router.get("/abmelden")
def abmelden(request: Request):
    """Token aus dem Session-Cookie entfernen (lokaler Logout)."""
    request.session.pop("token", None)
    return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)


# --------------------------------------------------------------------------- #
# Startseite — die kurze Teilnehmer-Seite (§10), hinter dem Ankommens-Tor
# --------------------------------------------------------------------------- #
@router.get("/", response_class=HTMLResponse)
def startseite(request: Request, session: Session = Depends(db.get_session)):
    """Eine sehr kurze Seite je Person (§10): Posten-Liste, je Posten Bereitschaft (+ in Phase B
    der eigene Anteil), geschütztes Aggregat. Ohne gültigen Token ⇒ „kein Zugang" — bzw.
    Weiterleitung in die **Einrichtung**, solange die Instanz frisch ist (kein Oberadmin).

    **Ankommens-Tor:** Wer den Eingang noch nicht abgeschlossen hat
    (`Zugang.onboarding_fertig == False`), wird zuerst auf `/ankommen` geleitet (Begrüßung +
    Projekt-Texte), bevor es um Geld geht. Nach dem Abschluss erscheint hier die Übersicht; das
    Ankommen wiederholt sich nicht (Zustand am Link, nicht am Cookie)."""
    zug = zugang_von_request(request, session)
    if zug is None:
        # Frische Instanz (noch kein Oberadmin): statt „kein Zugang" in die Einrichtung führen.
        if _einrichtung_offen(session):
            return RedirectResponse("/einrichten", status_code=HTTP_303_SEE_OTHER)
        return _kein_zugang(request, session)
    if not zug.onboarding_fertig:
        return RedirectResponse("/ankommen", status_code=HTTP_303_SEE_OTHER)
    sicht = web.lade_sicht(session, zug)
    # „Gespeichert ✓"-Flash aus einer vorangegangenen Mutation ohne JS (Form-POST → 303 → hier).
    # Format "posten_id:feld"; einmalig (pop). Mit JS kommt die Rückmeldung direkt im Teil-Swap.
    g_posten_id, g_feld = None, None
    flash = request.session.pop("gespeichert", None)
    if flash and ":" in flash:
        pid_str, g_feld = flash.split(":", 1)
        g_posten_id = int(pid_str) if pid_str.isdigit() else None
    return templates.TemplateResponse(
        request,
        "teilnehmer.html",
        {"sicht": sicht, "gespeichert_posten_id": g_posten_id, "gespeichert_feld": g_feld},
    )


# --------------------------------------------------------------------------- #
# Einrichtung — der Browser-Wizard beim allerersten Start (eine Instanz = ein Projekt)
# --------------------------------------------------------------------------- #
def _einrichtung_offen(session: Session) -> bool:
    """Ist die Instanz noch unkonfiguriert (kein Oberadmin-Link vorhanden)?

    Quelle der Wahrheit für das Einrichtungs-Tor: solange offen, zeigt `/einrichten` den
    Wizard und `/` leitet dorthin. Sobald ein Oberadmin existiert, ist der Wizard dauerhaft
    gesperrt (403) — er würde sonst jedem Besucher einen Admin-Zugang schenken (§19)."""
    ober = session.exec(select(Zugang).where(Zugang.rolle == Rolle.OBERADMIN.value)).first()
    return ober is None


# Erklärt den 403 des gesperrten Wizards (statt nur des generischen „öffne deinen Link"-Texts):
# wer /einrichten nach der Einrichtung aufruft, ist meist ein:e Teilnehmer:in ohne Link.
WIZARD_GESPERRT = (
    "Dieses Projekt ist schon eingerichtet — die Einrichtung lässt sich nur ein einziges "
    "Mal durchlaufen. Zum Mitmachen brauchst du einen persönlichen Einladungslink."
)


def _setup_code_soll() -> str:
    """Optionaler Einrichtungs-Code (`GF_SETUP_CODE`, §19): Ist die frische Instanz schon
    **öffentlich erreichbar**, bevor die Betreiberin den Wizard durchläuft, könnte sonst der
    erstbeste Besucher (oder ein Scanner) sich selbst zum Oberadmin machen — der einzige
    Admin-Zugang wäre dauerhaft in fremder Hand. Mit gesetztem Code verlangt der Wizard ihn
    als zusätzliches Feld. Leer (Default) = aus, fürs lokale Erstlauf-Erlebnis."""
    return os.environ.get("GF_SETUP_CODE", "").strip()


@router.get("/einrichten", response_class=HTMLResponse)
def einrichten_zeigen(request: Request, session: Session = Depends(db.get_session)):
    """Der Einrichtungs-Wizard (nur solange kein Oberadmin existiert): Projekt benennen,
    Einstellungen wählen, den eigenen Oberadmin-Link erzeugen. Ein normales Formular —
    ohne JS voll funktionsfähig (Legacy §17)."""
    if not _einrichtung_offen(session):
        return _kein_zugang(
            request, session, status_code=HTTP_403_FORBIDDEN, hinweis=t(WIZARD_GESPERRT, "Setup is complete. Use your personal invitation link to join.")
        )
    return templates.TemplateResponse(
        request, "einrichten.html", {"felder": {}, "setup_code_noetig": bool(_setup_code_soll())}
    )


@router.post("/einrichten", response_class=HTMLResponse)
def einrichten_abschliessen(
    request: Request,
    titel: str = Form(""),
    name: str = Form(""),
    beschreibung: str = Form(""),
    kontakt: str = Form(""),
    rundung: str = Form("5"),
    schwelle: str = Form("4"),
    theme: str = Form(THEMES[0]),
    setup_code: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Schließt die Einrichtung ab: legt das Projekt und den **Oberadmin-Link** an, meldet den
    Browser direkt an (Session-Cookie) und zeigt den Link **einmalig** prominent zum Sichern.

    Serverseitig doppelt gesichert (§19): läuft nur, solange noch kein Oberadmin existiert —
    danach 403, unabhängig davon, was ein Client schickt. Ist `GF_SETUP_CODE` gesetzt (öffentlich
    erreichbare frische Instanz), muss der Code mitkommen. Eingaben längenbegrenzt;
    `rundung ∈ {1, 5}` und `schwelle` werden auf gültige Werte geklemmt (§5/§9)."""
    if not _einrichtung_offen(session):
        return _kein_zugang(
            request, session, status_code=HTTP_403_FORBIDDEN, hinweis=t(WIZARD_GESPERRT, "Setup is complete. Use your personal invitation link to join.")
        )
    titel = (titel or "").strip()[:120]
    name = (name or "").strip()[:120]
    felder = {
        "titel": titel,
        "name": name,
        "beschreibung": (beschreibung or "").strip()[:3000],
        "kontakt": (kontakt or "").strip()[:300],
        "rundung": rundung,
        "schwelle": schwelle,
        "theme": theme,
    }
    code_soll = _setup_code_soll()
    if code_soll and not secrets.compare_digest((setup_code or "").strip().encode(), code_soll.encode()):
        # Falscher/fehlender Einrichtungs-Code (§19) — der Code selbst wird nie zurück-geechot.
        return templates.TemplateResponse(
            request,
            "einrichten.html",
            {
                "fehler": t("Der Einrichtungs-Code stimmt nicht. Er steht dort, wo die App "
                "gestartet wurde (GF_SETUP_CODE).", "Incorrect setup code. Ask the operator for GF_SETUP_CODE."),
                "felder": felder,
                "setup_code_noetig": True,
            },
            status_code=HTTP_403_FORBIDDEN,
        )
    if not titel or not name:
        # Serverseitige Entsprechung zum `required` der Felder: zurück ins Formular.
        return templates.TemplateResponse(
            request,
            "einrichten.html",
            {
                "fehler": t("Bitte gib dem Projekt einen Titel und dir selbst einen Namen.", "Enter a project title and your name."),
                "felder": felder,
                "setup_code_noetig": bool(code_soll),
            },
            status_code=400,
        )
    # `id=1` fest: „eine Instanz = ein Projekt" wird vom Primärschlüssel getragen — laufen zwei
    # Wizard-Abschlüsse gleichzeitig (der `_einrichtung_offen`-Check ist check-then-insert, nicht
    # atomar), scheitert der zweite an der PK-Kollision statt still einen ZWEITEN Oberadmin plus
    # ein zweites Projekt anzulegen (§19).
    projekt = web.projekt_holen(session) or Projekt(id=1)
    projekt.titel = titel
    projekt.beschreibung = (beschreibung or "").strip()[:3000]
    projekt.kontakt = (kontakt or "").strip()[:300]
    projekt.rundung_euro = 1 if rundung.strip() == "1" else 5  # ∈ {1, 5} (§5)
    # Darstellung: im Wizard gewählt (klassisch/waldtal); Unbekanntes → Default (§19-Klemmung).
    projekt.theme = theme if theme in THEMES else THEMES[0]
    try:
        projekt.kleingruppen_schwelle = max(1, min(99, int(schwelle)))  # §9
    except ValueError:
        projekt.kleingruppen_schwelle = 4
    session.add(projekt)
    ober = Z.link_anlegen(session, name=name, rolle=Rolle.OBERADMIN)
    ober.onboarding_fertig = True  # wer einrichtet, braucht das Ankommens-Tor nicht mehr
    try:
        session.commit()
    except IntegrityError:
        # Ein gleichzeitiger Wizard-Abschluss war schneller (Projekt-PK-Kollision, s. oben):
        # nichts wurde angelegt — für diesen Client ist die Einrichtung schlicht gesperrt.
        session.rollback()
        return _kein_zugang(
            request, session, status_code=HTTP_403_FORBIDDEN, hinweis=t(WIZARD_GESPERRT, "Setup is complete. Use your personal invitation link to join.")
        )
    session.refresh(ober)
    # Direkt angemeldet — und den Link einmalig zum Sichern zeigen (er ist der einzige Zugang!).
    request.session["token"] = ober.token
    basis = _basis_url(request)
    return templates.TemplateResponse(
        request,
        "einrichten_fertig.html",
        {
            "projekt": projekt,
            "zugang": ober,
            "link": basis + Z.link_pfad(ober),
            "oeffentlicher_link": basis + "/uebersicht",
        },
    )


# --------------------------------------------------------------------------- #
# Öffentliche Transparenz-Übersicht — read-only, KEIN Token nötig
# --------------------------------------------------------------------------- #
@router.get("/uebersicht", response_class=HTMLResponse)
def uebersicht(request: Request, session: Session = Depends(db.get_session)):
    """Öffentliche, **read-only** Übersicht — **ohne Token** (teilbarer Link). Zeigt je Posten
    **nur** das geschützte Aggregat (§9): laufende Summe/Deckung oder Wartetext; oben eine kurze
    Status-Beschreibung (Zähler + Status je Posten). **Keine** Eingabefelder, **keine** persönliche
    Anrede, **kein** Personenbezug (I-S4/I-S5) — die Sicht (`web.lade_oeffentliche_sicht`) trägt
    strukturell keine eigenen/fremden Anteile."""
    sicht = web.lade_oeffentliche_sicht(session)
    return templates.TemplateResponse(request, "uebersicht.html", {"sicht": sicht})


# --------------------------------------------------------------------------- #
# Ankommen / Onboarding — EINE Seite (Begrüßung + Projekt-Texte), KEINE Identitäts-/Link-Frage.
# --------------------------------------------------------------------------- #
def _absaetze(text: str | None) -> list[str]:
    """Freitext in Absätze schneiden (Leerzeile = neuer Absatz), robust gegen `\\r\\n`. In Python
    (nicht im Template) gerechnet — deterministisch und testbar."""
    if not text:
        return []
    normiert = text.replace("\r\n", "\n").replace("\r", "\n")
    return [absatz.strip() for absatz in normiert.split("\n\n") if absatz.strip()]


def _zeilen(text: str | None) -> list[str]:
    """Zeilenweise Liste (Infos/Links) — leere Zeilen raus, getrimmt. Eine URL/ein Hinweis je Zeile."""
    if not text:
        return []
    normiert = text.replace("\r\n", "\n").replace("\r", "\n")
    return [zeile.strip() for zeile in normiert.split("\n") if zeile.strip()]


@router.get("/ankommen", response_class=HTMLResponse)
def ankommen(request: Request, session: Session = Depends(db.get_session)):
    """Ankommens-Seite: Begrüßung + Strichbild (Hero) + Projekt-Beschreibung/Infos/Kontakt,
    dann „Zur Übersicht". Braucht einen gültigen Zugang (sonst „kein Zugang"). Bleibt **immer**
    erreichbar (auch nach Abschluss) — der Kopf-Link „Ankommensseite" führt jederzeit
    hierher („nochmal ansehen")."""
    zug = zugang_von_request(request, session)
    if zug is None:
        return _kein_zugang(request, session)
    projekt = web.projekt_holen(session)
    return templates.TemplateResponse(
        request,
        "ankommen.html",
        {
            "zugang": zug,
            "projekt": projekt,
            "absaetze": _absaetze(projekt.beschreibung if projekt else None),
            "links": _zeilen(projekt.links if projekt else None),
        },
    )


@router.post("/ankommen/abschluss")
def ankommen_abschluss(request: Request, session: Session = Depends(db.write_session)):
    """Ankommen **abschließen** (`onboarding_fertig = True`) → Übersicht (`/`). Bewusst **keine**
    Identitäts-/Link-Frage (der Name steckt im Link, §8) — nur dieser eine Knopf. Idempotent (ein
    erneuter Aufschlag setzt das Flag bloß wieder auf True). Ohne Zugang ⇒ zurück auf `/`."""
    zug = zugang_von_request(request, session)
    if zug is None:
        return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)
    zug.onboarding_fertig = True
    session.add(zug)
    session.commit()
    return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)


# --------------------------------------------------------------------------- #
# Inhaltsseiten — benannte Seiten unter eigenem Pfad `/seite/{pfad}`.
# Den Teilnehmenden gezeigt (gültiger Zugang nötig, §8); reiner Anzeige-Text, autoescaped (§19).
# Angelegt/gepflegt wird ausschließlich über `/admin` (Oberadmin) — siehe weiter unten.
# --------------------------------------------------------------------------- #
@router.get("/seite/{pfad}", response_class=HTMLResponse)
def seite_zeigen(pfad: str, request: Request, session: Session = Depends(db.get_session)):
    """Zeigt eine Inhaltsseite (z. B. `/seite/anreise`) — Titel + Freitext in Absätzen
    (autoescaped; eine Zeile, die mit http(s):// beginnt, wird als `<a>` verlinkt, sonst reiner
    Text, §19). Braucht einen gültigen Zugang (sonst „kein Zugang"). Unbekannter Pfad ⇒ 404 mit
    freundlichem Hinweis (kein Datenleck — nur dass es die Seite nicht gibt)."""
    zug = zugang_von_request(request, session)
    if zug is None:
        return _kein_zugang(request, session)
    seite = web.seite_holen(session, pfad)
    status = 200 if seite is not None else HTTP_404_NOT_FOUND
    return templates.TemplateResponse(
        request,
        "seite.html",
        {
            "seite": seite,
            "absaetze": _absaetze(seite.inhalt if seite else None),
            "seiten": web.seiten_liste(session),
        },
        status_code=status,
    )


def _posten_teil_oder_redirect(
    request: Request,
    session: Session,
    zug: Zugang,
    posten_id: int,
    gespeichert: str | None = None,
) -> HTMLResponse | RedirectResponse:
    """Antwort nach einer Mutation: HTMX ⇒ Teil-Template des Postens; sonst ⇒ Redirect auf `/`.

    `gespeichert` = der gerade gespeicherte Feldname ("bereitschaft"/"buergschaft"/"ziel") für die
    „Gespeichert ✓"-Rückmeldung. Mit JS reicht ihn der Teil-Swap direkt ans Template; ohne JS legt
    er ihn als einmalige Session-Flash ab (die Übersicht zeigt ihn nach dem Redirect und löscht ihn).
    `None` bei abgewiesener Eingabe ⇒ keine Bestätigung (es wurde nichts gespeichert)."""
    if _ist_htmx(request):
        if not session.in_transaction():
            session.exec(text("BEGIN"))
        sicht = web.lade_sicht(session, zug)
        ps = next((p for p in sicht.posten if p.id == posten_id), None)
        if ps is None:
            # Posten existiert nicht (mehr) — es gibt keinen Teil zum Tauschen (das Template
            # würde auf `p=None` crashen): die Seite per HX-Redirect komplett neu laden lassen.
            antwort = HTMLResponse("")
            antwort.headers["HX-Redirect"] = "/"
            return antwort
        return templates.TemplateResponse(
            request, "_update.html", {"p": ps, "sicht": sicht, "gespeichert": gespeichert or "fehler"}
        )
    request.session["gespeichert"] = f"{posten_id}:{gespeichert or 'fehler'}"
    return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)


def _bereitschaft_zeile(session: Session, token: str, posten_id: int) -> Bereitschaft | None:
    """Die (höchstens eine, `ux_bereitschaft_person_posten`) Zeile dieser Person zu diesem Posten."""
    return session.exec(
        select(Bereitschaft).where(
            Bereitschaft.token == token, Bereitschaft.posten_id == posten_id
        )
    ).first()


def _bereitschaft_speichern(
    session: Session, zeile: Bereitschaft, feld: str, cent: int | None
) -> None:
    """Committet die (ggf. neue) Bereitschafts-Zeile — robust gegen das Doppel-Submit-Rennen:
    legen zwei gleichzeitige Anfragen dieselbe Zeile an (der Upsert ist check-then-insert),
    stoppt der Unique-Index (`ux_bereitschaft_person_posten`) die zweite; die liest die
    inzwischen vorhandene Zeile neu und setzt den Wert dort (letzter Schreiber gewinnt, §4)."""
    session.add(zeile)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        vorhandene = _bereitschaft_zeile(session, zeile.token, zeile.posten_id)
        if vorhandene is None:  # nicht das Upsert-Rennen — echten Fehler nicht verschlucken
            raise
        setattr(vorhandene, feld, cent)
        session.add(vorhandene)
        session.commit()


# --------------------------------------------------------------------------- #
# Teilnehmer-Aktion: Bereitschaft setzen/ändern (§4/§6) — jede:r, jederzeit
# --------------------------------------------------------------------------- #
@router.post("/bereitschaft")
def bereitschaft_setzen(
    request: Request,
    posten_id: int = Form(...),
    betrag: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Setzt/ändert die eigene **roh-Bereitschaft** für einen Posten (§4: jederzeit änderbar).

    Upsert genau einer Zeile je (Person, Posten). **§19/§21:** leeres Feld = `0` (Rückzug,
    zulässig); sonst strikt geprüfte ganze Cent ≥ 0 — negative/unlesbare/zu große Eingaben werden
    **abgewiesen** (`euro_cent_strikt → None`) und lassen die gespeicherte Zeile **unverändert**
    (kein stilles Nullsetzen). Kein Rollen-Check: Bereitschaft darf **jede:r** mit gültigem Link
    für sich selbst setzen (auch Verantwortliche/Oberadmin, §8)."""
    zug = zugang_von_request(request, session)
    if zug is None:
        return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)
    if session.get(Posten, posten_id) is None:
        return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)

    if betrag.strip():
        cent = _form_amount(betrag)
        if cent is None:  # abgewiesen (negativ/unlesbar/zu groß, §19) — Zeile unverändert lassen
            return _posten_teil_oder_redirect(request, session, zug, posten_id)
    else:
        cent = 0  # leeres Feld = Rückzug (Bereitschaft 0 zulässig, §21)
    zeile = _bereitschaft_zeile(session, zug.token, posten_id)
    if zeile is None:
        zeile = Bereitschaft(token=zug.token, posten_id=posten_id, betrag_cent=cent)
    else:
        zeile.betrag_cent = cent
    _bereitschaft_speichern(session, zeile, "betrag_cent", cent)
    return _posten_teil_oder_redirect(request, session, zug, posten_id, gespeichert="bereitschaft")


# --------------------------------------------------------------------------- #
# Teilnehmer-Aktion: Bürgschaft hinterlegen (§7) — NUR Phase B (I-S10)
# --------------------------------------------------------------------------- #
@router.post("/buergschaft")
def buergschaft_setzen(
    request: Request,
    posten_id: int = Form(...),
    betrag: str = Form(""),
    revision: int | None = Form(None),
    session: Session = Depends(db.write_session),
):
    """Setzt/ändert die eigene **Bürgschaft** für einen Posten (§7) — reiner Backstop, der die
    Lücke füllt, falls die Zusagen das Ziel nicht decken (nie bei voller Deckung abgebucht).

    **I-S10 (serverseitig, §19):** Bürgschaft ist **nur in Phase B** möglich (Posten hat ein `K`).
    In Phase A (kein Ziel) wird die Eingabe **verworfen** — das Feld erscheint dort gar nicht erst
    (§7). Betrag → ganze Cent, an `K` gedeckelt (Modell §12); 0 ⇒ keine Bürgschaft (`None`)."""
    zug = zugang_von_request(request, session)
    if zug is None:
        return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)
    posten = session.get(Posten, posten_id)
    if posten is None or not posten.betrag_cent:
        # Phase A (oder kein Posten): keine Bürgschaft möglich (I-S10) — nichts speichern.
        return _posten_teil_oder_redirect(request, session, zug, posten_id)

    # §19/§21: leeres Feld = 0 (keine Bürgschaft); sonst strikt geprüft, an K gedeckelt (§7/§12).
    # Abgewiesene Eingabe (negativ/unlesbar/zu groß) lässt die hinterlegte Bürgschaft unverändert.
    if revision is not None and revision != posten.target_revision:
        return _posten_teil_oder_redirect(request, session, zug, posten_id, "stale")
    if betrag.strip():
        geprueft = _form_amount(betrag)
        if geprueft is None:
            return _posten_teil_oder_redirect(request, session, zug, posten_id)
        cent = min(geprueft, posten.betrag_cent)  # ≤ K (§7/§12)
    else:
        cent = 0
    zeile = _bereitschaft_zeile(session, zug.token, posten_id)
    if zeile is None:
        zeile = Bereitschaft(token=zug.token, posten_id=posten_id, betrag_cent=0)
    zeile.buergschaft_cent = cent or None  # 0 ⇒ keine Bürgschaft hinterlegt
    _bereitschaft_speichern(session, zeile, "buergschaft_cent", cent or None)
    return _posten_teil_oder_redirect(request, session, zug, posten_id, gespeichert="buergschaft")


# --------------------------------------------------------------------------- #
# (Der Gesamt-Regler (§6) hat bewusst **keine** UI — die Eingabe bleibt rein pro Posten; der
# Seitenkopf zeigt stattdessen Gesamtbereitschaft + festen Beitrag (web.lade_sicht). Die
# Engine-Fähigkeit (I-S7) ruht intern, `Zugang.regler_cent` bleibt als Spalte stehen und ist
# immer None. Es gibt **keine** `/regler`-Route ⇒ 404.)
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# Verantwortlichen-Aktion: Ziel K setzen/ändern/leeren (§4b/§4c) — I-S6
# --------------------------------------------------------------------------- #
@router.post("/posten/{posten_id}/ziel")
def ziel_setzen(
    posten_id: int,
    request: Request,
    betrag: str = Form(""),
    revision: int | None = Form(None),
    session: Session = Depends(db.write_session),
):
    """Setzt das Ziel `K` eines Postens (Phase A → B) oder ändert/leert es — **nur** der/die
    Posten-Verantwortliche:r oder Oberadmin (I-S6, serverseitig geprüft, §19).

    Leeres Feld ⇒ `K = None` (zurück nach Phase A; §4b „jederzeit ändern", §21-Default). Sonst
    ganze Cent ≥ 0 — `K = 0` ist gültig (niemand zahlt, „0 €", §21). Die Abrechnung bleibt
    **live**: jede spätere Bereitschafts-Änderung rechnet neu (§4c)."""
    zug = zugang_von_request(request, session)
    posten = session.get(Posten, posten_id)
    if posten is None:
        return RedirectResponse("/", status_code=HTTP_303_SEE_OTHER)
    if zug is None or not Z.darf_betrag_setzen(session, zug.token, posten):
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)

    previous = posten.betrag_cent
    # §19/§21: leer = K None (zurück nach Phase A — Phase-Rückfall; Anteile/Bürgschaften werden
    # inaktiv); `0` ist gültig (niemand zahlt). Abgewiesene Eingabe (negativ/unlesbar/zu groß)
    # lässt das bestehende K unverändert.
    if revision is not None and revision != posten.target_revision:
        return _posten_teil_oder_redirect(request, session, zug, posten_id, "stale")
    if betrag.strip():
        cent = _form_amount(betrag)
        if cent is None:
            return _posten_teil_oder_redirect(request, session, zug, posten_id)
        posten.betrag_cent = cent
    else:
        posten.betrag_cent = None
    if previous != posten.betrag_cent:
        posten.target_revision += 1
    # Clearing a target ends the guarantees. A lower target caps existing limits.
    # Run inside the same transaction so an old limit cannot be reactivated.
    for row in session.exec(select(Bereitschaft).where(
            Bereitschaft.posten_id == posten.id, Bereitschaft.buergschaft_cent.is_not(None))):
        if previous is None or posten.betrag_cent is None:
            row.buergschaft_cent = None
        else:
            row.buergschaft_cent = min(row.buergschaft_cent, posten.betrag_cent) or None
    session.add(posten)
    session.commit()
    return _posten_teil_oder_redirect(request, session, zug, posten_id, gespeichert="ziel")


# --------------------------------------------------------------------------- #
# Oberadmin: Posten anlegen + benannte Links minten (§8)
# --------------------------------------------------------------------------- #
def _admin_render(
    request: Request, session: Session, zug: Zugang, neuer_link: dict | None = None,
    fehler: str | None = None,
) -> HTMLResponse:
    """Die Admin-Seite rendern — **eine** Stelle für beide Aufschläge (Aufruf + nach dem Minten).

    Reicht neben Posten/Projekt die **Verwaltungssicht** mit: `verantwortliche` bildet
    `posten.id → Name des/der Verantwortlichen` ab (über `Posten.verantwortlich_token` →
    `Zugang.name`). Das ist die **Oberadmin-Verwaltungssicht** (diese Seite ist oberadmin-only) —
    **kein** Klarname-Leck ins geschützte Aggregat (§9), das die Teilnehmenden sehen."""
    posten = list(session.exec(select(Posten).order_by(Posten.id)))
    namen = {z.token: z.name for z in session.exec(select(Zugang))}
    verantwortliche = {
        p.id: (namen.get(p.verantwortlich_token) or "") if p.verantwortlich_token else ""
        for p in posten
    }
    # Öffentlicher Überblick-Link zum Teilen (read-only, kein Token): absolute URL (`_basis_url`).
    basis = _basis_url(request)
    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "zugang": zug,
            "posten": posten,
            "verantwortliche": verantwortliche,
            "neuer_link": neuer_link,
            "fehler": fehler,
            "projekt": web.projekt_holen(session),
            "seiten": web.seiten_liste(session),
            "oeffentlicher_link": basis + "/uebersicht",
        },
    )


@router.get("/admin", response_class=HTMLResponse)
def admin_seite(request: Request, session: Session = Depends(db.get_session)):
    """Oberadmin-Seite: Posten anlegen, benannte Links minten (§8). Nur für den Oberadmin-Link."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    return _admin_render(request, session, zug)


@router.post("/admin/texte", response_class=HTMLResponse)
def projekt_texte_pflegen(
    request: Request,
    titel: str = Form(""),
    beschreibung: str = Form(""),
    kontakt: str = Form(""),
    links: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Oberadmin pflegt die **Projekt-Texte**: **Titel**, Beschreibung, Kontakt,
    Infos/Links. Nur Oberadmin (serverseitig geprüft, §19). Freitext **längenbegrenzt**
    (§19-Härtung) und beim Anzeigen autoescaped. Danach zurück auf `/admin`.

    Der **Titel** erscheint im Kopf der Übersicht und im Ankommen. Ein **leeres** Titel-Feld
    lässt den bestehenden Titel **unverändert** (kein versehentliches Leeren der
    Projekt-Identität); Beschreibung/Kontakt/Links dürfen geleert werden."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    projekt = web.projekt_holen(session)
    if projekt is None:
        return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)
    if (titel or "").strip():  # leer = Titel behalten (nicht leeren)
        projekt.titel = titel.strip()[:120]
    projekt.beschreibung = (beschreibung or "").strip()[:3000]
    projekt.kontakt = (kontakt or "").strip()[:300]
    projekt.links = (links or "").strip()[:2000]
    session.add(projekt)
    session.commit()
    return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)


@router.post("/admin/theme", response_class=HTMLResponse)
def theme_waehlen(
    request: Request,
    theme: str = Form(THEMES[0]),
    session: Session = Depends(db.write_session),
):
    """Wechselt die **Darstellung** der Instanz (klassisch/waldtal) — nur Oberadmin
    (serverseitig geprüft, §19). Die Wahl aus dem Einrichtungs-Wizard lässt sich hier
    jederzeit ändern; unbekannte Werte werden auf den Default geklemmt. Danach zurück
    auf `/admin` — die Seite lädt bereits im neuen Gewand."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    projekt = web.projekt_holen(session)
    if projekt is not None:
        projekt.theme = theme if theme in THEMES else THEMES[0]
        session.add(projekt)
        session.commit()
    return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)


@router.post("/admin/posten", response_class=HTMLResponse)
def posten_anlegen(
    request: Request,
    titel: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Legt einen Posten an (Phase A, noch kein K) — nur Oberadmin (§8). Titel längenbegrenzt
    (§19-Härtung). Danach zurück auf die Admin-Seite."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    if not titel.strip():
        return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)
    posten = Posten(titel=titel.strip()[:120])
    session.add(posten)
    session.commit()
    return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)


# --------------------------------------------------------------------------- #
# Oberadmin: eigene Inhaltsseiten anlegen / bearbeiten / löschen
# --------------------------------------------------------------------------- #
@router.post("/admin/seite", response_class=HTMLResponse)
def seite_anlegen(
    request: Request,
    titel: str = Form(""),
    pfad: str = Form(""),
    inhalt: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Legt eine **Inhaltsseite** an (z. B. „Anreise") — nur Oberadmin (§8/§19). Der Pfad wird aus
    dem Wunsch-Feld oder, wenn leer, aus dem Titel **automatisch** als Slug gebildet und bei
    Kollision eindeutig gemacht (`-2`, `-3` …). Titel/Inhalt **längenbegrenzt** (§19-Härtung),
    beim Anzeigen autoescaped. Ohne Titel passiert nichts (das Formular fordert ihn). Danach
    zurück auf `/admin`."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    titel = (titel or "").strip()[:120]
    if not titel:  # ohne Titel keine Seite (serverseitige Entsprechung zu `required`)
        return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)
    slug = web.freier_slug(session, (pfad or "").strip() or titel)
    seite = Seite(pfad=slug, titel=titel, inhalt=(inhalt or "").strip()[:5000])
    session.add(seite)
    session.commit()
    return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)


@router.post("/admin/seite/{seite_id}", response_class=HTMLResponse)
def seite_bearbeiten(
    seite_id: int,
    request: Request,
    titel: str = Form(""),
    pfad: str = Form(""),
    inhalt: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Ändert eine bestehende Inhaltsseite — nur Oberadmin (§8/§19). Titel/Pfad/Inhalt wie beim
    Anlegen (Pfad bleibt eindeutig, die **eigene** Seite ausgenommen). Leerer Titel lässt den
    bestehenden Titel **unverändert** (kein versehentliches Leeren); der Inhalt darf geleert
    werden. Unbekannte id ⇒ einfach zurück auf `/admin`."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    seite = session.get(Seite, seite_id)
    if seite is None:
        return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)
    if (titel or "").strip():
        seite.titel = titel.strip()[:120]
    wunsch = (pfad or "").strip() or seite.titel
    seite.pfad = web.freier_slug(session, wunsch, ausser_id=seite.id)
    seite.inhalt = (inhalt or "").strip()[:5000]
    session.add(seite)
    session.commit()
    return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)


@router.post("/admin/seite/{seite_id}/loeschen", response_class=HTMLResponse)
def seite_loeschen(
    seite_id: int, request: Request, session: Session = Depends(db.write_session)
):
    """Löscht eine Inhaltsseite — nur Oberadmin (§8/§19). Unbekannte id ⇒ zurück auf `/admin`."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)
    seite = session.get(Seite, seite_id)
    if seite is not None:
        session.delete(seite)
        session.commit()
    return RedirectResponse("/admin", status_code=HTTP_303_SEE_OTHER)


@router.post("/admin/link", response_class=HTMLResponse)
def link_minten(
    request: Request,
    name: str = Form(""),
    rolle: str = Form(Rolle.TEILNEHMER.value),
    posten_id: str = Form(""),
    session: Session = Depends(db.write_session),
):
    """Mintet einen **benannten** Capability-Link (§8) — nur Oberadmin. Ist eine Posten-id
    angegeben **und** Rolle = Posten-Verantwortliche:r, wird der Link zugleich für genau diesen
    Posten verantwortlich gesetzt (`verantwortung_zuweisen`, I-S6). Zeigt den fertigen Link zum
    Weiterschicken (§8) — das Verschicken passiert außerhalb der App."""
    zug = zugang_von_request(request, session)
    if zug is None or zug.rolle != Rolle.OBERADMIN.value:
        return _kein_zugang(request, session, status_code=HTTP_403_FORBIDDEN)

    rolle_wert = rolle if rolle in {r.value for r in Rolle} else Rolle.TEILNEHMER.value
    posten = None
    if rolle_wert == Rolle.POSTEN_VERANTWORTLICH.value:
        raw = posten_id.strip()
        if raw.isascii() and raw.isdigit() and len(raw) <= 18:
            posten = session.get(Posten, int(raw))
        if posten is None:
            return _admin_render(request, session, zug, fehler=t(
                "Bitte wähle den Posten für die verantwortliche Person.",
                "Please select an item for the item lead."))
    neu = Z.link_anlegen(session, name=name, rolle=rolle_wert)
    if posten is not None:
        Z.verantwortung_zuweisen(session, posten=posten, zugang=neu)
    session.commit()

    # Voller, verschickfertiger persönlicher Link (Name im Pfad, §8): absolute URL (`_basis_url`).
    link_url = _basis_url(request) + Z.link_pfad(neu)
    return _admin_render(request, session, zug, neuer_link={"name": neu.name, "pfad": link_url})
