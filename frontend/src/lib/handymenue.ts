/**
 * Menü am Handy (bis 900 px, #142): Der Knopf rechts im Kopf öffnet die Seitennavigation als eigene Fläche
 * unter dem Kopf. Solange sie offen ist, bewegt sich die Seite dahinter nicht (Klasse am <html>) und ist für
 * Tastatur und Screenreader gesperrt (inert). Schließen: Knopf (×), Escape (Fokus zurück auf den Knopf),
 * Antippen eines Eintrags, Öffnen der Glocke, Drehen auf über 900 px.
 */
export const HANDY = "(max-width: 900px)";

function knopf() {
  return document.querySelector<HTMLButtonElement>("[data-menue]");
}

export function istOffen(): boolean {
  return knopf()?.getAttribute("aria-expanded") === "true";
}

export function menueSetzen(offen: boolean, fokus = false) {
  const k = knopf();
  const nav = k && document.getElementById(k.dataset.menue!);
  if (!k || !nav) return;
  nav.classList.toggle("offen", offen);
  k.setAttribute("aria-expanded", String(offen));
  document.documentElement.classList.toggle("menue-offen", offen);
  const inhalt = document.getElementById("inhalt");
  if (inhalt) inhalt.inert = offen;
  if (!offen && fokus) k.focus();
}

export function initHandymenue(beimOeffnen: () => void = () => undefined) {
  document.addEventListener("click", (event) => {
    const ziel = event.target as HTMLElement;
    if (ziel.closest("[data-menue]")) {
      const oeffnen = !istOffen();
      if (oeffnen) beimOeffnen();
      menueSetzen(oeffnen);
      return;
    }
    if (!istOffen()) return;
    // Ein Eintrag (Link) im Menü führt weg: zu, damit es nach „Zurück“ nicht offen steht
    if (ziel.closest(".seitennav a[href]")) menueSetzen(false);
    // Die Glocke schließt das Menü (umgekehrt schließt das Menü die Glocke: beimOeffnen)
    else if (ziel.closest(".mitteilungen__knopf")) menueSetzen(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !istOffen()) return;
    event.preventDefault();
    menueSetzen(false, true);
  });
  // Breiter als 900 px (Drehen): kein Sperren der Seite bleibt hängen
  window.matchMedia?.(HANDY).addEventListener?.("change", (m) => {
    if (!m.matches) menueSetzen(false);
  });
}
