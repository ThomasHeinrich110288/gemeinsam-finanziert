# Betrieb und Einbindung

[English](OPERATIONS.md) · [Bauplan](BAUPLAN.md) · [Lizenz](../LICENSE)

Eine Instanz betreut eine Gruppe und ein Projekt. Sie berechnet Beiträge, führt keine Zahlungen aus und prüft keinen Geldeingang. Solange sich Eingaben ändern, ändern sich auch die Ergebnisse. Klärt in der Gruppe, zu welchem Zeitpunkt ihr den Stand übernehmt und wer die Abwicklung übernimmt.

## Zwei Wege für eine andere Plattform

1. **Eigenständiger Dienst.** Betreibt die App unter einer eigenen HTTPS-Adresse wie `https://gruppe.example.org/`. Verlinkt aus der Plattform auf `/uebersicht` für den öffentlichen Stand. Persönliche Einladungen verschickt ihr separat und vertraulich. Die App verwendet absolute Pfade ab `/`. Ein Unterpfad wie `/projekte/42/` erfordert Anpassungen. Jede weitere Gruppe braucht eine eigene Instanz mit eigener Domain oder Subdomain, Datenbank, Sitzungsgeheimnis und eigenem Speicherbereich.
2. **Mechanik übernehmen.** Verwendet die reine Python-Funktion unten oder implementiert den [Bauplan](BAUPLAN.md) in eurem System. Der eigene Projektcode steht unter der MIT-Lizenz. Übernehmt die Lizenz- und Urheberhinweise und beachtet die separaten Lizenzen mitgelieferter Komponenten. Für die Plattform gibt es keine fertige SSO-Anbindung, Integrations-API oder Webhooks. Die HTML-Formulare sind kein stabiler Datenaustauschvertrag.

Die einbindende Plattform legt selbst fest, wie Menschen Zugang erhalten, ihn sperren oder wiederherstellen und wer wann die Abrechnung abschließt. Die Verwaltungsrollen der eigenständigen App sind dafür optional.

### Beispiel für die Berechnung im Backend

Nach der Installation aus dem Projektordner ausführbar. Zwei Personen bieten je 10 € an. Das Ziel beträgt 12,34 €. Das Ergebnis wird in **ganzen Cent** geprüft.

```python
from gemeinsam_finanziert.engine import Bereitschaft, Person, Posten, Snapshot, rechne

state = Snapshot(
    personen=(Person("a"), Person("b")),
    posten=(Posten("room", K_cent=1234),),
    bereitschaften=(
        Bereitschaft("a", "room", roh_cent=1000),
        Bereitschaft("b", "room", roh_cent=1000),
    ),
    rundung_euro=5,
)
item = rechne(state).fuer("room")
assert item is not None and item.luecke_cent == 0
assert sum(item.anteil_je_person.values()) == 1234
assert all(0 <= value <= 1000 for value in item.anteil_je_person.values())
```

Die Rundung bevorzugt das gewählte Raster und geht bei Bedarf bis zum Cent. Die Verwaltung hat keine Sonderbehandlung. Eine wirksame Bürgschaft steht separat in `buergschaft_je_person`. Rechnet sie beim eigenen Beitrag hinzu. Ohne Ziel (`K_cent=None`) gibt es noch keinen Beitrag. Ziel 0 bedeutet ausdrücklich 0 €.

Beim Einbau muss die Plattform stabile, projektinterne Personenkennungen, eindeutige Posten und höchstens eine Zeile je Person und Posten liefern. Prüft Berechtigungen und Beträge serverseitig. Lest für jede Neuberechnung einen konsistenten Datenstand. **Das Rechenergebnis enthält alle Einzelbeträge.** Gebt nur eigene Werte und die freigegebenen Summen aus. Nutzt dafür `aggregat.py` und die Projektionen in `web.py` als Referenz. Haltet die vollständigen Daten aus Browser, Telemetrie und Protokollen heraus.

## Lokal mit erfundenen Daten testen

Linux, Bash und Python ab 3.11 mit `venv` und `pip` genügen. Beim ersten Start werden Abhängigkeiten installiert. Verwendet ein frisches Datenverzeichnis. Führt die Befehle im Projektordner aus.

```bash
umask 077
export GF_DB="$(mktemp -d)/demo.db"
./start.sh 8000
```

Öffnet `http://127.0.0.1:8000/`, richtet das Beispiel ein und sichert den Verwaltungslink sofort. Legt einen Posten an. Öffnet einen neu erzeugten Teilnahmelink in einem **separaten Browserprofil**, damit die Verwaltung eingeloggt bleibt. Prüft in einem weiteren Fenster `/uebersicht`. Zum Stoppen Strg+C drücken. Dieselbe Shell behält den Pfad zur Demo bis zum Ende der Sitzung. Verwendet für dauerhaften Betrieb ein festes Verzeichnis.

## Einstellungen

| Variable | Verwendung |
|---|---|
| `GF_DB` | SQLite-Pfad. Standard ist `gemeinsam-finanziert.db` im Arbeitsverzeichnis. Im Container liegt die Datei unter `/data/gemeinsam-finanziert.db`. |
| `GF_SECRET` | Schlüssel für das Sitzungscookie. Bei fehlendem oder leerem Wert erzeugt die App pro Start einen neuen Schlüssel. Ein Neustart meldet dann alle ab. Bestehende persönliche Links bleiben gültig. Für Compose erforderlich, im Dauerbetrieb stabil und vertraulich halten. |
| `GF_BASE_URL` | Öffentliche Adresse ohne Unterpfad. Hinter dem Proxy fest auf die HTTPS-Adresse setzen. Sie bestimmt erzeugte Links und aktiviert sichere Cookies bei HTTPS. Ohne Vorgabe wird die Anfrageadresse verwendet. |
| `GF_HTTPS` | `1` erzwingt sichere Cookies. Richtet selbst kein TLS ein. Beim lokalen HTTP-Test weglassen. |
| `GF_SETUP_CODE` | Optionaler Code für die erste Einrichtung. Vor der Freigabe privat einrichten oder den Code vor dem ersten Start setzen. Sonst kann der erste Besucher die Verwaltung übernehmen. Nach der Einrichtung ist der Assistent gesperrt. |
| `GF_PORT` | Host-Port für Compose, standardmäßig 8000. Bei `./start.sh` den Port als Argument übergeben. |

Erzeugt für jedes Geheimnis einen eigenen Zufallswert. Speichert die Werte im Geheimnisspeicher eures Dienstes oder in einer geschützten Datei außerhalb des Repositorys mit Zugriff nur für das Dienstkonto. Gebt sie nie in Issues oder Testprotokollen weiter.

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

## Dienst starten

**Compose.** Stellt `GF_SECRET` in der Umgebung bereit, optional auch `GF_BASE_URL`, `GF_SETUP_CODE` und `GF_PORT`. Der Host stellt nur den lokalen Port bereit. Das benannte Volume `gf-daten` enthält die Daten. Verwendet je Instanz einen eigenen Compose-Projektnamen. Beim Neustart denselben Namen verwenden und das Volume erhalten.

```bash
docker compose up -d --build
curl -fsS "http://127.0.0.1:${GF_PORT:-8000}/healthz"
```

**Alternative mit systemd.** Installiert im Beispiel unter `/opt/gemeinsam-finanziert/app` per `python3 -m venv .venv` und `.venv/bin/python -m pip install .`. Legt ein Dienstkonto `gf` und ein nur dafür beschreibbares Verzeichnis `/var/lib/gemeinsam-finanziert` an. Setzt in `/etc/gemeinsam-finanziert.env` pro Zeile eine Variable, darunter `GF_DB=/var/lib/gemeinsam-finanziert/gf.db`. Verwendet einen Uvicorn-Worker mit lokaler SQLite-Datei.

```ini
[Unit]
Description=gemeinsam finanziert
After=network.target

[Service]
User=gf
Group=gf
WorkingDirectory=/opt/gemeinsam-finanziert/app
EnvironmentFile=/etc/gemeinsam-finanziert.env
ExecStart=/opt/gemeinsam-finanziert/app/.venv/bin/uvicorn gemeinsam_finanziert.app:app --workers 1 --host 127.0.0.1 --port 8000 --no-access-log
UMask=0077
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/gemeinsam-finanziert

[Install]
WantedBy=multi-user.target
```

Speichert die Unit unter `/etc/systemd/system/gemeinsam-finanziert.service`. Führt mit Verwaltungsrechten `systemctl daemon-reload` und `systemctl enable --now gemeinsam-finanziert` aus. Die Antwort von `/healthz` ist `ok`. Sie bestätigt nur, dass der Prozess antwortet.

**HTTPS vor der App.** Leitet auf dem gewünschten Host alle Pfade an den lokalen Port weiter. Beispiel für Caddy mit eigener Domain und passendem DNS-Eintrag, hier am Standardport der App.

```text
gruppe.example.org {
    reverse_proxy 127.0.0.1:8000
}
```

Verhindert das Zwischenspeichern persönlicher Seiten. Schaltet die Protokollierung von Pfaden und Anfrageparametern auch bei Proxy, Hosting und Fehlerüberwachung ab. Testet dies mit erfundenen Links. Vermeidet externe Analyse- und Vorschaudienste auf persönlichen Seiten.

## Sicherung, Wiederherstellung und Updates

Eine laufende SQLite-Datenbank kann Änderungen in einer WAL-Datei haben. Nutzt die SQLite-Backup-Funktion. Speichert dieses Beispiel als `snapshot.py` außerhalb des Repositorys. Es öffnet die Quelle nur lesend, verlangt einen neuen Zielpfad und prüft die Kopie. Verwendet ein privates Verzeichnis. Eine fehlgeschlagene Kopie darf nicht als Sicherung dienen.

```python
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

os.umask(0o077)
source, target = map(Path, sys.argv[1:])
with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
    src.execute("SELECT id FROM projekt LIMIT 1")
    target.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("integrity_check failed")
        if dst.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("foreign_key_check failed")
print("ok")
```

**Sicherungsprobe** für eine eingerichtete Testinstanz. Setzt `GF_DB` auf deren absoluten Dateipfad. Führt die Befehle im Verzeichnis von `snapshot.py` aus.

```bash
umask 077
probe="$(mktemp -d)"
python3 snapshot.py "${GF_DB:?}" "$probe/backup.db"
python3 snapshot.py "$probe/backup.db" "$probe/restored.db"
```

Startet im Projektordner eine getrennte Testinstanz mit `GF_DB="$probe/restored.db" ./start.sh 8011`, ohne produktive Umgebungsvariablen. Prüft mit einem Testlink, ob Posten, Beträge und Rollen stimmen. Der Assistent darf bei einem bereits eingerichteten Projekt nicht erscheinen. Für den Container könnt ihr das Skript über die Standardeingabe ausführen. Verwendet für jede Sicherung einen neuen Dateinamen.

```bash
file="gf-$(date -u +%Y%m%dT%H%M%SZ).db"
docker compose exec -T app python3 - /data/gemeinsam-finanziert.db "/data/$file" < "$HOME/snapshot.py" &&
  docker compose cp "app:/data/$file" "$probe/$file"
```

- Legt Sicherungsrhythmus und Löschfrist fest. Übertragt geprüfte Kopien verschlüsselt an einen getrennten Ort und entfernt überzählige Zwischenkopien. Die Datenbank enthält Namen, Zugänge und Beträge. Verwahrt die Dienstkonfiguration separat.
- Vor einem Update den alten Versionsstand dokumentieren, Schreibzugriffe anhalten und eine Sicherung prüfen. Installiert die geprüfte neue Version oder baut das Container-Image neu. Beim Start legt die App fehlende Tabellen und ergänzte Spalten an. Prüft anschließend die wichtigsten Abläufe.
- Zur Wiederherstellung den Dienst stoppen und den bisherigen Datenordner samt WAL-Dateien aufbewahren. Stellt die geprüfte Sicherung mit dem Skript in einem **frischen** Verzeichnis oder Volume unter dem erwarteten Datenbanknamen wieder her. Prüft Eigentümer und Berechtigungen. Startet die passende App-Version zuerst ohne öffentlichen Zugriff. Ein Rücksprung verliert spätere Eingaben und kann frühere Links wieder gültig machen.

## Vor der Freigabe

- [ ] Nur erfundene Testdaten verwenden. Die Tests mit `python -m pip install -e '.[dev]'` und `python -m pytest -q` in einer eigenen virtuellen Umgebung ausführen.
- [ ] Öffentliche Titel, Posten, Ziele und den auch ohne Zugang sichtbaren Kontakt prüfen. Personenbezogene Angaben aus öffentlichen Texten entfernen.
- [ ] Verwaltung, Teilnehmende, Postenverantwortung und öffentliche Übersicht getrennt prüfen. Wer einen persönlichen Link besitzt, kann ihn verwenden. Auch wer den Link erstellt hat, kann ihn behalten.
- [ ] Erklären, dass die Schwelle standardmäßig vier positive Bereitschaften zählt. Bei Schwelle 1 kann bereits eine einzelne Zusage sichtbar werden. Änderungen der Summe oder eine einzige wirksame Bürgschaft können Rückschlüsse ermöglichen. Bei 100 € Ziel und 70 € Zusagen kann der Absicherungshinweis bei einer einzigen bekannten bürgenden Person ihren Einsatz von 30 € verraten. Die App garantiert keine vollständige Anonymität.
- [ ] HTTPS, öffentliche Linkadresse, Cookies, Protokolle, Neustart und Wiederherstellung mit Testdaten prüfen. Vor einer echten Nutzung Verantwortung, Einwilligungen, Aufbewahrung und den Umgang mit verlorenen Links klären.
- [ ] Vor dem Veröffentlichen des Codes den vorgesehenen Git-Inhalt einschließlich Verlauf prüfen. Datenbanken, Sicherungen, Umgebungsdateien, persönliche URLs und interne Betriebsangaben ausschließen. Lizenzhinweise beilegen.
