/**
 * Ende einer Bearbeitung der Aufgabenbeschreibung an den Server melden (#143): Der Text wird laufend
 * zwischengespeichert, Protokolleintrag und Benachrichtigung entstehen erst mit dieser Meldung (oder nach
 * einer Weile ohne Speichern, siehe projekte.dienste.bearbeitungen_abschliessen).
 */
import { csrfToken } from "../lib/csrf";

/** Wie lange nach dem Verlassen des Editors die Bearbeitung als beendet gilt (Rückkehr bricht ab). */
const ABSCHLUSS_MS = 1500;

/** Abschluss der Bearbeitung an ``url`` melden, aber erst, wenn keine Speicherung des Formulars mehr läuft. */
export function abschlussVorbereiten(url: string | undefined, formular: HTMLFormElement | null) {
  if (!url) return null;
  let zeitgeber: number | undefined;
  let laufend = 0;
  let wartet = false;
  const senden = () => {
    window.clearTimeout(zeitgeber);
    if (laufend > 0) {
      wartet = true;
      return;
    }
    wartet = false;
    void fetch(url, {
      method: "POST", keepalive: true, credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken(), "X-Hintergrund": "1" },
    }).catch(() => {});
  };
  if (formular) {
    const vomFormular = (e: Event) => (e as CustomEvent).detail?.elt === formular;
    document.addEventListener("htmx:beforeRequest", (e) => { if (vomFormular(e)) laufend++; });
    document.addEventListener("htmx:afterRequest", (e) => {
      if (!vomFormular(e)) return;
      laufend = Math.max(0, laufend - 1);
      if (!laufend && wartet) senden();
    });
  }
  return {
    planen: () => {
      window.clearTimeout(zeitgeber);
      zeitgeber = window.setTimeout(senden, ABSCHLUSS_MS);
    },
    abbrechen: () => {
      window.clearTimeout(zeitgeber);
      wartet = false;
    },
    jetzt: senden,
  };
}
