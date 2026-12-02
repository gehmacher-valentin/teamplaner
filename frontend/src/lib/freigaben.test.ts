// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { bereichsHinweis, effektivesRecht, initFreigaben } from "./freigaben";

function segment(name: string, wert: string, darfBearbeiten = true) {
  const option = (v: string) =>
    `<label><input type="radio" name="${name}" value="${v}"${v === wert ? " checked" : ""}${v === "bearbeiten" && !darfBearbeiten ? " disabled" : ""}></label>`;
  return `<span class="segment">${option("")}${option("sehen")}${option("bearbeiten")}</span>`;
}

function person(id: number, name: string, bereich: number, wert: string, darfBearbeiten: boolean) {
  return `<div class="freigabe-zeile" data-name="${name.toLowerCase()}" data-bereich="${bereich}"${darfBearbeiten ? " data-darf-bearbeiten" : ""}>
    <span class="person__name">${name}<span data-ueber-bereich hidden></span></span>${segment(`freigabe-${id}`, wert, darfBearbeiten)}</div>`;
}

function bauteil() {
  document.documentElement.lang = "de";
  document.body.innerHTML = `<section data-freigaben>
    <span data-zahl-sehen></span><span data-zahl-bearbeiten></span>
    <div class="freigabe-zeile freigabe-zeile--bereich" data-bereich-freigabe="1" data-bereich-name="Werkstatt">${segment("freigabe-bereich-1", "")}</div>
    <div class="freigabe-zeile freigabe-zeile--bereich" data-bereich-freigabe="2" data-bereich-name="Service">${segment("freigabe-bereich-2", "")}</div>
    <input type="checkbox" data-freigaben-nur>
    <button type="button" data-freigaben-alle="sehen"></button>
    ${person(10, "Planerin", 1, "", true)}
    ${person(11, "Mitarbeiter", 1, "sehen", false)}
    ${person(12, "Service", 2, "", false)}
    <div data-freigaben-leer hidden></div>
  </section>`;
  initFreigaben(document);
}

const zahl = (art: string) => document.querySelector(`[data-zahl-${art}]`)!.textContent;
const waehlen = (name: string, wert: string) => {
  const radio = document.querySelector<HTMLInputElement>(`input[name="${name}"][value="${wert}"]`)!;
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
};
const hinweis = (name: string) =>
  document.querySelector<HTMLElement>(`.freigabe-zeile[data-name="${name}"] [data-ueber-bereich]`)!;

describe("Freigaben mit Bereichen", () => {
  it("nimmt das höchste Recht aus Person und Bereich, Bearbeiten erst ab Planer:in", () => {
    expect(effektivesRecht("", "", true)).toBe("");
    expect(effektivesRecht("sehen", "", true)).toBe("sehen");
    expect(effektivesRecht("", "sehen", true)).toBe("sehen");
    expect(effektivesRecht("sehen", "bearbeiten", true)).toBe("bearbeiten");
    expect(effektivesRecht("bearbeiten", "sehen", true)).toBe("bearbeiten");
    expect(effektivesRecht("", "bearbeiten", false)).toBe("sehen");
    expect(effektivesRecht("unsinn", "", true)).toBe("");
  });

  it("formuliert den Hinweis „über Bereich“", () => {
    document.documentElement.lang = "de";
    expect(bereichsHinweis("Werkstatt", "bearbeiten", true)).toBe("über Bereich Werkstatt: Bearbeiten");
    expect(bereichsHinweis("Werkstatt", "bearbeiten", false)).toBe("über Bereich Werkstatt: Sehen");
    expect(bereichsHinweis("Werkstatt", "", true)).toBe("");
    document.documentElement.lang = "en";
    expect(bereichsHinweis("Workshop", "sehen", true)).toBe("via unit Workshop: View");
  });

  it("zählt effektive Rechte und zeigt den Hinweis an den Personen des Bereichs", () => {
    bauteil();
    expect([zahl("sehen"), zahl("bearbeiten")]).toEqual(["1", "0"]);
    expect(hinweis("planerin").hidden).toBe(true);

    waehlen("freigabe-bereich-1", "bearbeiten");
    expect([zahl("sehen"), zahl("bearbeiten")]).toEqual(["1", "1"]);
    expect(hinweis("planerin").textContent).toBe("über Bereich Werkstatt: Bearbeiten");
    expect(hinweis("mitarbeiter").textContent).toBe("über Bereich Werkstatt: Sehen");
    expect(hinweis("service").hidden).toBe(true);

    // Der Personenwert senkt nichts: „keine Freigabe“ bei der Planerin lässt „Bearbeiten“ über den Bereich stehen
    waehlen("freigabe-10", "");
    expect(zahl("bearbeiten")).toBe("1");

    waehlen("freigabe-bereich-1", "");
    expect([zahl("sehen"), zahl("bearbeiten")]).toEqual(["1", "0"]);
    expect(hinweis("planerin").hidden).toBe(true);
  });

  it("„Nur Freigegebene“ berücksichtigt den Bereich, die Sammelaktion ändert nur Personen", () => {
    bauteil();
    waehlen("freigabe-bereich-2", "sehen");
    const nur = document.querySelector<HTMLInputElement>("[data-freigaben-nur]")!;
    nur.checked = true;
    nur.dispatchEvent(new Event("change"));
    const sichtbar = Array.from(document.querySelectorAll<HTMLElement>(".freigabe-zeile[data-name]"))
      .filter((z) => !z.hidden).map((z) => z.dataset.name);
    expect(sichtbar).toEqual(["mitarbeiter", "service"]);

    nur.checked = false;
    nur.dispatchEvent(new Event("change"));
    document.querySelector<HTMLButtonElement>("[data-freigaben-alle]")!.click();
    expect(document.querySelector<HTMLInputElement>('input[name="freigabe-12"]:checked')!.value).toBe("sehen");
    expect(document.querySelector<HTMLInputElement>('input[name="freigabe-bereich-1"]:checked')!.value).toBe("");
  });
});
