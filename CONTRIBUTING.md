# Mitwirken · Contributing

[English](#contributing-in-english) · [Verhaltenskodex / Code of conduct](CODE_OF_CONDUCT.md) · [Sicherheit / Security](SECURITY.md)

## Auf Deutsch mitwirken

Du kannst einen unklaren Satz melden, ein Rechenbeispiel beisteuern, übersetzen oder Code schreiben. Issues und Pull Requests (PRs) sind auf Deutsch oder Englisch willkommen. Bitte verwende ausschließlich erfundene Gruppen und Zahlen. Melde vertrauliche Probleme gemäß [SECURITY.md](SECURITY.md).

### Von der Idee zur Änderung

1. **Beschreibe den Ablauf.** Wer tut was, was passiert und was wäre hilfreicher? Nenne die betreffende Stelle im [Bauplan](docs/BAUPLAN.md). Bei einer neuen Regel erkläre zuerst in einem Issue, wer dadurch etwas anderes sehen, entscheiden oder bezahlen würde. Warte dafür die fachliche Entscheidung ab.
2. **Arbeite auf einem eigenen Branch.** Halte die Änderung klein. Schreibe bei einem Fehler einen Test, der zuerst fehlschlägt. Rechne mindestens ein Beispiel unabhängig von der Implementierung nach. Ergänze einen Gegenfall, etwa eine zurückgezogene Bereitschaft. Prüfe Obergrenzen, die Gesamtsumme und die jeweiligen Ansichten.
3. **Prüfe den Ablauf aus Sicht der Beteiligten.** Die Kernfunktionen müssen auch ohne JavaScript laufen. Probiere geänderte Formulare auf einem schmalen Bildschirm mit Tastatur aus. Prüfe beide Sprachen, auch bei Fehlern. Lade Ressourcen lokal und verzichte auf Tracking. Vermeide zusätzliche personenbezogene Daten.
4. **Halte beide Fassungen aktuell.** Ändere betroffene Hilfetexte und Anleitungen auf Deutsch und Englisch. Dokumentiere beschlossene Regeln mit demselben Zahlenbeispiel in beiden Bauplänen. Gib die Quelle und die Lizenz von Fremdmaterial an.
5. **Bitte um Prüfung.** Beschreibe im PR die Folgen, durchgeführte Tests und offene Fragen. Eine zweite Person prüft das Verhalten anhand des Beispiels und der Gegenfälle vor dem Zusammenführen. Bei reinen Textänderungen genügen passende Prüfungen von Inhalt, Links und Übersetzung.

### Lokale Prüfung

Verwende einen frischen Checkout mit Python ab 3.11. Die automatische Prüfung läuft mit Python 3.11, 3.12 und 3.14. Diese Befehle gelten für Bash.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pip check
bash -n start.sh
HYP_PROFILE=ci python -m pytest -q
python -m pip wheel --no-deps --wheel-dir dist .
```

Starte für einen manuellen Test in derselben Umgebung eine leere lokale Instanz mit `GF_DB="$(mktemp -d)/demo.db" ./start.sh`. Vermeide eine Umgebung mit Einstellungen aus dem Echtbetrieb.

### Beiträge mit KI

KI-Unterstützung ist freiwillig. Für jede Einreichung übernimmt ein Mensch die Verantwortung. Gib bei KI-Einsatz das Werkzeug und den bearbeiteten Teil an. Beschreibe, welche Annahme du selbst geprüft hast und wie. Du brauchst keine Prompts oder Gesprächsprotokolle zu veröffentlichen. Verwende nur Material, das du an das Werkzeug weitergeben darfst. Echte Projektdaten, Einladungslinks, Zugangsdaten und private Berichte bleiben draußen.

Ein geeignetes Beispiel für einen PR wäre „KI half beim englischen Hilfetext. Ich habe die Bedeutung mit dem deutschen Bauplan verglichen und die Anzeige bei leerem und ausgefülltem Feld in beiden Sprachen kontrolliert.“ Die [Arbeitsanleitung für Agenten](AGENTS.md) beschreibt den Prüfablauf.

Mit deiner Einreichung bestätigst du, dass du deinen eigenen Beitrag unter der [MIT-Lizenz](LICENSE) zur Nutzung, Änderung und Weitergabe bereitstellen darfst und dies tust. Für ausgewiesene Drittkomponenten gelten ihre jeweiligen Lizenzen.

## Contributing in English

You can report confusing wording, contribute a worked example, translate or write code. Issues and pull requests (PRs) are welcome in English or German. Use fictional groups and amounts only. Follow [SECURITY.md](SECURITY.md) for confidential reports.

### From idea to change

1. **Describe the workflow.** Who does what, what happens and what would help? Cite the relevant section of the [blueprint](docs/BLUEPRINT.md). For a new rule, open an issue first and explain whose visibility, decisions or payments would change. Wait for a decision on that rule.
2. **Use a separate branch.** Keep changes focused. For a bug, write a failing test first. Work out at least one example independently of the implementation. Add a contrasting case such as a withdrawn pledge. Check individual limits, the total and what each person sees.
3. **Check the experience.** Core tasks must work with JavaScript disabled. Try changed forms on a narrow screen and with a keyboard. Check both languages, including errors. Serve assets locally, avoid tracking and minimise personal data.
4. **Keep both languages current.** Update affected help and instructions in English and German. Document approved rules with the same worked example in both blueprints. Credit sources and identify third-party licences.
5. **Request review.** Include the impact, tests run and open questions in the PR. Before merging, a second person checks behaviour against the examples and edge cases. For text-only changes, check the relevant content, links and translation.

### Local checks

Use a fresh checkout with Python 3.11 or later. CI runs on Python 3.11, 3.12 and 3.14. The following commands use Bash.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pip check
bash -n start.sh
HYP_PROFILE=ci python -m pytest -q
python -m pip wheel --no-deps --wheel-dir dist .
```

For manual testing in the same environment, start an empty local instance with `GF_DB="$(mktemp -d)/demo.db" ./start.sh`. Keep production configuration out of your test environment.

### AI-assisted contributions

AI is optional. A human takes responsibility for every submission. If you use AI, identify the tool and the part it helped with. Explain which assumption you checked yourself and how. There is no need to publish prompts or transcripts. Share only material you have permission to send to that tool. Keep real project data, invitation links, credentials and private reports out of the conversation.

For example, a PR could say “AI helped draft the English help text. I checked the meaning against the German blueprint and reviewed the form with an empty and a completed field in both languages.” The [agent guide](AGENTS.md) describes the verification process.

By submitting, you confirm your right to offer your own contribution for use, modification and redistribution under the [MIT licence](LICENSE) and grant that permission. Identified third-party components retain their own licences.

## Browserprüfung / Browser checks

Optional unter Linux in der aktiven Testumgebung. Die Prüfung startet eigene kurzlebige Server mit erfundenen Daten und vergleicht beide Sprachen, Darstellungen, Bildschirmgrößen sowie die Bedienung mit und ohne JavaScript.

Optional on Linux in the active test environment. The check starts temporary servers with fictitious data and compares both languages, themes, viewport sizes and operation with and without JavaScript.

```bash
python -m pip install playwright
python -m playwright install chromium
python scripts/browser.py
```
