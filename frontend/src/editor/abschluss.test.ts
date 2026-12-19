// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { abschlussVorbereiten } from "./abschluss";

let anfragen: string[];

beforeEach(() => {
  vi.useFakeTimers();
  anfragen = [];
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    anfragen.push(url);
    return Promise.resolve(new Response(null, { status: 204 }));
  }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

function htmx(name: string, elt: Element) {
  document.dispatchEvent(new CustomEvent(name, { detail: { elt } }));
}

describe("Ende der Bearbeitung melden (#143)", () => {
  it("nach dem Verlassen mit kurzer Verzögerung, einmal", () => {
    const a = abschlussVorbereiten("/aufgaben/1/beschreibung/fertig/", null)!;
    a.planen();
    expect(anfragen).toEqual([]);
    vi.advanceTimersByTime(1500);
    expect(anfragen).toEqual(["/aufgaben/1/beschreibung/fertig/"]);
  });

  it("zurück in den Editor (Werkzeugleiste) bricht ab", () => {
    const a = abschlussVorbereiten("/x/", null)!;
    a.planen();
    vi.advanceTimersByTime(500);
    a.abbrechen();
    vi.advanceTimersByTime(5000);
    expect(anfragen).toEqual([]);
  });

  it("wartet auf eine laufende Speicherung des Formulars", () => {
    document.body.innerHTML = "<form></form><form id='anderes'></form>";
    const [formular, anderes] = document.querySelectorAll("form");
    const a = abschlussVorbereiten("/x/", formular)!;
    htmx("htmx:beforeRequest", formular);
    htmx("htmx:beforeRequest", anderes);
    a.jetzt();
    expect(anfragen).toEqual([]);
    htmx("htmx:afterRequest", anderes);
    expect(anfragen).toEqual([]);
    htmx("htmx:afterRequest", formular);
    expect(anfragen).toEqual(["/x/"]);
  });

  it("ohne Adresse (Notizen, kein Protokoll) nichts", () => {
    expect(abschlussVorbereiten(undefined, null)).toBeNull();
  });
});
