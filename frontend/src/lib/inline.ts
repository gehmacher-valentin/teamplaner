/**
 * Felder, die beim Verlassen speichern (data-inline): Enter speichert, Esc stellt den gespeicherten
 * Wert wieder her – wie die Info-Zeile im Teamplaner. In mehrzeiligen Feldern macht Umschalt+Enter
 * einen Zeilenumbruch, außer mit data-einzeilig (Aufgabentitel: bricht nur in der Anzeige um).
 * Gespeichert wird über das change-Ereignis (hx-trigger="change"); mit
 * data-enter-absenden schickt Enter stattdessen das Formular ab (neue Zeile in den Bestellungen).
 * Textfelder mit data-mitwachsen werden so hoch wie ihr Inhalt (wo CSS field-sizing fehlt).
 */
const MITWACHSEN_PER_CSS = typeof CSS !== "undefined" && CSS.supports?.("field-sizing", "content");

function anpassen(feld: HTMLTextAreaElement) {
  feld.style.height = "auto";
  feld.style.height = `${feld.scrollHeight + feld.offsetHeight - feld.clientHeight}px`;
}

export function mitwachsen(wurzel: ParentNode) {
  if (MITWACHSEN_PER_CSS) return;
  wurzel.querySelectorAll<HTMLTextAreaElement>("textarea[data-mitwachsen]").forEach(anpassen);
}

/** Einzeilige Werte in einem mehrzeiligen Feld (data-einzeilig, z. B. der Aufgabentitel): eingefügte
 * Zeilenumbrüche werden zu Leerzeichen, die Schreibmarke bleibt an ihrer Stelle. */
export function einzeiligMachen(feld: HTMLTextAreaElement) {
  if (!/[\r\n]/.test(feld.value)) return;
  const vorMarke = feld.value.slice(0, feld.selectionStart ?? feld.value.length).replace(/\s*[\r\n]+\s*/g, " ");
  feld.value = feld.value.replace(/\s*[\r\n]+\s*/g, " ");
  feld.setSelectionRange(vorMarke.length, vorMarke.length);
}

export function initInline() {
  document.addEventListener("input", (event) => {
    if (!(event.target instanceof HTMLTextAreaElement)) return;
    if (event.target.matches("[data-einzeilig]")) einzeiligMachen(event.target);
    if (!MITWACHSEN_PER_CSS && event.target.matches("[data-mitwachsen]")) anpassen(event.target);
  });
  document.addEventListener("keydown", (event) => {
    const feld = event.target;
    if (!(feld instanceof HTMLInputElement || feld instanceof HTMLTextAreaElement) || !feld.matches("[data-inline]")) return;
    const einzeilig = feld.matches("[data-einzeilig]");
    if (event.key === "Enter" && (einzeilig || !(feld instanceof HTMLTextAreaElement && event.shiftKey))) {
      event.preventDefault(); // kein Absenden des Formulars, gespeichert wird beim Verlassen
      if (feld.matches("[data-enter-absenden]")) feld.form?.requestSubmit();
      else feld.blur();
    } else if (event.key === "Escape") {
      event.preventDefault();
      feld.value = feld.defaultValue;
      feld.dispatchEvent(new Event("input", { bubbles: true }));
      feld.blur();
    }
  });
}

/**
 * Vor dem Skript geändert: Wer auf einer langsamen Verbindung tippt und das Feld verlässt, bevor
 * htmx die Seite verarbeitet hat, löst ``change`` ohne Zuhörer aus; gespeichert würde nichts (etwa
 * der Titel, der eine neue Notiz anlegt). Einmal beim Start, direkt nachdem htmx die Seite
 * verarbeitet hat, das Ereignis für solche Felder nachholen. Felder mit Fokus bleiben außen vor:
 * Ihr ``change`` kommt beim Verlassen ohnehin. Nur bei einem gewöhnlichen Seitenaufruf: Beim
 * Zurückgehen und Neuladen setzt der Browser alte Eingaben wieder ein, die nicht gespeichert werden sollen.
 */
export function verpassteAenderungenNachholen(wurzel: ParentNode = document, art = navigationsart()) {
  if (art !== "navigate") return;
  wurzel.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input[data-inline], textarea[data-inline]").forEach((feld) => {
    if (feld.value !== feld.defaultValue && document.activeElement !== feld) {
      feld.dispatchEvent(new Event("change", { bubbles: true }));
    }
  });
}

function navigationsart(): string {
  const eintrag = performance.getEntriesByType?.("navigation")[0] as PerformanceNavigationTiming | undefined;
  return eintrag?.type ?? "navigate";
}
