"""Language-neutral parity vectors and cross-layer regressions for the MIT edition."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import create_engine, select

from gemeinsam_finanziert import db, web
from gemeinsam_finanziert.app import app
from gemeinsam_finanziert.engine import Bereitschaft, Person, Posten, Snapshot, rechne
from gemeinsam_finanziert.models import Zugang
from gemeinsam_finanziert.templating import euro_cent_strikt

cases = json.loads((Path(__file__).parents[1] / "docs/examples.json").read_text())


@pytest.mark.parametrize("case", cases, ids=lambda c: c["id"])
def test_reference_case(case):
    people = tuple(Person(str(i), ist_oberadmin=i == 0) for i in range(len(case["pledges"])))
    offers = tuple(Bereitschaft(p.id, "x", amount, guarantee) for p, amount, guarantee
                   in zip(people, case["pledges"], case["guarantees"], strict=True))
    for rows in (offers, offers[::-1]):
        result = rechne(Snapshot((Posten("x", case["target"]),), people, rows, case["grid"])).fuer("x")
        assert [result.anteil_je_person.get(p.id, 0) for p in people] == case["base"]
        assert [result.buergschaft_je_person.get(p.id, 0) for p in people] == case["extra"]
        assert (result.luecke_cent if result.phase == "B" else None) == case["gap"]


@pytest.mark.parametrize("amount", ["1e2", "1_0", "1.2,3", "1.234,567", "1 2", "2€0", "1e999999999"])
def test_invalid_amount(amount):
    assert euro_cent_strikt(amount) is None


def test_reject_inconsistent_remote_snapshots():
    a = Bereitschaft("a", "x", 50)
    for offers in [(a, a), (Bereitschaft("b", "x", 50),), (Bereitschaft("a", "x", -1),)]:
        with pytest.raises(ValueError):
            rechne(Snapshot((Posten("x", 50),), (Person("a"),), offers))


@pytest.fixture
def project(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'project.db'}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(db, "_engine", engine)
    db.init_db()
    with TestClient(app) as client:
        assert client.post("/einrichten", data={"titel":"Hall","name":"Admin"}).status_code == 200
        for title in ("Room", "Food"):
            client.post("/admin/posten", data={"titel": title})
        yield client
    engine.dispose()


def test_header_after_guarantee_and_old_form(project):
    project.post("/bereitschaft", data={"posten_id":1, "betrag":"10"})
    project.post("/posten/2/ziel", data={"betrag":"100"})
    project.post("/bereitschaft", data={"posten_id":2, "betrag":"20"})
    result = project.post("/buergschaft", data={"posten_id":2, "betrag":"90", "revision":1},
                          headers={"HX-Request":"true"})
    assert 'hx-swap-oob="outerHTML"' in result.text
    with db.session() as s:
        view = web.lade_sicht(s, s.exec(select(Zugang)).one())
        assert (view.beitrag_max_cent, view.gesamt_bereitschaft_cent) == (11000, 12000)
        assert view.posten[1].mein_anteil_cent == 10000
    project.post("/posten/2/ziel", data={"betrag":""})
    project.post("/posten/2/ziel", data={"betrag":"100"})
    stale = project.post("/buergschaft", data={"posten_id":2, "betrag":"80", "revision":1})
    assert "inzwischen geändert" in stale.text
    assert "100 €</span>" not in stale.text
    project.post("/posten/2/ziel", data={"betrag":"0"})
    assert 'action="/buergschaft"' not in project.get("/").text
    assert "Kein Beitrag nötig" in project.get("/uebersicht").text


def test_language_and_failed_writes(project):
    html = project.get("/?lang=en")
    assert html.headers["content-language"] == "en"
    assert "Enter a pledge" in html.text and "Bereitschaft eintragen" not in html.text
    assert "Not saved" in project.post("/bereitschaft", data={"posten_id":1, "betrag":"1e2"}).text
    assert "Please select an item" in project.post("/admin/link", data={"rolle":"posten_verantwortlich"}).text
    with db.session() as s:
        assert len(s.exec(select(Zugang)).all()) == 1
    assert "Bereitschaft eintragen" in project.get("/?lang=de").text


def test_public_coverage_and_threshold(project):
    project.post("/posten/1/ziel", data={"betrag":"100"})
    assert "Wir warten" not in project.get("/").text
    project.post("/buergschaft", data={"posten_id":1,"betrag":"20"})
    with db.session() as s:
        from gemeinsam_finanziert import models
        for i in range(4):
            s.add(Zugang(token=f"fiction-{i}"))
            s.commit()
            s.add(models.Bereitschaft(token=f"fiction-{i}", posten_id=1, betrag_cent=2000))
            s.commit()
            public = project.get("/uebersicht").text
            if i < 3:
                assert "zu 100 %" not in public and "80 €" not in public
                assert "posten__buerg" not in public
    assert "zu 80 % gedeckt" in public and "80 € von 100 € gedeckt" in public
    assert "Die Differenz ist durch Bürgschaften abgesichert." in public
    assert "posten__feier" not in public
    with db.session() as s:
        assert web.lade_oeffentliche_sicht(s).anzahl_gedeckt == 0
    project.post("/buergschaft", data={"posten_id":1,"betrag":"19.99"})
    partial = project.get("/uebersicht").text
    assert "zu 80 % gedeckt" in partial and "posten__buerg" not in partial
    project.post("/bereitschaft", data={"posten_id":1,"betrag":"19.99"})
    tiny = project.get("/uebersicht").text
    assert "zu 99 % gedeckt" in tiny and "posten__feier" not in tiny
    assert "posten__buerg" in tiny
    project.post("/bereitschaft", data={"posten_id":1,"betrag":"20"})
    full = project.get("/uebersicht").text
    assert "zu 100 % gedeckt" in full and "posten__buerg" not in full
    assert "posten__feier" in full
    project.post("/bereitschaft", data={"posten_id":1,"betrag":"0"})
    project.post("/buergschaft", data={"posten_id":1,"betrag":"100"})
    with db.session() as s:
        pledge = s.exec(select(models.Bereitschaft).where(models.Bereitschaft.token == "fiction-3")).one()
        s.delete(pledge)
        s.commit()
    assert "posten__buerg" not in project.get("/uebersicht").text
    private = project.get("/").text
    assert "posten__buerg muted" not in private
    assert "Davon 40 € aus deiner Bürgschaft." in private


def test_competing_writes_preserve_distinct_fields(project):
    project.post("/posten/1/ziel", data={"betrag":"100"})
    def write(path):
        with TestClient(app, cookies=dict(project.cookies)) as client:
            return client.post(path, data={"posten_id":1,"betrag":"20"}, follow_redirects=False).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(write, ["/buergschaft", "/bereitschaft"])) == [303, 303]
    with db.session() as s:
        assert web.lade_sicht(s, s.exec(select(Zugang)).one()).posten[0].mein_anteil_cent == 4000


def test_html_number_inputs_are_never_grouped(project):
    project.post("/posten/1/ziel", data={"betrag": "9.50"})
    for amount in ("1.000", "1,000", "1.000,00"):
        result = project.post("/posten/1/ziel", data={"betrag": amount})
        assert "Nicht gespeichert" in result.text
        assert 'value="9.50"' in result.text


def test_guarantee_only_and_target_reduction(project):
    project.post("/bereitschaft", data={"posten_id": 1, "betrag": "12"})
    project.post("/posten/2/ziel", data={"betrag": "100"})
    project.post("/buergschaft", data={"posten_id": 2, "betrag": "65"})
    for target, expected in (("100", 7700), ("50", 6200), ("100", 6200)):
        project.post("/posten/2/ziel", data={"betrag": target})
        with db.session() as s:
            view = web.lade_sicht(s, s.exec(select(Zugang)).one())
            assert view.offene_posten_anzahl == 2
            assert view.gesamt_bereitschaft_sichtbar
            assert view.beitrag_max_cent == expected
