/**
 * Fehlgeschlagene HTMX-Anfragen als Toast, statt still nichts zu tun (#149).
 *
 * Nur, wenn die Person die Anfrage ausgelöst hat: Hintergrundabfragen (Kopfzeile ``X-Hintergrund: 1``,
 * z. B. die Glocke alle 60 s) bleiben still, sie versuchen es ohnehin bald wieder. Ohne Verbindung zum
 * Server ist oft gar nichts zu speichern (Suche), deshalb dafür ein eigener Text.
 */
import { toast } from "./toast";
import { t } from "./texte";

export function hintergrund(event: Event): boolean {
  const kopf = (event as CustomEvent).detail?.requestConfig?.headers as Record<string, string> | undefined;
  return kopf?.["X-Hintergrund"] === "1";
}

export function initHtmxFehler() {
  document.addEventListener("htmx:responseError", (event) => {
    if (!hintergrund(event)) toast(t("speichern_fehlgeschlagen"), { art: "fehler" });
  });
  document.addEventListener("htmx:sendError", (event) => {
    if (!hintergrund(event)) toast(t("keine_verbindung"), { art: "fehler" });
  });
}
