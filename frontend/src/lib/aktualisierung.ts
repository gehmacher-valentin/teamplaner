// Neue Version: Nach einem Update übernimmt der neue Service Worker (sw.ts: skipWaiting, claim) die
// offenen Seiten, die laufen aber noch mit dem alten Skript. Dann ein Hinweis mit „Neu laden“, statt
// still mit altem Stand weiterzuarbeiten. Neu geladen wird nur auf Wunsch, nie mitten im Tippen.
//
// Der Browser prüft /sw.js bei jedem Seitenaufruf; wer eine Seite lange offen hat (Teamplaner,
// installierte App), prüft zusätzlich stündlich und beim Zurückkommen in den Vordergrund.
import { beiRueckkehr } from "./rueckkehr";
import { t } from "./texte";
import { toast } from "./toast";

export const PRUEFEN_ALLE_MS = 60 * 60 * 1000;

/** Meldet nur einen Wechsel von einem Service Worker zum nächsten, nicht die erste Übernahme
 *  einer Seite, die noch keinen hatte. Gibt die Funktion für ``controllerchange`` zurück. */
export function wechselMelden(hatteSteuerung: boolean, melden: () => void): () => void {
  let vorher = hatteSteuerung;
  let gemeldet = false;
  return () => {
    if (!vorher) {
      vorher = true;
      return;
    }
    if (gemeldet) return;
    gemeldet = true;
    melden();
  };
}

export function initAktualisierung(registrierung: Promise<ServiceWorkerRegistration | null>) {
  if (!("serviceWorker" in navigator)) return;
  const sw = navigator.serviceWorker;
  sw.addEventListener(
    "controllerchange",
    wechselMelden(sw.controller !== null, () =>
      toast(t("neue_version"), { art: "info", dauer: 0, aktion: { text: t("neu_laden"), ausfuehren: () => window.location.reload() } }),
    ),
  );
  void registrierung.then((reg) => {
    if (!reg) return;
    const pruefen = () => void reg.update().catch(() => undefined);
    window.setInterval(pruefen, PRUEFEN_ALLE_MS);
    beiRueckkehr(pruefen, 60_000);
  });
}
