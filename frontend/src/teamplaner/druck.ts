/**
 * Reine Hilfsfunktionen der Druckansicht (#118): Zeitraum in Wochen Mo bis So schneiden,
 * Einträge je Woche auf Spuren verteilen, Spaltenbreiten mit schmalem Wochenende.
 */

import { istWochenende, montagVon, position, spuren, type Position } from "./logik";

/** Teilt die sichtbaren Tage in Wochenblöcke Mo bis So (Reihenfolge bleibt erhalten). */
export function wochenBloecke(spalten: string[]): string[][] {
  const bloecke: string[][] = [];
  let montag = "";
  for (const d of spalten) {
    const m = montagVon(d);
    if (m !== montag) {
      bloecke.push([]);
      montag = m;
    }
    bloecke[bloecke.length - 1].push(d);
  }
  return bloecke;
}

/** Breite des Wochenendes im Verhältnis zu einem Werktag. */
export const WOCHENENDE_ANTEIL = 0.55;

/** Spaltenvorlage (CSS grid-template-columns) einer Woche: Werktage 1fr, Sa/So schmal. */
export function spaltenVorlage(tage: string[]): string {
  return tage.map((d) => (istWochenende(d) ? `${WOCHENENDE_ANTEIL}fr` : "1fr")).join(" ");
}

export interface DruckBalken<T> {
  eintrag: T;
  position: Position;
}

/**
 * Einträge einer Person für eine Woche: auf die Woche zugeschnitten (Position relativ zu den
 * Tagen der Woche, abgeschnittene Ränder markiert) und auf Spuren verteilt, sodass sich in
 * einer Spur nichts überschneidet. Einträge außerhalb der Woche fallen weg.
 */
export function wochenSpuren<T extends { von: string; bis: string }>(eintraege: T[], tage: string[]): DruckBalken<T>[][] {
  const positioniert: DruckBalken<T>[] = [];
  for (const eintrag of eintraege) {
    const pos = position(eintrag.von, eintrag.bis, tage);
    if (pos) positioniert.push({ eintrag, position: pos });
  }
  return spuren(positioniert);
}

/** Tage der Woche, an denen die Person doppelt belegt ist (Schlüssel wie bei doppelbelegungen()). */
export function konfliktTageDerWoche(konflikte: Set<string>, personId: number, tage: string[]): Set<string> {
  return new Set(tage.filter((d) => konflikte.has(`${personId}:${d}`)));
}
