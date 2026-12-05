// Rückkehr in den Vordergrund: iOS (vor allem als App auf dem Home-Bildschirm) friert Seiten im
// Hintergrund ein und kappt dabei Live-Verbindungen (EventSource), ohne immer „error“ zu melden.
// Wer länger weg war, verbindet deshalb neu und lädt nach, was in der Zwischenzeit geändert wurde.

export const NEU_VERBINDEN_AB_MS = 10_000;

/** Ruft ``neuVerbinden`` auf, wenn die Seite nach mindestens ``abMs`` im Hintergrund wieder sichtbar
 *  wird oder aus dem Zwischenspeicher des Browsers (Zurück-Knopf) zurückkommt. Gibt eine Funktion
 *  zum Abmelden zurück. */
export function beiRueckkehr(neuVerbinden: () => void, abMs = NEU_VERBINDEN_AB_MS, jetzt = () => Date.now()): () => void {
  let weg: number | null = document.visibilityState === "hidden" ? jetzt() : null;
  const sichtbarkeit = () => {
    if (document.visibilityState === "hidden") {
      weg ??= jetzt();
    } else if (weg !== null) {
      const dauer = jetzt() - weg;
      weg = null;
      if (dauer >= abMs) neuVerbinden();
    }
  };
  const seiteZurueck = (ereignis: PageTransitionEvent) => {
    if (ereignis.persisted) neuVerbinden();
  };
  document.addEventListener("visibilitychange", sichtbarkeit);
  window.addEventListener("pageshow", seiteZurueck);
  return () => {
    document.removeEventListener("visibilitychange", sichtbarkeit);
    window.removeEventListener("pageshow", seiteZurueck);
  };
}
