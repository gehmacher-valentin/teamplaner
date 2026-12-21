# Entwicklung

Entwickelt und getestet wird auf demselben System wie im Betrieb: Ubuntu 24.04 LTS mit Python 3.12
und PostgreSQL 16 aus den Ubuntu-Paketen, dazu Node.js 22 für den Frontend-Build.

## Einrichtung

Einmalig:

```bash
sudo apt install python3 python3-venv postgresql postgresql-client gettext shellcheck
sudo -u postgres psql -c "CREATE ROLE teamplaner LOGIN CREATEDB PASSWORD 'teamplaner-dev'"
sudo -u postgres psql -c "CREATE DATABASE teamplaner OWNER teamplaner ENCODING 'UTF8' TEMPLATE template0"
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

`CREATEDB` braucht pytest für die Testdatenbank. Node.js 22 z. B. aus den Paketen von NodeSource oder
über nvm (Ubuntu 24.04 selbst hat nur Node.js 18).

## Start

In jeder neuen Shell Python-Umgebung und Entwicklungseinstellungen laden:

```bash
. .venv/bin/activate && set -a && . werkzeuge/entwicklung.env && set +a
```

Dann:

```bash
cd frontend && npm ci && npm run build && cd ..
python manage.py migrate
python manage.py demodaten
uvicorn teamplaner.asgi:application --reload --port 8000
```

Danach unter http://localhost:8000 anmelden. Die Demokonten stehen in der [README](../README.md#schnellstart). `demodaten --neu` leert die Datenbank vorher. Der Befehl läuft nur mit
`DJANGO_DEBUG=1` (Entwicklung) oder `TEAMPLANER_DEMO=1` (Test- und Demo-Umgebung), nie im Produktivbetrieb.

E-Mails verschickt der Versanddienst, in einer zweiten Shell: `python manage.py mails_versenden --dauerhaft`
(lädt Codeänderungen nicht selbst nach, dann neu starten). Ohne `EMAIL_HOST` geht nichts hinaus; zum
Ansehen der Mails einen lokalen SMTP-Fänger wie Mailpit starten und die Zeilen in
`werkzeuge/entwicklung.env` aktivieren.

Python-Änderungen lädt der Server automatisch neu. Für das Frontend `npm run watch` im
Ordner `frontend` laufen lassen.

## Tests

```bash
pytest                                         # Backend
ruff check .                                   # Code-Stil
shellcheck --severity=warning werkzeuge/*.sh betrieb/linux/teamplaner betrieb/linux/*.sh pruefung/linux/*.sh
cd frontend && npm test && npm run typecheck   # Frontend
cd frontend && npm run e2e                     # Browser-Tests (Playwright), siehe unten
```

`pytest` läuft mit einem schnellen Passwort-Hasher (`tests/conftest.py`), sonst kostet Argon2 je
Testkonto rund 0,1 s. Tests, die das Verfahren selbst prüfen, tragen `@pytest.mark.argon2`.

### Browser-Tests

Die Abläufe, die erst in der Oberfläche auffallen (Weiterleitungen, gerenderte Vorlagen,
Drag-and-drop, Live-Aktualisierung), prüft Playwright im Chromium:

```bash
cd frontend && npm run build
npx playwright install chromium    # einmalig
npm run e2e                        # alle Abläufe, etwa zwei Minuten
npx playwright test 04 --headed    # ein Ablauf, sichtbar
```

`npm run e2e` startet die Anwendung selbst (`werkzeuge/e2e-server.sh`): eigene Datenbank
`teamplaner_e2e` mit frischen Demodaten, eigener Ordner für Anhänge, Port 8010. Die
Entwicklungsdatenbank bleibt unberührt. Die Python-Umgebung muss aktiv sein.

Jeder Test scheitert bei Konsolenfehlern, nicht abgefangenen Ausnahmen und Antworten mit Status
ab 400 (`e2e/hilfen.ts`, `Waechter`); erwartete Fehler erlaubt ein Test ausdrücklich mit
`waechter.erlauben(...)`. Die Tests ändern Daten und laufen deshalb nacheinander. Rechte werden
weiterhin in `pytest` geprüft, nicht im Browser.

Service Worker sind in den Browser-Tests abgeschaltet (`serviceWorkers: "block"`), damit `page.route`
und der Wächter alle Anfragen sehen. Ablauf 13 (Web-App) schaltet ihn je Kontext ein; den Push-Dienst
ersetzt dort ein Stellvertreter im Browser.

GitHub Actions führt alles bei jedem Pull Request und jedem Push auf `main` aus
(`.github/workflows/tests.yml`), und zwar wie auf dem
Zielserver: Ubuntu 24.04 LTS mit Python 3.12 und PostgreSQL 16.

Für Rechteprüfung und Einteilungslogik sind automatische Tests Pflicht.

Rechte-Tests für Schreibzugriffe prüfen Status **und** Datenbankstand: ein 403 beweist nicht, dass nichts
geschrieben wurde, ein 2xx nicht, dass gespeichert wurde. Dafür gibt es in `tests/conftest.py`
`nichts_geaendert(objekt, Modell, ...)` (bzw. `unveraendert` und `anzahl_gleich`). Ebenfalls dort: die
Rollenkürzel `A, BL, P, M, L`, `angemeldet(konto)` (Django-Client) und die Fixture `client_fuer` (APIClient).

| Datei | Inhalt |
| --- | --- |
| `tests/test_rechte.py` | Rechtematrix je Rolle |
| `tests/test_planung_rechte.py` | Teamplaner-Ansichten und Freigaben |
| `tests/test_seiten_rechte.py` | serverseitige Abweisung je Rolle und Seite |
| `tests/test_routen.py` | jede Route ohne Anmeldung abgewiesen (läuft über alle URLs, kurze Ausnahmeliste mit Begründung) |
| `tests/test_kalender.py` | Feiertage, zählende Tage, Doppelbelegung |
| `tests/test_planung_api.py` | Einteilen, Verschieben, Konflikte, Feiertagsbestätigung, Protokoll |
| `tests/test_personen_reihenfolge.py` | Reihenfolge der Personen je Ansicht: manuell speichern und laden, neue Personen hinten, Rechte, „Alle Personen“, nach Gruppe (Gruppenreihenfolge, mehrere Gruppen, ohne Gruppe am Ende), Gruppen in den Listen sortieren |
| `tests/test_ablaeufe.py` | Einladung, Sperre, Erwähnungen, Konfliktschutz, Platzhalter (Weiterleitung der Benachrichtigungen), Meine Aufgaben mit betreuten Platzhaltern, Suche |
| `tests/test_uebersetzung.py` | englische Übersetzung vollständig und kompiliert |
| `tests/test_gantt.py` | Gantt-Freigaben, Termine, Abhängigkeiten, Ringschluss, Abgleich |
| `tests/test_mail.py` | E-Mail-Einstellungen, Versand, Einladung, Passwort vergessen |
| `tests/test_push.py` | Web Push: Verschlüsselung gegen das Beispiel aus RFC 8291, VAPID-Signatur, nur bekannte Push-Dienste, Geräte je Sitzung, Versand und Fehler, Abmelden, Service Worker, Seite ohne Netz |
| `tests/test_feiern.py`, `tests/test_foto.py` | Feieranimation, Profilfoto |
| `tests/test_tagesfreigabe.py` | Zeile „Tagesfreigabe“: eigenes Recht (Haken am Konto, nur Admin vergibt ihn, nur mit Teamplaner-Zugang), Protokoll, Stufen, Name, Ein- und Ausschalten |
| `tests/test_notizen.py`, `tests/test_bestellungen.py` | Notizen (Sichtbarkeit, Ordnerrechte als Funktion und über HTTP, Schreibzugriffe auf Fremdes, Freigabe nicht ohne Person mit Verwaltungsrecht und Rückfrage beim Austragen, Markdown, Längengrenze und Frist der Umwandlung) und Bestellungen (Prio, Liefertermin und Warnung, „bestellt“ ausfüllen, Lieferanten-Vorschläge) |
| `tests/test_heic.py` | HEIC-Fotos werden zu JPEG (Anhänge, Notiz-Anhänge, Profilfoto), Testbild in `tests/daten/` |
| `tests/test_kein_cache.py` | Notiz-Seiten, Notiz- und Aufgaben-Anhänge mit `Cache-Control: no-store`, Abmelden leert den Browser-Cache (`Clear-Site-Data`) |
| `tests/test_lightbox.py` | Nur Bild-Anhänge tragen `data-lightbox` für das Overlay (Aufgaben und Notizen), PDFs und andere Dateien nicht |
| `tests/test_mpo.py` | JPEGs mit Multi-Picture-Segment (Pillow: MPO) als Bild mit Vorschau, Anzeige im Browser, Korrigieren alter Anhänge mit `anhang_typen` |
| `tests/test_pdf_vorschau.py` | Vorschau der ersten Seite bei PDF-Anhängen: eine und mehrere Seiten, beschädigt, verschlüsselt, Zeit-, Speicher- und Rechenzeitgrenze, Rechte und Kopfzeilen der Vorschau-Adresse, Löschen mit Anhang, Aufgabe, Notiz, Ordner und beim Aufräumen, Nachtragen mit `pdf_vorschauen` |
| `tests/test_projektliste.py` | Projektpriorität, Navigation, Mitgliederauswahl, Aufgabe anlegen per Knopf, Protokoll „erledigt“, Posteingang im Kopf, Gesamtansicht |
| `tests/test_bereichsfreigaben.py` | Freigaben an ganze Bereiche (Teamplaner, Gantt, Notizordner, Projektmitglieder): neue Person im Bereich, Bereichswechsel, Maximum aus Person und Bereich, „Bearbeiten“ ab Planer:in, archivierte Konten, Admin, Formulare, Abfragen ohne N+1 |
| `tests/test_projektmitglieder.py` | Verantwortliche und Projektleitung automatisch als Mitglieder (Option je Projekt, nur hinzufügen, kein Nachziehen) |
| `tests/test_marke.py` | Name in Titel und Kopfzeile, Favicons und App-Icons verlinkt, Größen der PNG- und ICO-Dateien, Manifest |
| `tests/test_version.py` | Versionsanzeige auf der Seite „Über“ |
| `tests/test_schichten.py` | Abhängigkeitsrichtung der Apps, keine Importe aus fremden `views.py` |
| `tests/test_direkt_bearbeiten.py` | Aufgabendetail direkt bearbeiten, Konflikte, Toasts, Gantt-Einstellung am Konto |
| `tests/test_beschreibung_protokoll.py` | Beschreibung bearbeiten: ein Protokolleintrag und eine Benachrichtigung je Bearbeitung (Editor verlassen, Zeitüberschreitung im Versanddienst, andere Person dazwischen, andere Änderung derselben Person), nicht je Zwischenspeicherung |
| `tests/test_sicherheit.py` | Zwei-Faktor-Anmeldung und Notfallbefehl `zwei_faktor_zuruecksetzen`, Sitzungen, Konten übernehmen, Passwort-Links und Postausgang, Live-Verbindung (Ende des Streams bei ungültiger Sitzung, Filtern fremder Personen), ungültige Eingaben (400 statt 500, NUL-Zeichen) |
| `tests/test_admin_konten.py` | Admins herabstufen und deaktivieren, letzter Admin, Schutzfrist, Link per E-Mail, Adresse korrigieren, bereinigte Admins, Deaktivieren beendet Sitzungen, `konto_aendern` |
| `tests/test_email_wechsel.py` | Eigene E-Mail-Adresse: Passwort und Sperre, Bestätigungslink, Abbrechen, ohne E-Mail-Versand doppelte Eingabe |
| `tests/test_mailverlauf.py` | Protokollzeilen je E-Mail, Ausgabe des Versanddienstes, `mail_protokoll`, Einladung bei `konto_anlegen`, Seite „E-Mail-Versand“ |
| `tests/test_mail_versand.py`, `tests/test_organisation.py` | E-Mail-Versand global abschaltbar, Passwort-Link als QR-Code, Organisationsname |
| `tests/test_aufgabenbaum.py`, `tests/test_unteraufgaben.py`, `tests/test_seitenleiste.py` | Projektliste als Baum (Ziehen, Ebenen, Rechte), Unteraufgaben bis drei Ebenen, Aufgabendetail als Seitenleiste |
| `tests/test_termine.py` | Termine nachziehen: Hauptaufgaben, Nachfolger, Sammelaufgaben; Gantt-Daten mit zwei Ebenen |
| `tests/test_tagesinfo.py`, `tests/test_personen.py` | Info-Zeile im Teamplaner; Systemkonto, Personenauswahl mit Tippsuche |
| `tests/test_einstellungen.py` | Einstellungsbereich: Schalter, Farbschema (hell, dunkel, wie am Gerät), Listen-Editor, Kalender mit Zeiträumen, Personen, Freigaben, Ansichten |
| `tests/test_wiederholung.py` | Wiederkehrende Aufgaben: Regel (Monatsende, Intervalle, vierteljährlich und halbjährlich, Wochentage, Enddatum), Folgeaufgabe auf allen Wegen des Abhakens, kein Doppelanlegen, Unteraufgaben, nicht übernommene Daten, Eingabe im Detail |
| `tests/test_raeume.py` | Räume: Liste in den Einstellungen (anlegen, umbenennen, sortieren, löschen auch wenn verwendet), Auswahl im Aufgabendetail (Rechte, Verlauf, nicht in der Zeile), Übernahme in die Folgeaufgabe, Filter „Raum“ in der Projektliste allein und kombiniert |
| `tests/test_protokoll_kontext.py` | Änderungsprotokoll: Kontext neuer Einträge (Aufgabentitel, Projekt, Person), Feldnamen und Zeitraum, Link nur solange die Aufgabe existiert, ältere Einträge unverändert |
| `tests/test_vorlagen.py` | Vorlagen ohne mehrzeilige `{# #}`-Kommentare (erscheinen sonst als Text) |
| `tests/test_notizen_gemeinsam.py` | Notizen gemeinsam bearbeiten: Yjs-Änderungen speichern, nachholen und zusammenfassen, Anwesenheit, Stream (nur diese Notiz, endet ohne Freigabe), Rechte wie beim Bearbeiten |
| `tests/test_editor_formatierung.py` | Formatierung aus dem Editor: Überschriften, Schriftfarbe und Marker, Bereinigung der Beschreibungen (HTML) und Anzeige der Notizen (Markdown) |
| `tests/test_faelligkeit.py` | Fälligkeiten als „Gestern“, „Heute“, „Morgen“, überschrittene Termine rot, in Anzeige und Datumsfeldern |
| `tests/test_datum_leeren.py` | ×-Knopf an nicht verpflichtenden Datumsfeldern (Beginn, Fällig, Enddatum der Wiederholung, Bestellungen, Kalender), nicht bei Pflichtfeldern und der Fälligkeit wiederkehrender Aufgaben |
| `tests/test_mail_sammeln.py` | Benachrichtigungen innerhalb einer Minute als eine E-Mail, HTML-Teil der E-Mails |
| `tests/test_mail_verzoegerung.py` | E-Mail erst nach der Wartezeit und nur für ungelesene Benachrichtigungen; Aufgabe öffnen zählt als gelesen |
| `tests/test_kommentar_bearbeiten.py` | Eigene Kommentare bearbeiten: nur die Autor:in, Erwähnungen bleiben, nur neu Erwähnte benachrichtigt, Protokoll alt/neu, Löschen protokolliert |
| `tests/test_todos.py` | Persönliche To-do-Liste: anlegen, Reihenfolge, überfällig, abhaken und einblenden, fremde IDs 404, Aufräumen nach 30 Tagen |
| `tests/test_wochenbericht.py` | Wochenbericht: Abschnitte aus dem Protokoll (erledigt, neu, überfällig, verschoben, wieder geöffnet, gelöscht), Zeitraum, Unteraufgaben mit Pfad, Filter, Projektauswahl mit neuen und archivierten Projekten, Rechte und Menüpunkt, Einstellungen, Versand um 6:00 an den gewählten Tagen, E-Mail mit und ohne Änderungen |
| `frontend/src/teamplaner/*.test.ts` | Rasterlogik und Übersetzung im Browser |
| `frontend/src/editor/*.test.ts`, `frontend/src/lib/*.test.ts` | Gemeinsam bearbeiten (`gemeinsam-senden.test.ts`: Warteschlange, erneuter Versuch bei 5xx und offline, Neuladen bei 4xx, Abgleich nach fremden Änderungen, Anwesenheit), @-Erwähnungen (Auslösemuster, verstecktes Feld), Nachlauf nach dem Abhaken mit Fake-Timern, Markdown beim Einfügen, Editor-Rundlauf, Zitat, Spaltenbreiten, Personenauswahl, Vorschläge, Restzeit der Admin-Sitzung, nur die jüngste Ladeanfrage zählt (`neueste.ts`), Stand vom Server nach dem Neuladen (`sofort.ts`), Zähler nach dem Abhaken (`offenzaehler.ts`), Feieranimation ohne dieselbe Figur zweimal hintereinander (`feiern.ts`), Schatten und Scrollposition der Projektliste in der Navigation (`seitennav.ts`), Bild-Overlay für Anhänge (`lightbox.ts`: Öffnen nur bei normalem Klick, Blättern mit Grenzen, Zoom und Zurücksetzen, Schließen mit Fokus-Rückgabe), effektives Recht aus Person und Bereich im Freigaben-Bauteil (`freigaben.ts`), „über Bereich“ in der Personenauswahl (`personenauswahl.ts`) |
| `frontend/src/gantt/logik.test.ts` | Zeitachse, Zeilen, Pfeile (rot nur bei verletzten geplanten Terminen), Warnzeichen je Zeile |
| `frontend/e2e/01-rundgang.spec.ts` | alle Seiten der Navigation am Desktop und am Handy, Einstellungen, keine Vorlagenreste |
| `frontend/e2e/02-einladen.spec.ts` | Konto einladen, auch in der eigenen Rolle: Link erscheint einmal und funktioniert; auf die eigene Rolle anheben |
| `frontend/e2e/03-einteilen.spec.ts` | Teamplaner: aus der Palette ziehen, verschieben, verlängern, rückgängig, live bei einer zweiten Person; Freitext-Chip ziehen, Text eingeben und ändern; „Im Teamplaner einteilen“ stellt die Palette auf die Aufgabe und setzt die Filter zurück |
| `frontend/e2e/04-gantt.spec.ts` | Gantt: Warnzeichen bei Verletzung durch Einteilungen, Hinweis klappt am unteren Rand nach oben, Balken ziehen und Nachziehen, schnelle Änderungen, Abhängigkeit anlegen und entfernen |
| `frontend/e2e/05-aufgabe.spec.ts` | Aufgabe anlegen (Enter und Knopf), Seitenleiste, direkt bearbeiten, Erwähnung, Anhang, Posteingang |
| `frontend/e2e/06-notizen-bestellungen.spec.ts` | Notiz und Bestellung anlegen, bearbeiten, wiederfinden; Editor: Farben, Zitat, Link-Blase (zeigen, öffnen, bearbeiten, entfernen) |
| `frontend/e2e/07-notizen-gemeinsam.spec.ts` | Notiz gemeinsam bearbeiten |
| `frontend/e2e/08-darstellung.spec.ts` | Farbschema mehrfach umstellen: Auswahl und `data-theme` stimmen nach jedem Neuladen |
| `frontend/e2e/09-meine-aufgaben.spec.ts` | Abgehakte Aufgaben 5 s sichtbar, rückgängig, Folgeaufgabe danach (Meine Aufgaben, Projektliste); betreute Platzhalter in drei Breiten; Einteilungen nebeneinander |
| `frontend/e2e/10-anhaenge.spec.ts` | Anhänge über die Kachel: auswählen, ziehen, verwerfen, hochladen, zu große Datei, Auswahl in der Seitenleiste, Rückfrage beim Verlassen, Notizen; PDF mit Vorschau der ersten Seite (Aufgabe, Seitenleiste, Notiz) |
| `frontend/e2e/11-navigation.spec.ts` | Seitennavigation am Desktop: bleibt beim Scrollen stehen, nur die Projektliste scrollt, Verwaltung unten, aktives Projekt sichtbar, Scrollposition beim Seitenwechsel, niedriges Fenster (legt viele Projekte an, läuft deshalb nach den Abläufen mit Projektlisten) |
| `frontend/e2e/12-feiern.spec.ts` | Feieranimation: alle Figuren über „Nächste Figur“, Einhorn per Lottie, Abhaken feiert, auch bei „Bewegung reduzieren“ voll animiert |

Dazu prüft `shellcheck` die Betriebs- und Bauskripte.

## Aufbau

| Ordner | Inhalt |
| --- | --- |
| `kern/` | Basis für alle anderen Apps: Person, Konto, Rolle, Bereich, Gewerk (angezeigt als „Gruppe“), Raum, Protokoll; `rechte.py` = zentrale Rechteprüfung, `middleware.py` (Sitzung, Zwei-Faktor, CSP, Abweisen von NUL-Zeichen), `hilfen.py` (`als_zahl`, `TEXT_MAX_ZEICHEN`, `einstellungsseite`), `freigaben.py` (Freigaben je Ansicht an Konten und Bereiche, effektives Recht), `zwei_faktor.py`, Profilfotos |
| `projekte/` | Projekte, Abschnitte, Status, Aufgaben (Unteraufgaben = Aufgaben mit `eltern`); Projekt-Tags nur noch im Datenmodell, nicht in der Oberfläche; `dienste.py` (Schreiben mit Verlauf, Folgeaufgabe wiederkehrender Aufgaben), `wiederholung.py` (Regel, nächster Termin), `ansicht.py` (Aufgaben für Liste und Detail laden und aufbereiten), `seitenleiste.py` (Aufgabendetail neben der Liste), `wochenbericht.py` (Wochenbericht aus dem Protokoll: Webansicht, E-Mail, Versand), `termine.py` (Termine nachziehen: Hauptaufgaben über ihre Unteraufgaben, Nachfolger bei „A vor B“), `todos.py` (persönliche To-do-Liste unter „Meine Aufgaben“, Modell `ToDo`: nur die eigene Person, kein Protokoll) |
| `planung/` | Einteilung, Abwesenheit, Freitext, freie Tage, Ansichten; `kalender.py` (Feiertage, Regeln), `dienste.py` (Schreiben mit Prüfungen), `api.py`, `live.py` (SSE) |
| `zusammenarbeit/` | Kommentare, Erwähnungen, Anhänge, Benachrichtigungen mit Posteingang; `mail.py` (E-Mail-Kategorien und Versand, je E-Mail eine Protokollzeile), `mailverlauf.py` (Versandverlauf für Befehl und Einstellungsseite), `verlauf.py` (Kommentare und Änderungen als lesbare Einträge), `anhaenge.py` (Inhaltstyp, Anzeige im Browser, Dateien mit dem Anhang löschen), `pdf_vorschau.py` (erste Seite eines PDFs als Bild, gerendert in einem eigenen Prozess mit Grenzen: `pdf_vorschau_prozess.py`), `push.py` (Push-Geräte, Versand an die Geräte einer Person, nur an bekannte Push-Dienste), `webpush.py` (Protokoll: Verschlüsselung nach RFC 8291, VAPID nach RFC 8292, Versand mit urllib) |
| `gantt/` | Gantt-Ansichten mit Freigaben; `daten.py` (Abgleich, Verletzungen), `dienste.py` (Termine, Abhängigkeiten, neue Projekte in Gesamtansichten) |
| `notizen/` | Persönliche Notizen und freigegebene Gruppenordner; `rechte.py`, `markdown.py` (Markdown → bereinigtes HTML, mit Frist gegen aufwendige Eingaben) |
| `bestellungen/` | Bestellungsverfolgung (eine Liste für alle); `warnungen.py` (überschrittene Liefertermine) |
| `verwaltung/` | Oberste Schicht ohne eigene Modelle: Anmeldung, Passwort und Zwei-Faktor-Oberfläche, Personenverwaltung, Einstellungsseiten (`einstellungen.py`), Protokollseite, Speicherplatz, Navigation (`context_processors.py`), Aufräumen nach Fristen (`aufraeumen.py`); Versandverlauf der E-Mails (Seite „E-Mail-Versand“); Befehle `mails_versenden`, `mail_protokoll`, `konto_anlegen`, `konto_aendern`, `aufraeumen`, `pdf_vorschauen`, `anhang_typen`, `demodaten`, `lasttest` |
| `templates/` | Django-Templates (HTMX); die Seiten von `verwaltung` liegen unter `templates/kern/` |
| `frontend/` | Vite-Projekt: `src/main.ts` (alle Seiten), `src/teamplaner/` und `src/gantt/` (React), `src/editor/` (Tiptap), `src/sw/` (Service Worker, eigene `tsconfig.json` mit WebWorker-Typen; Django liefert ihn unter `/sw.js` aus), `src/lib/push.ts` (Web-App und Push im Browser); `e2e/` (Browser-Tests) |
| `locale/en/` | englische Übersetzung |
| `betrieb/linux/` | Linux-Server: Verwaltungsbefehl `teamplaner`, `installieren.sh`, Sicherung, systemd-Dienste, nginx-/Apache-Vorlagen, Konfigurationsvorlage |
| `pruefung/linux/` | Probeserver (Ubuntu 24.04) und Ablauf für die lokale Prüfung der Linux-Installation |
| `werkzeuge/` | Entwicklung: Installationsarchiv bauen (`paket-bauen.sh`), Abhängigkeiten sperren, Übersetzungswerkzeug, Entwicklungseinstellungen, Server für die Browser-Tests (`e2e-server.sh`) |

Abhängigkeitsrichtung (geprüft von `tests/test_schichten.py`):

```
verwaltung  ->  projekte, planung, gantt, notizen, bestellungen, zusammenarbeit  ->  kern
```

`kern` importiert aus keiner anderen App, und keine Fach-App importiert aus `verwaltung`. Braucht eine
Fach-App etwas aus der Verwaltung (z. B. den Einstellungsrahmen), gehört ein neutraler Helfer nach `kern`.

Grundregeln:

- Rechte nie in Templates oder im Frontend allein prüfen – immer über `kern.rechte`
  bzw. `planung.rechte` in View/API.
- Einteilungen und Abwesenheiten nur über `planung.dienste` ändern (Prüfungen,
  Versionskonflikt, Protokoll, Live-Meldung).
- Aufgaben über `projekte.dienste.aufgabe_speichern` ändern (Versionskonflikt, Verlauf).
- Nichts aus der `views.py` einer anderen App importieren. Gemeinsam genutzte Helfer gehören in ein
  eigenes Modul ohne View-Code (z. B. `zusammenarbeit/verlauf.py`, `projekte/ansicht.py`).
- IDs und Versionen aus Anfragen über `kern.hilfen.als_zahl` lesen: ungültige Eingaben ergeben 400
  oder 404, nie einen Fehler 500. Lange Freitexte auf `TEXT_MAX_ZEICHEN` begrenzen.

## Farben und Darkmode

Alle Farben stehen als CSS-Variablen in `frontend/src/styles/app.css` (`:root`), die dunklen Werte darunter unter
`:root[data-theme="dark"]` und – für „wie am Gerät“ – in `@media (prefers-color-scheme: dark)`. `data-theme` setzt
`templates/base.html` aus dem Konto (`Konto.farbschema`), deshalb blitzt beim Laden nichts hell auf. Neue Stile
verwenden nur Variablen, keine fest eingetragenen Farben. Die Projektfarben (`.pf-*`) folgen der Okabe-Ito-Palette
und bleiben auch bei Rot-Grün-Schwäche unterscheidbar; Doppelbelegungen tragen zusätzlich Schraffur, eine gestrichelte
Leiste und den Hinweis „N Tage doppelt belegt“ in der Personenspalte.

## Übersetzungen

Quelltexte sind deutsch. Neue Texte:

1. Django: in `gettext(...)`/`{% translate %}` einschließen, dann
   ```bash
   python manage.py makemessages -l en --ignore=frontend --ignore=static --ignore=staticfiles --ignore=tests --ignore=media --ignore=.venv
   ```
   englischen Text in `locale/en/LC_MESSAGES/django.po` eintragen (Texteditor oder Poedit),
   danach `python manage.py compilemessages --ignore=.venv`.
   `python werkzeuge/po_werkzeug.py pruefen locale/en/LC_MESSAGES/django.po` listet fehlende Übersetzungen.
2. Frontend: Schlüssel in `frontend/src/teamplaner/texte.ts` bzw. `frontend/src/lib/texte.ts`
   in beiden Wörterbüchern ergänzen.

## Neue Version veröffentlichen

Versionsnummern nach dem Schema `X.Y.Z`: Z für Fehlerbehebungen, Y für neue Funktionen,
X für große Umbrüche.

1. Tests lokal grün (siehe oben).
2. Installation lokal prüfen (Docker nur für die Probeserver; etwa 10 Minuten, beim ersten Mal
   länger, weil die Probeserver gebaut werden):
   ```bash
   bash pruefung/linux/pruefen.sh
   ```
   Baut das Installationsarchiv und spielt auf zwei nachgestellten Servern mit systemd wie
   dem Zielsystem (Ubuntu 24.04 LTS, Python 3.12, PostgreSQL 16) genau die Schritte aus
   [installation-linux.md](installation-linux.md) durch, als root mit umask 0077 wie auf
   gehärteten Servern: Datenbank, Installation, Webserver
   mit Zertifikat, Anmeldung und Live-Verbindung über HTTPS, Wartungsseite, Sicherung, Update
   mit Migration, Rücksprung ohne Datenverlust, defektes Update mit automatischem Rücksprung,
   Wiederherstellung, Python-Wechsel nach einem Upgrade der Distribution (`neu-aufbauen`),
   Neustart des Servers; außerdem wird ein PDF hochgeladen und seine Vorschau geprüft. Mit
   `ubuntu-nginx` folgt auf einem frischen Server das Update vom letzten veröffentlichten Release mit
   Daten auf den aktuellen Stand, der Rücksprung und das erneute Update (anderes Release: `VON=1.5.0`).
   `ubuntu-nginx` läuft mit nginx und den Standardpfaden, `ubuntu-apache`
   mit Apache und eigenen Pfaden für Konfiguration, Programm, Daten und Sicherungen. Am Ende muss
   je Server „ALLES OK“ stehen.
   Mit `BEHALTEN=1` bleiben die Probeserver stehen (`docker exec -it tp-linux-ubuntu-nginx bash`).
   Ohne Rechner mit Ubuntu 24.04 auf x86_64 läuft dieselbe Probe auf GitHub:
   `gh workflow run installationsprobe.yml` (`.github/workflows/installationsprobe.yml`).
3. Veröffentlichen:
   ```bash
   git tag v1.2.0
   git push origin v1.2.0
   ```

Der Workflow `.github/workflows/release.yml` führt alle Tests aus, baut auf Ubuntu 24.04 das
**Installationsarchiv** `teamplaner-1.2.0.tar.gz` mit Prüfsumme und hängt beides an den
Release-Eintrag auf GitHub (siehe [installation-linux.md](installation-linux.md#updates)).

Das Archiv lässt sich auch lokal bauen (Ergebnis in `dist/`):

```bash
werkzeuge/paket-bauen.sh 1.2.0
```

Datenbank-Migrationen sollten sich rückwärts ausführen lassen (bei `RunPython` eine
Rückwärtsfunktion angeben), damit `sudo teamplaner zurueck` ohne Datenverlust funktioniert.

## Abhängigkeiten aktualisieren

- Python: Bereiche in `requirements.in`/`requirements-dev.in`, gepinnte Versionen erzeugen mit
  `sh werkzeuge/abhaengigkeiten-sperren.sh` (mit Python 3.12)
- Frontend: `cd frontend && npm outdated && npm update`, danach `npm audit --omit=dev`.

## Lasttest

```bash
python manage.py lasttest
```

Legt vorübergehend 50 zusätzliche Personen mit Einteilungen und Abwesenheiten an, misst
Laden des Teamplaner-Rasters (4 Wochen, alle Personen) und Speichern einer Verschiebung und
rollt danach alles zurück. Ziele: Laden unter 2 s, Speichern unter 0,5 s.

## Bildschirmfotos

Die Bilder in `docs/bilder/` (README) entstehen aus der laufenden Entwicklungsumgebung mit
Demodaten, per Skript im installierten Chrome (`BROWSER=msedge` für Edge). Das Skript richtet die
Zwei-Faktor-Anmeldung der Bereichsleitung selbst ein (`frontend/werkzeuge/anmeldung.mjs`, auch von
den Browser-Tests genutzt) und braucht deshalb frische Demodaten:

```bash
python manage.py demodaten --neu
cd frontend && npm run bildschirmfotos
```

Welche Seiten mit welchem Konto aufgenommen werden, steht in `frontend/werkzeuge/bildschirmfotos.mjs`.
Den Server dafür mit `EMAIL_HOST` starten (z. B. `EMAIL_HOST=localhost`), sonst zeigt die Seite
Benachrichtigungen den Hinweis auf den fehlenden E-Mail-Versand. Datumsfelder folgen der Sprache des Browsers,
unter Linux ohne deutsche Systemsprache `LANG=de_AT.UTF-8 npm run bildschirmfotos`.
Nach größeren Änderungen an der Oberfläche neu aufnehmen.
