// @vitest-environment jsdom
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { initDatumLeeren } from "./datumleeren";

beforeAll(() => initDatumLeeren());
afterEach(() => {
  document.body.innerHTML = "";
});

function aufbauen(html: string) {
  document.body.innerHTML = `<form>${html}</form>`;
  const ereignisse: string[] = [];
  document.querySelector("form")!.addEventListener("change", () => ereignisse.push("change"));
  document.querySelector("form")!.addEventListener("input", () => ereignisse.push("input"));
  return ereignisse;
}

const knopf = '<button type="button" data-datum-leeren>×</button>';

describe("Datumsfeld leeren (#144)", () => {
  it("leert das Feld, löst input und change aus und blendet den Knopf aus", () => {
    const ereignisse = aufbauen(`<span class="datumsfeld"><input type="date" value="2026-12-18">${knopf}</span>`);
    document.querySelector<HTMLButtonElement>("[data-datum-leeren]")!.click();
    expect(document.querySelector("input")!.value).toBe("");
    expect(ereignisse).toEqual(["input", "change"]);
    expect(document.querySelector(".datumsfeld")!.hasAttribute("data-leer")).toBe(true);
  });

  it("ein leeres Feld bleibt still", () => {
    const ereignisse = aufbauen(`<span class="datumsfeld" data-leer><input type="date">${knopf}</span>`);
    document.querySelector<HTMLButtonElement>("[data-datum-leeren]")!.click();
    expect(ereignisse).toEqual([]);
  });

  it("ein neu gewähltes Datum zeigt den Knopf wieder", () => {
    aufbauen(`<span class="datumsfeld" data-leer><input type="date">${knopf}</span>`);
    const feld = document.querySelector("input")!;
    feld.value = "2026-12-24";
    feld.dispatchEvent(new Event("change", { bubbles: true }));
    expect(document.querySelector(".datumsfeld")!.hasAttribute("data-leer")).toBe(false);
  });

  it("„Heute“ der Datumswahl verschwindet nach dem Leeren", () => {
    aufbauen(`<span class="datumsfeld"><span class="datumswahl"><input type="date" value="2026-12-18" class="datumswahl__feld datumswahl__feld--wort"><span class="datumswahl__wort">Heute</span></span>${knopf}</span>`);
    document.querySelector<HTMLButtonElement>("[data-datum-leeren]")!.click();
    expect(document.querySelector(".datumswahl__wort")).toBeNull();
    expect(document.querySelector("input")!.classList.contains("datumswahl__feld--wort")).toBe(false);
  });

  it("im <label> öffnet der Knopf nicht den Datumswähler", () => {
    aufbauen(`<label>Bis<span class="datumsfeld"><input type="date" value="2026-12-18">${knopf}</span></label>`);
    const klick = new MouseEvent("click", { bubbles: true, cancelable: true });
    document.querySelector("[data-datum-leeren]")!.dispatchEvent(klick);
    expect(klick.defaultPrevented).toBe(true);
  });
});
