// Reine Regeln des Service Workers (sw.ts), ohne Browser-APIs, damit sie sich testen lassen.

/** Django hängt beim Sammeln der statischen Dateien einen Hash an den Namen (z. B. main.3f2a9c1b7d4e.js).
 *  Nur solche Dateien ändern sich nie und dürfen ohne Nachfrage aus dem Cache kommen. HTML, API und
 *  Anhänge nie: Rechte prüft der Server, und auf dem Gerät soll nichts Veraltetes oder Fremdes liegen. */
const MIT_HASH = /\.[0-9a-f]{12}\.[a-z0-9]+$/;

export function cacheErlaubt(pfad: string): boolean {
  return pfad.startsWith("/static/") && MIT_HASH.test(pfad);
}

/** Ziel beim Antippen einer Benachrichtigung: nur Adressen dieser Seite, sonst der Posteingang. */
export function sichereAdresse(url: unknown, herkunft: string): string {
  if (typeof url === "string" && url) {
    try {
      const ziel = new URL(url, herkunft);
      if (ziel.origin === herkunft && (ziel.protocol === "https:" || ziel.protocol === "http:")) return ziel.href;
    } catch {
      // ungültig: Posteingang
    }
  }
  return new URL("/posteingang/", herkunft).href;
}

export interface PushDaten {
  titel: string;
  text: string;
  url: string;
  kennung: string;
  ungelesen?: number;
}

/** Inhalt einer Push-Nachricht (zusammenarbeit.push.nachricht); kaputter Inhalt ergibt eine
 *  allgemeine Meldung, denn ohne angezeigte Benachrichtigung entzieht iOS die Erlaubnis. */
export function pushDatenLesen(text: string | null | undefined): PushDaten {
  let roh: Record<string, unknown> = {};
  try {
    const wert = JSON.parse(text ?? "");
    if (wert && typeof wert === "object") roh = wert as Record<string, unknown>;
  } catch {
    // leer lassen
  }
  const zeichen = (w: unknown, standard: string) => (typeof w === "string" && w ? w : standard);
  const daten: PushDaten = {
    titel: zeichen(roh.titel, "Tagora"),
    text: zeichen(roh.text, ""),
    url: zeichen(roh.url, "/posteingang/"),
    kennung: zeichen(roh.kennung, ""),
  };
  if (typeof roh.ungelesen === "number" && Number.isFinite(roh.ungelesen) && roh.ungelesen >= 0) {
    daten.ungelesen = Math.floor(roh.ungelesen);
  }
  return daten;
}
