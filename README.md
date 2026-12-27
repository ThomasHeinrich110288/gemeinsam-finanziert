# gemeinsam finanziert

[English](README.en.md) · [Anleitung](docs/ANLEITUNG.md) · [Bauplan](docs/BAUPLAN.md) · [Einbindung und Betrieb](docs/BETRIEB.md) · [Mitwirken](CONTRIBUTING.md)

Eine Gruppe möchte gemeinsam einen Raum, Verpflegung oder eine Reise finanzieren. Jede Person gibt pro Posten an, wie viel sie höchstens übernehmen möchte. Sobald die Kosten bekannt sind, berechnet die App die Beiträge. Geld sammelt die Gruppe selbst ein.

**Ein Beispiel.** Der Raum kostet 300 €. Die Bereitschaften ergeben 200 €. Zwei Menschen bieten zusätzlich Bürgschaften von 180 € und 20 € an. Nur die fehlenden 100 € werden auf sie verteilt. Sie übernehmen 90 € und 10 €. Steigen die normalen Zusagen auf 300 €, sinken beide Zusatzbeiträge auf 0 €.

## Lokal ausprobieren

Für Linux mit Bash und Python ab 3.11 einschließlich venv und pip. Im entpackten Projektordner ausführen. Beim ersten Start werden Abhängigkeiten installiert.

```bash
./start.sh
```

Öffne [die lokale App](http://127.0.0.1:8000/). Lege ein Testprojekt mit erfundenen Daten an und sichere den Verwaltungslink sofort. Erstelle einen Posten und eine Einladung. Öffne die Einladung in einem anderen Browserprofil. Den öffentlichen Stand findest du unter [Überblick](http://127.0.0.1:8000/uebersicht). Mit Strg+C beendest du die App. Die lokale Datenbank bleibt erhalten. Bei belegtem Port hilft etwa `./start.sh 8011`.

## Für Gruppen und Plattformen

- **Eine Instanz je Projekt.** Betrieb mit FastAPI, SQLite und einem Uvicorn-Worker. Eine Docker-Compose-Konfiguration liegt bei. Deutsch und Englisch, auch ohne JavaScript bedienbar.
- **Übernahme in eine Plattform.** Verlinke die eigenständige Anwendung oder verwende die [reine Python-Berechnung](gemeinsam_finanziert/engine.py) im eigenen Backend. Für einen unabhängigen Nachbau gibt es einen [gestaltungsfreien Bauplan](docs/BAUPLAN.md) und [zehn Rechenbeispiele](docs/examples.json). Eine fertige SSO- oder Webhook-Anbindung ist nicht enthalten.
- **Grenzen.** Jeder persönliche Link erlaubt Zugriff auf die zugehörigen Angaben. Es gibt keinen Linkwiderruf in der Oberfläche. Projekttitel, Postentitel und Ziele sind öffentlich. Die Gruppensummen erscheinen standardmäßig ab vier positiven Bereitschaften. Einzelne Änderungen und Bürgschaften können Rückschlüsse ermöglichen. Wer Datenbankzugriff hat, kann die Angaben lesen.
- **Vor dem Einsatz** privat einrichten, HTTPS, Geheimnisse, Protokollierung und Wiederherstellung gemäß [Betriebsanleitung](docs/BETRIEB.md) prüfen. Die Fassung ist für frische Instanzen vorbereitet. Bestehende Zusagen können bei einer Umstellung anders verteilt werden.

## Mitarbeit und Herkunft

[Änderungen](CHANGELOG.md) · [Tests und KI-Beiträge](CONTRIBUTING.md) · [Agentenanleitung](AGENTS.md) · [Verhaltenskodex](CODE_OF_CONDUCT.md) · [Vertraulich melden](SECURITY.md)

Konzept von Thomas Heinrich. Die Fassung geht auf den Retreat-Prototyp und [gemeinsam-finanziert auf Codeberg](https://codeberg.org/ThomasHeinrich/gemeinsam-finanziert) zurück. Code und Dokumentation wurden mit Claude und Codex entwickelt. Die Anwendung selbst benötigt kein Sprachmodell.

Der eigene Code und die Dokumentation dieser Ausgabe stehen unter [MIT](LICENSE). Bei Übernahme Lizenz und Urheberhinweise mitführen. Für Schriften, Symbole und HTMX gelten [eigene Lizenzen](THIRD_PARTY.md).
