// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { beiRueckkehr } from "./rueckkehr";

let sichtbar: DocumentVisibilityState = "visible";
Object.defineProperty(document, "visibilityState", { configurable: true, get: () => sichtbar });

function wechseln(zustand: DocumentVisibilityState) {
  sichtbar = zustand;
  document.dispatchEvent(new Event("visibilitychange"));
}

describe("Live-Verbindung nach Rückkehr in den Vordergrund", () => {
  let abmelden = () => {};
  afterEach(() => {
    abmelden();
    sichtbar = "visible";
  });

  it("verbindet nach längerer Zeit im Hintergrund neu", () => {
    let uhr = 0;
    const neu = vi.fn();
    abmelden = beiRueckkehr(neu, 10_000, () => uhr);
    wechseln("hidden");
    uhr = 60_000;
    wechseln("visible");
    expect(neu).toHaveBeenCalledTimes(1);
  });

  it("nicht nach kurzem Wechsel in eine andere App", () => {
    let uhr = 0;
    const neu = vi.fn();
    abmelden = beiRueckkehr(neu, 10_000, () => uhr);
    wechseln("hidden");
    uhr = 3_000;
    wechseln("visible");
    expect(neu).not.toHaveBeenCalled();
  });

  it("nach dem Zurück-Knopf aus dem Zwischenspeicher", () => {
    const neu = vi.fn();
    abmelden = beiRueckkehr(neu);
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: false }));
    expect(neu).toHaveBeenCalledTimes(1);
  });

  it("nach dem Abmelden nicht mehr", () => {
    let uhr = 0;
    const neu = vi.fn();
    beiRueckkehr(neu, 10_000, () => uhr)();
    wechseln("hidden");
    uhr = 60_000;
    wechseln("visible");
    expect(neu).not.toHaveBeenCalled();
  });
});
