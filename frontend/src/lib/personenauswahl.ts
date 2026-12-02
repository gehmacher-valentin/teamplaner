// Mehrfachauswahl von Personen als Kästchenliste mit Suche (Projektmitglieder, Notiz-Ordner).
// Ausgewählte stehen beim Laden oben; die Suche blendet nicht passende Einträge aus. Steht im selben
// Formular eine Bereichsauswahl (teile/bereichsauswahl.html), zeigen Personen gewählter Bereiche
// „über Bereich …“: sie gehören schon über ihren Bereich dazu.
import { t } from "./texte";

/** Gewählte Bereiche der Bereichsauswahl als ID → Name. */
export function gewaehlteBereiche(auswahl: ParentNode | null): Map<string, string> {
  const ergebnis = new Map<string, string>();
  auswahl?.querySelectorAll<HTMLInputElement>("input[type=checkbox]:checked").forEach((k) => {
    ergebnis.set(k.value, k.dataset.bereichName ?? "");
  });
  return ergebnis;
}

/** Hinweis an einer Person: „über Bereich …“, wenn ihr Bereich gewählt ist, sonst leer. */
export function ueberBereich(bereichId: string | undefined, bereiche: Map<string, string>): string {
  return bereichId !== undefined && bereiche.has(bereichId) ? t("ueber_bereich", { name: bereiche.get(bereichId)! }) : "";
}

/** Kästchen der Bereichsauswahl markieren und die Hinweise in den Personenauswahlen des Formulars setzen. */
export function initBereichsauswahl(wurzel: ParentNode) {
  wurzel.querySelectorAll<HTMLElement>("[data-bereichsauswahl]").forEach((auswahl) => {
    if (auswahl.dataset.bereit) return;
    auswahl.dataset.bereit = "1";
    const formular = auswahl.closest("form") ?? auswahl.parentElement;
    const aktualisieren = () => {
      auswahl.querySelectorAll<HTMLInputElement>("input[type=checkbox]").forEach((k) => {
        k.closest(".personenauswahl__eintrag")?.classList.toggle("personenauswahl__eintrag--an", k.checked);
      });
      const bereiche = gewaehlteBereiche(auswahl);
      formular?.querySelectorAll<HTMLElement>("[data-personenauswahl] .personenauswahl__eintrag").forEach((e) => {
        const hinweis = e.querySelector<HTMLElement>("[data-ueber-bereich]");
        if (!hinweis) return;
        hinweis.textContent = ueberBereich(e.querySelector<HTMLInputElement>("input[type=checkbox]")?.dataset.bereich, bereiche);
        hinweis.hidden = !hinweis.textContent;
      });
    };
    auswahl.addEventListener("change", aktualisieren);
    aktualisieren();
  });
}

export function initPersonenauswahl(wurzel: ParentNode) {
  wurzel.querySelectorAll<HTMLElement>("[data-personenauswahl]").forEach((feld) => {
    if (feld.dataset.bereit) return;
    feld.dataset.bereit = "1";
    const liste = feld.querySelector<HTMLElement>(".personenauswahl__liste");
    const suche = feld.querySelector<HTMLInputElement>("[data-personenauswahl-suche]");
    const zahl = feld.querySelector<HTMLElement>("[data-personenauswahl-zahl]");
    const leer = feld.querySelector<HTMLElement>("[data-personenauswahl-leer]");
    if (!liste) return;
    const eintraege = Array.from(liste.querySelectorAll<HTMLLabelElement>(".personenauswahl__eintrag"));
    const kaestchen = (e: HTMLLabelElement) => e.querySelector<HTMLInputElement>("input[type=checkbox]")!;

    // Ausgewählte zuerst, sonst Reihenfolge des Servers (alphabetisch)
    eintraege
      .filter((e) => kaestchen(e).checked)
      .reverse()
      .forEach((e) => liste.prepend(e));

    const zaehlen = () => {
      const n = eintraege.filter((e) => kaestchen(e).checked).length;
      if (zahl) zahl.textContent = n ? t("ausgewaehlt", { n }) : "";
      eintraege.forEach((e) => e.classList.toggle("personenauswahl__eintrag--an", kaestchen(e).checked));
    };
    const filtern = () => {
      const begriff = (suche?.value ?? "").trim().toLowerCase();
      let sichtbar = 0;
      eintraege.forEach((e) => {
        const passt = !begriff || (e.textContent ?? "").toLowerCase().includes(begriff);
        e.hidden = !passt;
        if (passt) sichtbar += 1;
      });
      if (leer) leer.hidden = sichtbar > 0;
    };
    liste.addEventListener("change", zaehlen);
    suche?.addEventListener("input", filtern);
    // Enter in der Suche wählt den einzigen bzw. ersten Treffer, statt das Formular abzuschicken
    suche?.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter") return;
      ev.preventDefault();
      const treffer = eintraege.find((e) => !e.hidden);
      if (treffer && suche.value.trim()) {
        kaestchen(treffer).checked = true;
        suche.value = "";
        filtern();
        zaehlen();
      }
    });
    zaehlen();
  });
}
