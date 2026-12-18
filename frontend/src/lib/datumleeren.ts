/**
 * ×-Knopf neben nicht verpflichtenden Datumsfeldern (teile/datum_leeren.html, #144).
 *
 * iOS bietet für `<input type="date">` keine Funktion zum Leeren; „Zurücksetzen“ im Datumswähler stellt
 * nur den Ausgangswert wieder her. Der Knopf leert das Feld und löst `input` und `change` aus, damit
 * HTMX wie bei jeder anderen Änderung speichert. Der Container `.datumsfeld` trägt `data-leer`, solange
 * das Feld leer ist; dann ist der Knopf ausgeblendet (sichtbar ist er nur auf Touch-Geräten, app.css).
 */
function feldIn(container: Element | null): HTMLInputElement | null {
  return container?.querySelector<HTMLInputElement>('input[type="date"]') ?? null;
}

/** `data-leer` am Container nachführen; ein „Heute“/„Morgen“ der Datumswahl passt danach nicht mehr. */
export function abgleichen(feld: HTMLInputElement) {
  const container = feld.closest<HTMLElement>(".datumsfeld");
  container?.toggleAttribute("data-leer", !feld.value);
  const wahl = feld.closest(".datumswahl");
  if (wahl && feld.value !== feld.defaultValue) {
    feld.classList.remove("datumswahl__feld--wort");
    wahl.querySelector(".datumswahl__wort")?.remove();
  }
}

export function leeren(knopf: Element) {
  const feld = feldIn(knopf.closest(".datumsfeld"));
  if (!feld || !feld.value || feld.disabled || feld.readOnly) return;
  feld.value = "";
  feld.dispatchEvent(new Event("input", { bubbles: true }));
  feld.dispatchEvent(new Event("change", { bubbles: true }));
}

export function initDatumLeeren() {
  document.addEventListener("click", (event) => {
    const knopf = (event.target as Element | null)?.closest?.("[data-datum-leeren]");
    if (!knopf) return;
    event.preventDefault(); // im <label> kein Klick auf das Feld (öffnete sonst den Datumswähler)
    leeren(knopf);
  });
  for (const art of ["input", "change"]) {
    document.addEventListener(art, (event) => {
      const feld = event.target;
      if (feld instanceof HTMLInputElement && feld.type === "date" && feld.closest(".datumsfeld")) abgleichen(feld);
    });
  }
}
