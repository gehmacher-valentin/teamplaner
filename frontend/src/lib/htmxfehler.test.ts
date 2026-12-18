// @vitest-environment jsdom
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { initHtmxFehler } from "./htmxfehler";

const toasts = () => Array.from(document.querySelectorAll("#toasts .toast")).map((el) => el.textContent?.trim());

function ereignis(name: string, kopf: Record<string, string> = {}) {
  document.body.dispatchEvent(new CustomEvent(name, { bubbles: true, detail: { requestConfig: { headers: kopf } } }));
}

beforeAll(() => initHtmxFehler());
afterEach(() => {
  document.body.innerHTML = "";
});

describe("Fehler von HTMX-Anfragen (#149)", () => {
  it("Hintergrundabfragen (Glocke) bleiben still", () => {
    ereignis("htmx:sendError", { "X-Hintergrund": "1" });
    ereignis("htmx:responseError", { "X-Hintergrund": "1" });
    expect(toasts()).toEqual([]);
  });

  it("eigene Anfragen melden genau einen Toast, auch wenn sie wiederholt scheitern", () => {
    ereignis("htmx:responseError");
    ereignis("htmx:responseError");
    expect(toasts()).toEqual(["Speichern fehlgeschlagen – bitte erneut versuchen."]);
  });

  it("ohne Verbindung ein eigener Text", () => {
    ereignis("htmx:sendError");
    expect(toasts()).toEqual(["Keine Verbindung zum Server – bitte erneut versuchen."]);
  });
});
