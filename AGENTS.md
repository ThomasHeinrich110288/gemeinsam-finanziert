# Anleitung für KI-Agenten · AI agent guide

## Deutsch

Diese Anleitung gilt für das gesamte Repository. Lies [Mitwirken](CONTRIBUTING.md), den betroffenen Abschnitt im [Bauplan](docs/BAUPLAN.md) und die vorhandenen Tests.

1. Beschreibe die gewünschte Änderung mit einer erfundenen Gruppe. Leite den Sollwert aus dem Bauplan ab. Melde Widersprüche zwischen Dokumentation, Tests und Code. Triff keine eigene Produktentscheidung darüber, wer was sieht, entscheidet oder zahlt.
2. Verwende eine isolierte lokale Testumgebung. Öffne keine echten Datenbanken, Sicherungen, privaten Meldungen oder Konfigurationsdateien mit Geheimnissen. Leite keine Daten an weitere Dienste weiter.
3. Ändere nur die nötigen Dateien. Halte die Geldrechnung in ganzzahligen Cent oder exakten Brüchen in der Rechenschicht. Prüfe Berechtigungen serverseitig. Reiche den Vorlagen ausschließlich die für die jeweilige Ansicht benötigten Daten. Teste auch die öffentliche Ansicht und kleine Gruppen.
4. Ergänze Regressionstests. Verändere eine bestehende Erwartung nur bei einer belegten Regeländerung oder einem belegten Fehler der Erwartung. Erkläre den Grund. Halte die deutsche und englische Fassung synchron, einschließlich Fehlermeldungen und Beispielen.
5. Führe die passenden [Prüfungen](CONTRIBUTING.md) aus. Berichte über geänderte Dateien, Annahmen, Soll- und Istwerte, Testbefehle und verbleibende Lücken. Kennzeichne übersprungene Prüfungen. Überlasse Freigabe und Zusammenführung einem Menschen. Veröffentliche oder installiere die App auf einem Server nur auf ausdrücklichen Auftrag.

## English

This guide applies throughout the repository. Read [Contributing](CONTRIBUTING.md), the affected section of the [blueprint](docs/BLUEPRINT.md) and existing tests.

1. Describe the requested change with a fictional group. Derive expected results from the blueprint. Report conflicts between documentation, tests and code. Leave product decisions about who sees, decides or pays what to humans.
2. Use an isolated local test environment. Keep real databases, backups, private reports and configuration containing secrets closed. Do not forward data to additional services.
3. Limit edits to necessary files. Keep money calculations in the calculation layer using integer cents or exact fractions. Check permissions on the server. Pass templates only the data that the current viewer needs. Test the public view and small groups too.
4. Add regression tests. Change an existing expectation only for a documented rule change or a demonstrated error in that expectation. Explain why. Keep German and English aligned, including error messages and examples.
5. Run the relevant [checks](CONTRIBUTING.md). Report files changed, assumptions, expected and actual results, test commands and remaining gaps. Identify skipped checks. Leave approval and merging to a human. Publish or deploy only when explicitly instructed.
