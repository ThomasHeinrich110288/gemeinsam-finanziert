"""Test-Setup: isolierte, frische SQLite-DB je Lauf (nicht die Dev-`gemeinsam-finanziert.db`).

conftest.py wird von pytest vor der Test-Sammlung geladen — der `GF_DB`-Reset
unten muss VOR jedem App-Import laufen, da `gemeinsam_finanziert/db.py` die Engine beim
Import aus der Env-Variable baut.
"""

import os
import pathlib
import tempfile

import pytest
from hypothesis import settings

# Kein Testlauf darf eine über die Umgebung gesetzte Datenbank verwenden.
_workspace = tempfile.TemporaryDirectory(prefix="gf-test-")
os.environ["GF_DB"] = str(pathlib.Path(_workspace.name) / "test.db")
for key in ("GF_SETUP_CODE", "GF_BASE_URL", "GF_SECRET", "GF_HTTPS"):
    os.environ.pop(key, None)

# --------------------------------------------------------------------------- #
# Hypothesis settings profiles (selectable via HYP_PROFILE env, default: dev).
#   dev       — few examples, fast: the per-commit gate and quick local loops.
#   ci        — derandomized + no deadline: reproducible, used in checks.
#   overnight — many examples + print_blob: deep nightly / loop-end runs.
# Explicit per-test @settings(...) still override these.
# --------------------------------------------------------------------------- #
settings.register_profile("dev", max_examples=20, deadline=None)
settings.register_profile("ci", max_examples=200, derandomize=True, deadline=None)
settings.register_profile(
    "overnight", max_examples=1000, deadline=None, print_blob=True
)
settings.load_profile(os.environ.get("HYP_PROFILE", "dev"))


@pytest.fixture
def onboarding():
    """Schließt die **Ankommens-Ebene** für einen Client ab (Hilfsfunktion).

    Solange ein Beteiligungs-Link den Eingangs-Fluss (Begrüßung → ggf. mehr → Link-Frage) nicht
    abgeschlossen hat, zeigt `/` die Ankommens-Seite statt der Posten-Übersicht
    (`Zugang.onboarding_fertig`). Tests, die die **Übersicht** prüfen, rufen das einmal je
    Client/Token auf. Funktioniert mit `TestClient` (Cookie trägt den Token) wie mit `httpx`;
    ohne Cookie kann der Token via `token=` mitgegeben werden (Query-Pfad). Der Status wird
    pro Zugang in der DB gemerkt → einmal je Token genügt, auch über Clients hinweg."""
    def _go(client, token=None):
        params = {"token": token} if token else None
        client.post("/ankommen/abschluss", params=params)
        return client
    return _go
