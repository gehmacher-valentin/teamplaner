// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { toast } from "./toast";

const anzahl = () => document.querySelectorAll("#toasts .toast:not(.toast--weg)").length;

afterEach(() => {
  document.body.innerHTML = "";
});

describe("Gleiche Toasts nur einmal (#149)", () => {
  it("zweimal derselbe Fehler ergibt einen Toast, der hervorgehoben wird", () => {
    toast("Speichern fehlgeschlagen", { art: "fehler" });
    toast("Speichern fehlgeschlagen", { art: "fehler" });
    expect(anzahl()).toBe(1);
    expect(document.querySelector(".toast")!.classList.contains("toast--erneut")).toBe(true);
  });

  it("nach dem Schließen erscheint er wieder", () => {
    const zu = toast("x", { art: "fehler" });
    zu();
    expect(anzahl()).toBe(0);
    toast("x", { art: "fehler" });
    expect(anzahl()).toBe(1);
  });

  it("anderer Text oder andere Art ergibt einen eigenen Toast", () => {
    toast("x", { art: "fehler" });
    toast("y", { art: "fehler" });
    toast("x", { art: "info" });
    expect(anzahl()).toBe(3);
  });

  it("Toasts mit Aktion werden nicht zusammengefasst", () => {
    toast("Gelöscht", { aktion: { text: "Rückgängig", ausfuehren: () => {} } });
    toast("Gelöscht", { aktion: { text: "Rückgängig", ausfuehren: () => {} } });
    expect(anzahl()).toBe(2);
  });

  it("gilt auch für Meldungen, die der Server in die Seite geschrieben hat", () => {
    document.body.innerHTML = '<div id="toasts"><div class="toast toast--fehler"><span class="toast__text">x</span></div></div>';
    toast("x", { art: "fehler" });
    expect(anzahl()).toBe(1);
  });
});
