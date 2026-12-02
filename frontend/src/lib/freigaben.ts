/**
 * Freigaben-Bauteil der Ansichten: Suche nach Namen, Filter nach Bereich, „Nur Freigegebene“ und
 * die Sammelaktion für die gerade sichtbaren Personen. Gespeichert wird mit dem Formular der Ansicht.
 *
 * Bereichsfreigaben (Block „Bereiche“) gelten für alle Personen im Bereich und sind ausschließlich additiv:
 * Das effektive Recht ist das höchste aus Person und Bereich, „Bearbeiten“ wirkt erst ab Planer:in
 * (wie kern.freigaben auf dem Server). Zusammenfassung und „Nur Freigegebene“ zählen das effektive Recht.
 */
import { t } from "./texte";

export type Recht = "" | "sehen" | "bearbeiten";

const RANG: Record<Recht, number> = { "": 0, sehen: 1, bearbeiten: 2 };

function alsRecht(wert: string | undefined | null): Recht {
  return wert === "sehen" || wert === "bearbeiten" ? wert : "";
}

/** Höchstes Recht aus Person und Bereich; „Bearbeiten“ unter Planer:in wird „Sehen“. */
export function effektivesRecht(person: string, bereich: string, darfBearbeiten: boolean): Recht {
  const p = alsRecht(person);
  const b = alsRecht(bereich);
  const hoechstes = RANG[p] >= RANG[b] ? p : b;
  return hoechstes === "bearbeiten" && !darfBearbeiten ? "sehen" : hoechstes;
}

/** Hinweis „über Bereich …: Sehen“ an der Person, leer ohne Bereichsfreigabe. */
export function bereichsHinweis(name: string, bereich: string, darfBearbeiten: boolean): string {
  const recht = effektivesRecht("", bereich, darfBearbeiten);
  if (!recht) return "";
  return `${t("ueber_bereich", { name })}: ${t(recht === "bearbeiten" ? "recht_bearbeiten" : "recht_sehen")}`;
}

const gewaehlt = (zeile: HTMLElement) =>
  zeile.querySelector<HTMLInputElement>('input[type="radio"]:checked')?.value ?? "";

export function initFreigaben(wurzel: ParentNode) {
  wurzel.querySelectorAll<HTMLElement>("[data-freigaben]").forEach((bauteil) => {
    if (bauteil.dataset.freigabenAktiv) return;
    bauteil.dataset.freigabenAktiv = "1";
    const suche = bauteil.querySelector<HTMLInputElement>("[data-freigaben-suche]");
    const bereich = bauteil.querySelector<HTMLSelectElement>("[data-freigaben-bereich]");
    const nur = bauteil.querySelector<HTMLInputElement>("[data-freigaben-nur]");
    const leer = bauteil.querySelector<HTMLElement>("[data-freigaben-leer]");
    const zeilen = Array.from(bauteil.querySelectorAll<HTMLElement>(".freigabe-zeile[data-name]"));
    const bereichZeilen = Array.from(bauteil.querySelectorAll<HTMLElement>("[data-bereich-freigabe]"));
    const bereichsrecht = (id: string | undefined) => {
      const zeile = bereichZeilen.find((b) => b.dataset.bereichFreigabe === id);
      return zeile ? gewaehlt(zeile) : "";
    };
    const bereichsname = (id: string | undefined) =>
      bereichZeilen.find((b) => b.dataset.bereichFreigabe === id)?.dataset.bereichName ?? "";
    const recht = (z: HTMLElement): Recht =>
      z.hasAttribute("data-immer")
        ? "bearbeiten"
        : effektivesRecht(gewaehlt(z), bereichsrecht(z.dataset.bereich), z.hasAttribute("data-darf-bearbeiten"));

    const aktualisieren = () => {
      const text = (suche?.value ?? "").trim().toLowerCase();
      let sichtbar = 0;
      for (const z of zeilen) {
        const zeigen = (!text || (z.dataset.name ?? "").includes(text))
          && (!bereich?.value || z.dataset.bereich === bereich.value)
          && (!nur?.checked || recht(z) !== "");
        z.hidden = !zeigen;
        if (zeigen) sichtbar++;
        const hinweis = z.querySelector<HTMLElement>("[data-ueber-bereich]");
        if (hinweis) {
          hinweis.textContent = bereichsHinweis(bereichsname(z.dataset.bereich), bereichsrecht(z.dataset.bereich),
            z.hasAttribute("data-darf-bearbeiten"));
          hinweis.hidden = !hinweis.textContent;
        }
      }
      if (leer) leer.hidden = sichtbar > 0;
      const ohneImmer = zeilen.filter((z) => !z.hasAttribute("data-immer")).map(recht);
      const zahl = (wert: string) => String(ohneImmer.filter((r) => r === wert).length);
      const sehen = bauteil.querySelector("[data-zahl-sehen]");
      const bearbeiten = bauteil.querySelector("[data-zahl-bearbeiten]");
      if (sehen) sehen.textContent = zahl("sehen");
      if (bearbeiten) bearbeiten.textContent = zahl("bearbeiten");
    };

    suche?.addEventListener("input", aktualisieren);
    bereich?.addEventListener("change", aktualisieren);
    nur?.addEventListener("change", aktualisieren);
    bauteil.addEventListener("change", (event) => {
      if ((event.target as HTMLElement).matches('input[type="radio"]')) aktualisieren();
    });
    // Sammelaktion nur für die sichtbaren Personen; Bereichsfreigaben bleiben, wie sie sind
    bauteil.querySelectorAll<HTMLButtonElement>("[data-freigaben-alle]").forEach((knopf) => {
      knopf.addEventListener("click", () => {
        for (const z of zeilen) {
          if (z.hidden) continue;
          const wahl = z.querySelector<HTMLInputElement>(`input[type="radio"][value="${knopf.dataset.freigabenAlle}"]`);
          if (wahl && !wahl.disabled) wahl.checked = true;
        }
        aktualisieren();
      });
    });
    aktualisieren();
  });
}
