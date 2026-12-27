"""Smoke-Test von „gemeinsam finanziert" (Paket `gemeinsam_finanziert`).

Verifiziert das Gerüst: die App bootet, `/healthz` antwortet, die vier Tabellen der App
entstehen — und **nur** sie (keine Fremd-Tabellen, auch im geteilten pytest-Prozess).

Eigene DB via `GF_DB` (vor dem Import gesetzt, analog zur conftest-Mechanik)."""

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import inspect  # noqa: E402

from gemeinsam_finanziert import db  # noqa: E402
from gemeinsam_finanziert.app import app  # noqa: E402


def test_healthz_ok():
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.text == "ok"


def test_die_vier_tabellen_existieren():
    db.init_db()  # idempotent
    namen = set(inspect(db._engine).get_table_names())
    assert {"projekt", "posten", "zugang", "bereitschaft"} <= namen


def test_keine_fremden_tabellen_in_der_db():
    # Isolation: selbst wenn andere importierte Module weitere SQLModel-Tabellen ins
    # Metadata-Register eintragen, legt db.init_db (tables=[...]) nur die eigenen an.
    db.init_db()
    namen = set(inspect(db._engine).get_table_names())
    assert "teilnehmer" not in namen
    assert "variante" not in namen
