"""gemeinsam finanziert — eine kleine, selbst gehostete App für gemeinschaftliche Finanzierung.

Eine Gruppe finanziert gemeinsam die Posten eines Vorhabens: jede:r erklärt privat eine
**Bereitschaft** (wie viel sie/er höchstens geben würde), die App zeigt die laufende Summe,
und sobald ein konkreter Betrag feststeht, teilt sie ihn **fair, gedeckelt und auf runde
Euro gerundet** auf — es wird nie mehr verlangt als nötig und nie mehr als zugesagt.

Fachkonzept und Invarianten: `docs/BAUPLAN.md` (im Code als „Legacy §…" referenziert).
"""

from __future__ import annotations

__version__ = "0.2.0"
APP_NAME = "gemeinsam finanziert"
