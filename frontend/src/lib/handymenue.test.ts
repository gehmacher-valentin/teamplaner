// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import { initHandymenue, istOffen, menueSetzen } from "./handymenue";

describe("Menü am Handy (#142)", () => {
  const beimOeffnen = vi.fn();

  beforeEach(() => {
    document.body.innerHTML = `
      <header><button class="mitteilungen__knopf">Glocke</button>
      <button data-menue="seitennav" aria-expanded="false">Menü</button></header>
      <nav id="seitennav" class="seitennav"><a href="#kalender">Kalender</a><button type="button">App</button></nav>
      <main id="inhalt"></main>`;
    document.documentElement.className = "";
    beimOeffnen.mockClear();
  });
  // Einmal registrieren reicht: die Handler fragen das DOM bei jedem Ereignis neu ab
  initHandymenue(beimOeffnen);

  const knopf = () => document.querySelector<HTMLButtonElement>("[data-menue]")!;
  const nav = () => document.getElementById("seitennav")!;

  it("öffnet und schließt über den Knopf, sperrt dabei die Seite", () => {
    knopf().click();
    expect(istOffen()).toBe(true);
    expect(nav().classList.contains("offen")).toBe(true);
    expect(document.documentElement.classList.contains("menue-offen")).toBe(true);
    expect(document.getElementById("inhalt")!.inert).toBe(true);
    expect(beimOeffnen).toHaveBeenCalledTimes(1);
    knopf().click();
    expect(istOffen()).toBe(false);
    expect(document.documentElement.classList.contains("menue-offen")).toBe(false);
    expect(document.getElementById("inhalt")!.inert).toBe(false);
  });

  it("Escape schließt und setzt den Fokus auf den Knopf", () => {
    knopf().click();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true }));
    expect(istOffen()).toBe(false);
    expect(document.activeElement).toBe(knopf());
  });

  it("ein Eintrag und die Glocke schließen das Menü, andere Klicks nicht", () => {
    knopf().click();
    nav().querySelector("button")!.click();
    expect(istOffen()).toBe(true);
    nav().querySelector("a")!.click();
    expect(istOffen()).toBe(false);
    menueSetzen(true);
    document.querySelector<HTMLButtonElement>(".mitteilungen__knopf")!.click();
    expect(istOffen()).toBe(false);
  });
});
