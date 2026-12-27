# Sicherheit · Security

## Deutsch

Bei Verdacht auf einen Fehler, der private Daten, Zugänge oder die Integrität der Abrechnung betrifft, nutze im GitHub-Repository **Security → Report a vulnerability**. Hier findest du [GitHubs Anleitung zur privaten Meldung](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).

- Nenne die betroffene Version oder Commit-ID, die Auswirkung und das erwartete Verhalten. Verwende nur ein erfundenes Beispiel aus einer isolierten lokalen Umgebung.
- Halte persönliche Links, echte Namen und Beträge, Sitzungsdaten, Konfiguration, Datenbanken und Protokolle aus der Meldung heraus. Vermeide öffentliche Issues und Pull Requests zu ungeklärten Sicherheitsproblemen.
- Fehlt der Meldeknopf, bitte in einem neutralen Issue ausschließlich darum, die private Meldefunktion zu aktivieren. Bewahre die Details auf, bis der private Kanal verfügbar ist. Bei einem Vorfall in einer betriebenen Instanz informiere auch deren Betreiber über einen bereits bekannten privaten Kontakt.

**Für die Projektpflege.** Vor dem öffentlichen Start die private Meldefunktion aktivieren und ihre Verfügbarkeit prüfen. Meldungen vertraulich auf dem aktuellen Stand von `main` bewerten, eine Korrektur mit Regressionstest prüfen und betroffene Versionen sowie Aktualisierungshinweise bei Freigabe veröffentlichen. Für ältere Stände gibt es keine zugesagte Rückportierung.

## English

If a suspected defect affects private data, access or the integrity of contribution calculations, use **Security → Report a vulnerability** in the GitHub repository. See [GitHub’s private reporting instructions](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).

- Include the affected version or commit ID, impact and expected behaviour. Use only a fictional example from an isolated local environment.
- Omit personal links, real names and amounts, session data, configuration, databases and logs. Avoid public issues and pull requests about unresolved security concerns.
- If the button is missing, open a neutral issue asking only for private reporting to be enabled. Keep the details private until the channel is available. If an incident affects a deployed instance, also inform its operator using an established private contact.

**For maintainers.** Enable and verify private reporting before public launch. Assess reports privately against the current `main` branch, verify fixes with regression tests and publish affected versions and update instructions when releasing a fix. Backports to earlier versions are not guaranteed.
