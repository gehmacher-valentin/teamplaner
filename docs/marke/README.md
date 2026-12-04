# Marke: Logo und Icons

Symbol „Agora“: vier Planungsbalken um einen offenen Platz, an dem sich das Team trifft.
Wortmarke in IBM Plex Sans SemiBold, als Pfade (keine Schrift nötig; Lizenz siehe
[THIRD-PARTY.md](../../THIRD-PARTY.md)).

## Aufbau

Alles im 32er-Raster mit geraden Werten, damit das Symbol bei 16, 32 und 48 px auf ganzen Pixeln liegt:

- Kachel 32 × 32, Eckenradius 6
- Rand 4, Balken 6 breit und 16 lang, Fugen 2, Eckenradius der Balken 2
- offener Platz in der Mitte von 10 bis 22, drehsymmetrisch um (16, 16)
- Wortmarke: x-Höhe 12 = Höhe des Platzes, Grundlinie auf 22, Abstand zum Symbol 8

## Dateien

In diesem Ordner, für Doku, Website und Drucksachen:

| Datei | Zweck |
| --- | --- |
| `tagora-symbol.svg` | Symbol mit Kachel |
| `tagora-symbol-ohne-kachel.svg` | Symbol auf dunklem Grund (`#1A1D1B` oder dunkler) |
| `tagora-logo.svg` | Symbol und „tagora“ auf hellem Grund |
| `tagora-logo-auf-dunkel.svg` | dasselbe auf dunklem Grund |
| `tagora-team.svg`, `tagora-team-auf-dunkel.svg` | Variante „tagora.team“ |

In der Anwendung (`static/`, eingebunden über `templates/teile/icons.html`):

| Datei | Zweck |
| --- | --- |
| `favicon.svg` | Favicon für moderne Browser |
| `favicon.ico` | Fallback mit 16, 32 und 48 px |
| `apple-touch-icon.png` | 180 px, randlos (iOS rundet selbst ab) |
| `manifest.json` | Name und Icons für „Zum Startbildschirm hinzufügen“ |
| `marke/icon-192.png`, `marke/icon-512.png` | Icons für das Manifest |
| `marke/icon-maskable-512.png` | Manifest, `purpose: maskable`, Inhalt innerhalb der 80-%-Sicherheitszone |
| `marke/symbol.svg` | Symbol auf der Anmeldeseite |
| `marke/symbol-ohne-kachel.svg` | Symbol in der Kopfzeile |

## Farben

| Rolle | Wert | im Design-System |
| --- | --- | --- |
| Kachel, Schrift | `#1A1D1B` | `--text`, `--kopf` |
| Balken oben | `#C9944F` | `--frei-punkt` |
| Balken rechts | `#4F79C9` | wie das frühere Favicon |
| Balken unten und links | `#D7DBD6` | `--auf-text-gedaempft` |
| Schrift auf dunkel | `#F4F5F2` | `--kopf-text` |
| „.team“ | `#8E958F` | `--symbol` |

## Regeln

- Auf hellem Grund das Symbol nur mit Kachel verwenden.
- Mindestgröße Symbol: 16 px. Wortmarke ab 24 px Höhe.
- Schutzraum rund um Logo und Symbol: mindestens ein Viertel der Symbolhöhe.
