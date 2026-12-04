# Tagora: Logo und Favicons

Symbol „Agora“: vier Planungsbalken um einen offenen Platz, an dem sich das Team trifft.
Wortmarke in IBM Plex Sans SemiBold, als Pfade (keine Schrift nötig).

## Dateien

| Datei | Zweck |
| --- | --- |
| `tagora-symbol.svg` | Symbol allein, Quelle für alles andere |
| `tagora-logo.svg` | Symbol + „tagora“ auf hellem Grund |
| `tagora-logo-auf-dunkel.svg` | dasselbe auf dunklem Grund (z. B. Kopfzeile) |
| `tagora-team.svg`, `tagora-team-auf-dunkel.svg` | Variante „tagora.team“ |
| `favicon.svg` | Favicon für moderne Browser |
| `favicon.ico` | Fallback mit 16, 32 und 48 px |
| `apple-touch-icon.png` | 180 px, randlos (iOS rundet selbst ab) |
| `icon-192.png`, `icon-512.png` | Web-App-Manifest |
| `icon-maskable-512.png` | Manifest, `purpose: maskable`, Inhalt innerhalb der 80-%-Sicherheitszone |
| `site.webmanifest` | Vorlage für das Manifest |

## Einbinden

```html
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
```

## Farben

| Rolle | Wert | im Design-System |
| --- | --- | --- |
| Kachel, Schrift | `#1A1D1B` | `--text`, `--kopf` |
| Balken oben | `#C9944F` | `--frei-punkt` |
| Balken rechts | `#4F79C9` | wie bisheriges Favicon |
| Balken unten und links | `#D7DBD6` | `--auf-text-gedaempft` |
| Schrift auf dunkel | `#F4F5F2` | `--kopf-text` |
| „.team“ | `#8E958F` | `--symbol` |

## Regeln

- Symbol nicht ohne Kachel auf hellem Grund verwenden; auf dunklem Grund (`#1A1D1B`) verschmilzt die Kachel.
- Mindestgröße Symbol: 16 px. Wortmarke ab 24 px Höhe.
- Schutzraum rund um Logo und Symbol: mindestens ein Viertel der Symbolhöhe.
