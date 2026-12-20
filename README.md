# <img src="docs/marke/tagora-symbol.svg" width="32" height="32" alt=""> Tagora

[![Tests](https://github.com/gehmacher-valentin/teamplaner/actions/workflows/tests.yml/badge.svg)](https://github.com/gehmacher-valentin/teamplaner/actions/workflows/tests.yml)

**Aufgaben und Wochenplanung für Teams.** Projekte und Aufgaben, dazu ein Teamplaner, in dem Aufgaben per
Drag-and-drop auf Personen und Tage gezogen werden, mit Feiertagen, Abwesenheiten, Doppelbelegung und
Live-Aktualisierung für alle. Oberfläche auf Deutsch und Englisch, zum Selbsthosten.

![Teamplaner: Personen × Tage mit Einteilungen und Abwesenheiten; rechts die Aufgaben zum Einteilen](docs/bilder/teamplaner.png)

## Funktionen

**Teamplaner**
- Aufgabe auf Person und Tag ziehen, Balken verschieben (mit Umschalttaste kopieren), verlängern, kürzen, alles rückgängig machbar
- Eine Aufgabe beliebig oft einteilen: mehrere Personen parallel, auch mit Unterbrechungen
- Österreichische Feiertage automatisch, zusätzliche freie Tage, Abwesenheiten ohne Grund, Freitext-Einträge je Person (z. B. „Schulung“, nur als Hinweis);
  Wochenenden sichtbar und wie Feiertage behandelt
- Info-Zeile je Tag für alle sichtbar, optional eine Zeile „Tagesfreigabe“ mit frei wählbarem Namen und
  eigenen Stufen
- Doppelbelegung wird markiert, nie verhindert
- Ansichten mit Freigaben je Person oder ganzem Bereich (gilt auch für später aufgenommene): nicht sehen, nur sehen
  oder bearbeiten
- Reihenfolge der Personen je Ansicht für alle: per Griff ziehen oder nach Gruppe (Reihenfolge der Gruppen in den Einstellungen)
- Lesekalender für alle ohne Planungsrecht, Tagesansicht am Handy, Drucken (A4 quer, eine Woche je Seite)
- Änderungen erscheinen sofort bei allen, die die Ansicht offen haben

**Projekte und Aufgaben**
- Projekte mit Abschnitten, Status und Priorität 1–10; Aufgaben mit Verantwortlichen, Gruppe, Raum, Schätzung,
  Fälligkeit, Unteraufgaben und Anhängen
- Raum frei eintragbar mit Vorschlägen; neue Namen landen in der Raumliste, Admins führen Schreibweisen zusammen
- Projektmitglieder einzeln oder als ganzer Bereich; Verantwortliche und Projektleitung kommen
  automatisch dazu (je Projekt abschaltbar)
- Direkt in der Liste bearbeiten und per Drag-and-drop sortieren, Filter (auch nach Raum), Volltextsuche
- Aufgabendetail als Seitenleiste neben der Liste
- Persönliche To-do-Liste unter „Meine Aufgaben“, nur für die eigene Person: Titel, optional Datum, abhaken;
  Abgehakte werden nach 30 Tagen gelöscht
- Wiederkehrende Aufgaben: täglich, wöchentlich, monatlich, vierteljährlich, halbjährlich, jährlich; beim Abhaken
  entsteht die nächste
- Arbeitstage-Widget: an welchen Tagen an einer Aufgabe gearbeitet wird
- Kommentare mit @-Erwähnungen, eigene nachträglich bearbeitbar (als „bearbeitet“ gekennzeichnet, alt und neu im Protokoll),
  Verlauf jeder Aufgabe, Posteingang als Glocke in der Kopfzeile
- Wochenbericht ab Planer:in: erledigte, neue, überfällige, verschobene, wieder geöffnete und gelöschte Aufgaben
  der letzten 7 Tage in ausgewählten Projekten, als Webansicht und auf Wunsch per E-Mail an gewählten Wochentagen

**Gantt-Diagramm**
- Projektübergreifend, mit eigenen Ansichten und Freigaben
- Abhängigkeiten „A vor B“, auch zwischen Projekten; überschneidende Termine rot, Einteilungen, die eine
  Abhängigkeit verletzen, mit Warnzeichen
- Unter jedem Balken der tatsächlich eingeteilte Zeitraum; Termine durch Ziehen ändern

**Notizen und Bestellungen**
- Persönliche Notizen (sieht niemand sonst, auch kein Admin) und freigegebene Gruppenordner,
  mit Markdown, Schriftfarbe, Marker und Anhängen
- Gemeinsame Bestellliste mit Status von „offen“ bis „erhalten“, Prio, Liefertermin mit Warnung bei
  Überschreitung und Vorschlägen für den Lieferanten; jede Änderung im Protokoll

**Außerdem**
- Feste Rollen: Admin, Bereichsleitung, Planer:in, Mitarbeiter:in, Lesend; Rechte werden immer
  auf dem Server geprüft
- Platzhalter-Personen ohne Konto, z. B. für Aushilfen
- Einladung und „Passwort vergessen“ per E-Mail; Benachrichtigungen per E-Mail und Push fein einstellbar.
  E-Mail erst, wenn eine Benachrichtigung nach 5 Minuten auf der Webseite noch ungelesen ist
- Als App installierbar (Home-Bildschirm am iPhone und Android, Desktop): Push-Benachrichtigungen auf Handy
  und Rechner ohne fremden Dienst, Zahl der ungelesenen am App-Symbol, Hinweisseite ohne Netz
- Am Handy ein einzeiliger Kopf (Logo, Glocke, Menü); Suche und Konto stehen im Menü, das als eigene Fläche
  über der Seite liegt
- Profilfoto, Feieranimation beim Abhaken (beides optional); iPhone-Fotos (HEIC) werden beim Hochladen zu JPEG
- Anhänge als Kacheln mit Vorschau: Fotos und bei PDFs die erste Seite; Fotos öffnen im Overlay mit
  Blättern, Zoom und Download
- Änderungsprotokoll, in der Datenbank gegen Ändern und Löschen geschützt
- Admin-Übersicht der Anhänge nach Größe und Datum, um Speicherplatz freizugeben
- Admin-Liste der Notizordner, die niemand mehr verwalten kann (nur noch lesende oder archivierte Konten), mit Hinweis in den Einstellungen: freigeben oder löschen

**Sicherheit**
- Zwei-Faktor-Anmeldung mit Authenticator-App: Pflicht für Admin und Bereichsleitung, für alle
  anderen freiwillig; Ersatzcodes für den Notfall
- Sperre nach wiederholten Fehlversuchen, je Konto und je IP-Adresse
- Angemeldet bleiben bis 30 Tage; Admins nach 60 Minuten ohne Aktivität abgemeldet, die Restzeit steht
  in der Kopfzeile und lässt sich per Klick zurücksetzen
- Konten ändern nur für Personen mit niedrigerer Rolle; andere Admins lassen sich nur herabstufen oder
  deaktivieren, ihre Passwort-Links gehen nur per E-Mail an die hinterlegte Adresse
- Eigene E-Mail-Adresse ändern nur mit Passwort und Bestätigungslink an die neue Adresse
- Löschfristen: Protokolle und Benachrichtigungen nach einem Jahr, persönliche Daten
  deaktivierter Konten nach drei Monaten
- Strenge Content-Security-Policy, geprüfte Datei-Uploads

## Ansichten

| | |
| --- | --- |
| ![Projekt-Aufgabenliste mit Abschnitten, Verantwortlichen, Gruppe, eingeteilten Tagen und Status](docs/bilder/projekt.png) | ![Aufgabendetail mit Arbeitstage-Kalender, Abhängigkeiten und Unteraufgaben](docs/bilder/aufgabe.png) |
| **Aufgabenliste**: direkt bearbeiten, sortieren, filtern | **Aufgabendetail**: Arbeitstage, Abhängigkeiten, Unteraufgaben |
| ![Gantt-Diagramm über mehrere Projekte mit Abhängigkeitspfeilen](docs/bilder/gantt.png) | ![Teamplaner-Ansicht mit Bereichen, Personen und Freigaben je Person](docs/bilder/ansicht.png) |
| **Gantt-Diagramm**: Abhängigkeiten auch zwischen Projekten | **Teamplaner-Ansichten**: wer was sehen und bearbeiten darf |
| ![Lesekalender ohne Planungsrecht](docs/bilder/kalender.png) | ![Einstellungen für E-Mail-Benachrichtigungen](docs/bilder/konto.png) |
| **Kalender**: für alle ohne Planungsrecht | **Einstellungen**: Profil, Sicherheit, Benachrichtigungen, Darstellung |
| ![Persönliche Notiz mit Markdown-Überschrift, Liste und Zitat; links Gruppenordner](docs/bilder/notizen.png) | ![Bestellliste mit Prio, Bedarf, Projekt, Lieferant, überschrittenem Liefertermin in Rot und farbigem Status](docs/bilder/bestellungen.png) |
| **Notizen**: persönlich oder in freigegebenen Gruppenordnern | **Bestellungen**: eine Liste für alle, sortiert nach Status |

<img src="docs/bilder/handy.png" alt="Teamplaner am Handy: Tagesansicht mit den Einteilungen je Person" width="240" align="right">

**Am Handy** zeigt der Teamplaner eine Tagesansicht: Tag wählen, sehen, wer woran arbeitet,
Karte antippen öffnet die Aufgabe. Eingeteilt wird am Desktop. Zum Home-Bildschirm hinzugefügt,
läuft Tagora wie eine App, mit Push-Benachrichtigungen (iPhone ab iOS 16.4).

Die Bilder zeigen Demodaten mit Platzhalternamen.

<br clear="right">

## Installation

Tagora läuft direkt auf einem Linux-Server (Ubuntu 24.04 LTS, Python 3.12, PostgreSQL 16) mit
systemd hinter nginx oder Apache: [docs/installation-linux.md](docs/installation-linux.md).
Wöchentliche Sicherung und Updates auf Befehl sind dabei: Vorher wird gesichert, und startet die neue
Version nicht, geht es automatisch zurück.

Tagora hieß früher Teamplaner. Technisch heißt die Anwendung weiter `teamplaner` (Befehl, Dienste,
Pfade, Umgebungsvariablen); bestehende Installationen laufen ohne Umstellung weiter.

## Schnellstart

Entwicklungsumgebung auf Ubuntu 24.04 mit Python 3.12, PostgreSQL 16 und Node.js 22; einmalige
Einrichtung (Datenbank, Python-Umgebung) in [docs/entwicklung.md](docs/entwicklung.md#einrichtung).

```bash
cd frontend && npm ci && npm run build && cd ..
. .venv/bin/activate && set -a && . werkzeuge/entwicklung.env && set +a
python manage.py migrate
python manage.py demodaten
uvicorn teamplaner.asgi:application --reload --port 8000
```

Dann http://localhost:8000 öffnen. Demo-Konten (nur lokal), Passwort jeweils `Teamplaner-Demo-2026`:

| Konto | Rolle |
| --- | --- |
| `bereichsleitung@example.test` | Bereichsleitung: sieht und plant alles |
| `planer@example.test` | Planer:in: plant die Produktion |
| `mitarbeiter@example.test` | Mitarbeiter:in: Lesekalender, eigene Aufgaben |
| `lesend@example.test` | Lesend |
| `admin@example.test` | Admin: zusätzlich Personen, Rollen, Einstellungen |

Admin und Bereichsleitung richten bei der ersten Anmeldung die Zwei-Faktor-Anmeldung ein
(Authenticator-App). E-Mails werden lokal nur mit eingerichtetem `EMAIL_HOST` verschickt
(siehe `werkzeuge/entwicklung.env`).

Tests und alles Weitere: [docs/entwicklung.md](docs/entwicklung.md).

## Technik

Python mit Django 5.2 LTS, PostgreSQL, Django-Templates mit HTMX für die Formularseiten, React mit
TypeScript für Teamplaner und Gantt-Diagramm, Live-Aktualisierung per Server-Sent Events und
PostgreSQL `LISTEN/NOTIFY`. Web-App mit Service Worker, Push über Web Push (VAPID, verschlüsselt nach
RFC 8291) direkt an die Push-Dienste der Browser. Tests mit pytest, vitest und Playwright.

## Lizenz

Copyright (C) 2026 Valentin Gehmacher. GNU Affero General Public License, Version 3 oder später
([LICENSE](LICENSE)). Enthaltene Fremdwerke: [THIRD-PARTY.md](THIRD-PARTY.md). Sicherheitslücken bitte wie
in [SECURITY.md](SECURITY.md) beschrieben melden.

Konzept und Entwicklung: Valentin Gehmacher. Programmiert mit KI-Unterstützung (Claude Code von Anthropic).
Grafiken der Feieranimation: Fluent Emoji von Microsoft (MIT-Lizenz), Einhorn „Unicorn Rainbow“ von Praveen Singh
(LottieFiles, Lottie Simple License).
