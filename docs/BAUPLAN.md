# Bauplan für gemeinsam finanziert 0.2

[English](BLUEPRINT.md) · [Prüfdaten](examples.json) · [Bedienung](ANLEITUNG.md) · [Integration](BETRIEB.md)

## 1. Auftrag an die implementierende Person oder das Sprachmodell

Baue für eine vertraute Gruppe eine Anwendung, die gemeinsame Kosten auf freiwillige Zusagen verteilt. Verwende diese Beschreibung als Verhaltensvertrag. Lege vor der Umsetzung zu jedem Abschnitt Tests mit erfundenen Personen an. Implementiere die Berechnung als reine Funktion, die Berechtigungen und freigegebenen Ansichten auf dem Server. Vergleiche die Ergebnisse mit §11. Programmiersprache, Speichertechnik und Gestaltung sind frei. Die genannten Pfade beschreiben die Referenzanwendung. Eine andere Plattform kann gleichwertige Aktionen anbieten.

Eine Instanz hat genau ein Projekt, eine Gruppe und Euro als Währung. Es gibt keine Kontobewegung, Zahlungsbestätigung, automatische Frist, eingefrorene Schlussabrechnung, Benachrichtigung, Identitätsprüfung oder gruppenübergreifende Verrechnung. Änderungen lösen eine Neuberechnung aus. Andere Geräte sehen den Stand beim nächsten Abruf. Die Gruppe entscheidet außerhalb der App über den Zeitpunkt der Zahlung.

## 2. Zustände und Beziehungen

| Objekt | Benötigte Daten und Bedingungen |
|---|---|
| Projekt | Titel bis 120 Zeichen, Beschreibung 3000, Kontakt 300, Infos und Links 2000, bevorzugte Rundung 5 oder 1 Euro, Anzeigeschwelle 1–99 mit Standard 4, gemeinsame Darstellungswahl |
| Zugang | Eindeutige unveränderliche Kennung, privater Link, Name bis 120, Rolle, Ankommen abgeschlossen ja/nein. Zwei Links mit demselben Namen sind unabhängige Zugänge. |
| Posten | Eindeutige Kennung, öffentlicher Titel bis 120, optionales Ziel K, optional ein verantwortlicher Zugang, Zielversion ab 0 |
| Zusage | Höchstens ein Datensatz je Zugang und Posten. Bereitschaft b und zusätzliche Bürgschaft g. Fehlende Werte zählen als 0. |
| Inhaltsseite | Eindeutige Kennung und eindeutiger Pfad, Titel bis 120, Inhalt bis 5000. Reihenfolge nach Anlage, ebenso bei Posten. |

Alle Beträge sind ganzzahlige Cent. Fehlendes Ziel und Ziel 0 sind verschiedene Zustände. Ein positiver Beitrag ist ein Rechenergebnis und wird nie als neue Zusage gespeichert. Kennungen dienen bei Gleichstand zur stabilen Sortierung, Namen nicht. In der Referenz ist der private Zugangsschlüssel auch die interne Personenkennung. Beim Nachbau mit Konten stabile projektinterne IDs verwenden.

## 3. Einrichtung und Zugang

1. Ohne Verwaltung führt der Start zur einmaligen Einrichtung. Verlange einen nichtleeren Projekttitel und einen Namen. Beschreibung und Kontakt sind optional. Erkläre vor dem Speichern die Öffentlichkeit von Titel, Posten, Zielen und Kontakt. Ein konfigurierter Einrichtungscode muss stimmen. Bei Fehlern Felder außer Code erhalten, keine Teilanlage. Unbekannte Rundung fällt auf 5, unlesbare Schwelle auf 4, sonst begrenze sie auf 1 bis 99.
2. Erzeuge Projekt und ersten Verwaltungszugang atomar. Bei paralleler Einrichtung gewinnt nur eine Anfrage. Danach ist die Einrichtung gesperrt. Die erste Verwaltung ist angemeldet und hat das Ankommen abgeschlossen. Zeige ihren geheimen Link einmal zum Sichern, den öffentlichen Überblick getrennt und den Weg zur Verwaltung.
3. Persönliche Links enthalten mindestens 128 zufällige Bits aus einem Betriebssystemgenerator. In der Referenz gilt `/persoenlicherlink/{name}/{token}`, kurz `/z/{token}`. Der lesbare Namensanteil entscheidet über keine Berechtigung. Gültiger Link ersetzt den Zugang im Browser und führt zu `/`. Speichere den Zugang in einer signierten Sitzung. Abmelden entfernt die lokale Sitzung. Der Link bleibt gültig. Erzeuge keine öffentliche Linkliste.
4. Ein neuer Zugang sieht zuerst die Begrüßung mit Namen, Beschreibung, Infos, Links und Kontakt. „Zur Übersicht“ merkt den Abschluss am Zugang, über Geräte hinweg. Die Seite bleibt über `/ankommen` erreichbar. Fehlender Zugang zeigt eine Erklärung mit optionalem Kontakt. Ein unbekannter persönlicher Link liefert 404. Es gibt keine automatische Wiederherstellung verlorener Links. Ein Ersatzlink übernimmt keine Einträge und sperrt den alten Link nicht.
5. Deutsch ist voreingestellt. Deutsch und Englisch wechseln über `?lang=de` oder `?lang=en`. Die Wahl bleibt im Browser erhalten. Auch Hinweise und Hilfen wechseln, selbst erfasste Inhalte bleiben unverändert.

## 4. Eingeben, ändern, zurückziehen

- **Ohne Ziel (A)** kann jede eingeladene Person ihre Bereitschaft eingeben, ändern oder zurückziehen. Es gibt keinen berechneten Beitrag, keine Lücke, keine Bürgschaft. Schweigen entspricht 0. Die individuelle Bereitschaft bleibt privat.
- **Mit Ziel (B)** wird sofort gerechnet. Bei K = 0 zahlt niemand, es gibt keine Feier und kein Bürgschaftsformular. Bereitschaften bleiben gespeichert. Bei positivem Ziel kann jede Person zusätzlich bürgen, auch mit Bereitschaft 0. Eine Bürgschaft ist je Person auf das Ziel begrenzt. Zeige die gespeicherte Höhe und den aktuell wirksamen Teil getrennt.
- **Übergänge** sind jederzeit möglich. Eine Erhöhung lässt gespeicherte Zusagen unverändert. Eine Senkung begrenzt jede Bürgschaft dauerhaft auf das neue Ziel. Beim Leeren des Ziels erlöschen alle Bürgschaften dieses Postens. Bei erneutem Setzen muss neu gebürgt werden. Bereitschaften bleiben erhalten. Veränderte Ziele erhöhen die Zielversion. Veraltete Ziel- und Bürgschaftsformulare der Oberfläche erhalten eine Aufforderung zur erneuten Eingabe.
- **Geldfelder** nehmen 0 bis 1.000.000 € mit bis zu zwei Dezimalstellen an. Keine Gleitkommarechnung. Die Oberfläche verwendet Dezimalfelder ohne Tausendertrennung. Der Kompatibilitätsparser versteht auch sauber gruppierte deutsche und englische Zahlen. Leeres Betragsfeld oder 0 zieht jeweils nur die bearbeitete Zusage zurück. Zum vollständigen Ausstieg müssen beide Felder geleert werden. Beim Ziel bedeutet leer wieder A, 0 dagegen B.
- **Fehler** lassen den gültigen Stand unverändert. Bestätige erfolgreiche Änderungen am richtigen Posten. Aktualisiere die zugehörigen Zahlen und die persönliche Zusammenfassung aus demselben Stand. Weise falsche Rollen vor dem Schreiben zurück. Serialisiere gleichzeitige Änderungen. Bei Änderungen am selben Zusagefeld gewinnt die letzte gültige Speicherung. Bewahre das jeweils andere Feld.

## 5. Verteilung einer Runde

Eingaben sind Bedarf D in Cent, nichtnegative Angebote x je stabiler Kennung und ein bevorzugtes Raster. Sei S die Summe der Angebote. Alle Rollen haben dieselbe Obergrenze.

1. D = 0 ergibt überall 0. Bei S ≤ D wird jedes Angebot vollständig genutzt, auch bei ungeraden Cent. Es bleibt D − S offen. Das deckt auch S = 0 ab.
2. Bei S > D probiere nacheinander die Schrittweiten 500, 100, 1 Cent. Bei gewählter 1-€-Rundung beginne bei 100. Pro Versuch das **gesamte** Ergebnis neu aus den Originalwerten berechnen. Überspringe ein Raster, wenn D kein Vielfaches der Schrittweite G ist.
3. Berechne pro Person ganzzahlig `q, r = divmod(D * x, S * G)`. Starte mit `q * G`. Kandidaten für genau einen zusätzlichen Schritt sind Personen mit r > 0 und `(q + 1) * G <= x`.
4. Es fehlen `(D - Summe der Startwerte) / G` Schritte. Gibt es zu wenige Kandidaten, versuche das feinere Raster. Sonst sortiere nach r absteigend und bei Gleichstand nach stabiler Zeichenketten-ID aufsteigend. Gib den ersten so vielen Kandidaten je G, wie Schritte fehlen. Beende die Runde. Ein Cent ist stets ausreichend.
5. Invarianten je Runde sind `0 <= Anteil <= Angebot` für alle und `Summe Anteile = min(D,S)`. Weder Verwaltung noch Verantwortliche übernehmen Sonderreste. Identische Eingaben ergeben unabhängig von der Lieferreihenfolge identische Anteile.

Beispiel mit vier IDs a bis d und je 4 € Angebot bei 15 € Bedarf. Im 5-€-Raster ist kein Aufrunden erlaubt. Bei 1 € startet jede Person mit 3 €. Die ersten drei bekommen je 1 € hinzu. Mit 15,01 € Bedarf ergeben sich 3,76 €, 3,75 €, 3,75 €, 3,75 €.

## 6. Erste Runde

Rechne jeden Posten für sich. Ohne Ziel ist nur die Summe B der Bereitschaften relevant. Sonst rufe §5 mit D = K und x = b auf. Merke die Anteile a und L = K − Σa. Keine Priorität zwischen Posten, kein Übertrag eines Überschusses. In der App gibt es keinen Gesamtregler. Ein optionaler Kompatibilitätsparameter der Python-Engine bleibt im Produkt immer leer.

## 7. Zweite Runde und eigener Beitrag

Nur bei L > 0 wende §5 erneut mit D = L, x = g und demselben bevorzugten Raster an. Die Obergrenze für hinterlegte Garantien ist K, das Gewicht wird vor der Verteilung **nicht** auf L gekürzt. Bei L = 0 sind alle Zusatzanteile z gleich 0. Ergebnis je Person ist a + z. Endlücke = L − Σz. Immer gilt Σ(a + z) + Endlücke = K. Weder eine Bereitschaft noch eine Bürgschaft wird überschritten.

Beispiel mit 300 € Ziel und 200 € Bereitschaften. Bea bürgt für 180 €, Ali für 20 €. Die 100 € Lücke verteilen sich auf 90 € und 10 €. Mit 90 € und 10 € Bürgschaft wäre das Ergebnis dasselbe. Mit 18 € und 20 € bleiben 62 € offen. Zieht Bea alles zurück, trägt Ali höchstens 20 €. Steigen die normalen Zusagen auf 300 €, wird keine Bürgschaft mehr gebraucht.

## 8. Rechte und Aktionen

| Akteur | Erlaubt |
|---|---|
| Alle ohne Link | Öffentlichen Überblick und Zugangshinweis lesen. Bei frischer Instanz Einrichtung nach §3. |
| Teilnahme | Eigene Werte und geschützte Summen lesen, eigene Bereitschaft und Bürgschaft ändern, Ankommen und Zusatzseiten lesen. |
| Postenverantwortung | Zusätzlich Ziel des aktuell zugewiesenen Postens setzen, ändern, leeren. |
| Verwaltung | Zusätzlich alle Ziele pflegen, Posten anlegen, Links erzeugen, Verantwortung beim Erzeugen zuweisen, Projekttexte und gemeinsame Darstellung ändern, Inhaltsseiten anlegen, ändern und löschen. Keine Ansicht fremder Einzelbeträge. |

Bei einer neuen Zuweisung verliert der frühere Zugang die Verantwortung für diesen Posten und bleibt teilnahmeberechtigt. Ein Verantwortungslink benötigt einen gültigen Posten. Weitere Verwaltungslinks haben dieselben Verwaltungsrechte. Die Einrichtung legt Rundung und Schwelle fest. Es gibt keine Oberfläche für spätere Änderungen dieser Einstellungen, Postenlöschung, Linkwiderruf oder Listen ausgegebener Links.

Projekttexte verwenden Leerzeilen für Absätze, Infos und Links je eine Zeile. Links nur bei http oder https, sonst Text. Inhaltsseiten erzeugen ihren Pfad aus Wunsch oder Titel. Kleinbuchstaben, ä/ö/ü/ß zu ae/oe/ue/ss, Folgen außerhalb a–z und 0–9 durch einen Bindestrich ersetzen, Randstriche entfernen. Rückfall `seite`. Bei Kollision -2, -3 usw. anhängen. Beim Bearbeiten die eigene Seite vom Vergleich ausnehmen. Freitext immer als Text behandeln. Eine unbekannte Seite liefert für eingeladene Personen 404.

## 9. Freigabe und Rundung der Gruppenwerte

Öffentlich sind Projekttitel, Postentitel, Ziel und Phase. Der Zugangshinweis kann den Kontakt nennen. Zähle pro Posten nur verschiedene Zugänge mit positiver Bereitschaft. Reine Bürgschaften zählen nicht. Unter der Schwelle bleiben Summe, Anzahl Beitragender, Deckung, Lücke, wirksame Bürgschaften, Prozentwert und Feier verborgen. Öffentlich erscheint ein neutraler Wartehinweis, persönlich erst nach eigener positiver Bereitschaft. Eigene Beträge und eigener Beitrag bleiben persönlich sichtbar.

Ab der Schwelle zeige B kaufmännisch auf volle Euro gerundet. Bei gesetztem Ziel runde die Differenz max(0, K − B) **vor** Bürgschaften auf ganze Euro **auf**, höchstens auf K. Angezeigte Deckung = K minus angezeigte Lücke. Nur wenn B < K und die Restlücke nach Runde zwei exakt null ist, einen separaten positiven Hinweis auf Absicherung anzeigen. Keine Bürgschaftssumme, keine Restlücke nach Runde zwei, keine Negativmeldung. Bei K = 0 oder ohne Ziel entfällt der Hinweis. Alle diese Werte sind Anzeigen, keine Eingabe für die Abrechnung. Die öffentliche Prozentzahl ist bei K > 0 der abgerundete Quotient 100 × angezeigte Deckung / K. Ohne Lücke und bei K > 0 Erfolg melden, bei angezeigter Bereitschaftssumme ab 130 % des Ziels zusätzlich die Überdeckung hervorheben.

Öffentliche Zähler nennen Anzahl Posten, Anzahl ohne und mit Ziel sowie Anzahl sichtbar voll gedeckter positiver Ziele. Es gibt keine Personennamen aus Zugängen, Einzelwerte, Eingabefelder oder Änderungszeitpunkte im öffentlichen Überblick. Auch in der Verwaltung stehen keine fremden Betragslisten. Betreibende mit Datenbankzugriff, Inhaber eines fremden Links und Beobachtende einzelner Änderungen können dennoch Informationen erhalten. Schwelle 1 hebt den Gruppenschutz auf. Eine einzelne Bürgschaft kann aus dem Hinweis zusammen mit der Differenz ableitbar sein. Auch der eigene Beitrag kann unter der Schwelle Rückschlüsse erlauben.

## 10. Persönliche Zusammenfassung

- Über mindestens zwei Posten mit eigener positiver Bereitschaft oder Bürgschaft die Summe aller eigenen Bereitschaften plus aller hinterlegten Bürgschaften zeigen. Das ist der zugesagte Rahmen.
- Basisbetrag = eigene Anteile über Posten mit K > 0 und B ≥ K. Zeige ihn oberhalb 0. Ein Posten, der erst mit Bürgschaften gedeckt ist, zählt hier noch als offen. Auch die Basis ist eine Momentaufnahme.
- Bei sichtbarem Rahmen oder Basisbetrag und mindestens einem eigenen offenen Posten mit positivem Potenzial zeige Anzahl und Szenariospanne. Unten steht die Basis. Oben addiere für offene Posten ohne Ziel die eigene Bereitschaft, für solche mit Ziel höchstens `min(K, b + g)`. K = 0 trägt nichts bei. Beispiel mit 10 € Bereitschaft ohne Ziel und 20 € plus 90 € Garantie für einen Posten zu 100 €. Rahmen 120 €, Spanne 0–110 €, aktueller Beitrag am zweiten Posten 100 €, wenn sonst niemand zusagt.

## 11. Abnahmetests

Die Datei [examples.json](examples.json) ist sprachunabhängig. Jedes Objekt ist ein einzelner Posten. Die Reihenfolge der Arrays bezeichnet die stabilen IDs „0“, „1“ usw. Eingaben sind `grid` in Euro, `target` in Cent oder null, `pledges` und `guarantees` in Cent. Erwartet werden `base` und `extra` je Person und `gap` als Endlücke. Bei fehlendem Ziel bedeutet null keine Abrechnung. Die Nullen sind dann Platzhalter. Prüfe jede Zeile zusätzlich in umgekehrter Eingabereihenfolge bei festen IDs.

Teste als durchgängigen Ablauf mit getrennten Browserprofilen Einrichtung, Einladung, erstes und erneutes Ankommen, zwei Posten, Wechsel A → B → A → B, Rückzug, Verantwortungswechsel und gleichzeitiges Speichern. Bei drei positiven Bereitschaften bleibt der Gesamtstand verborgen. Viermal 20 € plus eine wirksame Garantie über 20 € bei 100 € Ziel zeigen 80 % Deckung und den Hinweis, aber keinen Erfolg. Bei 19,99 € Garantie entfällt nur der Hinweis. Nach Rückzug einer Bereitschaft verschwindet die Deckungsanzeige. Prüfe beide Sprachen, schmale und breite Anzeige sowie Bedienung ohne JavaScript.

## 12. Referenz der Zugänge

| Aktion | Pfad |
|---|---|
| Einrichtung und persönliche Übersicht | GET und POST /einrichten, GET / |
| Link öffnen und lokal abmelden | GET /persoenlicherlink/{name}/{token}, GET /z/{token}, GET /abmelden |
| Begrüßung und Inhalte | GET /ankommen, POST /ankommen/abschluss, GET /seite/{pfad} |
| Eigene Zusagen | POST /bereitschaft und /buergschaft mit posten_id und betrag |
| Ziel | POST /posten/{posten_id}/ziel mit betrag. Ziel und Bürgschaft senden die aktuelle revision. |
| Verwaltung | GET /admin, POST /admin/texte, /admin/theme, /admin/posten, /admin/link, /admin/seite, /admin/seite/{id}, /admin/seite/{id}/loeschen |
| Öffentlichkeit und Betriebsprüfung | GET /uebersicht, GET /healthz |

Alle Geld- und Verwaltungsänderungen laufen serverseitig. Normale Formulare funktionieren ohne JavaScript. Teilaktualisierungen ersetzen nach eigener Eingabe Posten und Zusammenfassung gemeinsam. Die Darstellungshilfe und das Kopieren eines Links sind optionale Erleichterungen. Für einen plattformneutralen Einbau siehe [Betrieb und Einbindung](BETRIEB.md).
