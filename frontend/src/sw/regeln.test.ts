import { describe, expect, it } from "vitest";
import { cacheErlaubt, pushDatenLesen, sichereAdresse } from "./regeln";

const HERKUNFT = "https://tagora.example.test";

describe("Service Worker: was aus dem Cache kommen darf", () => {
  it("nur statische Dateien mit Hash von Django", () => {
    expect(cacheErlaubt("/static/dist/main.3f2a9c1b7d4e.js")).toBe(true);
    expect(cacheErlaubt("/static/dist/assets/ibm-plex-sans-latin-400-normal-Bt3a.0123456789ab.woff2")).toBe(true);
    expect(cacheErlaubt("/static/dist/main.js")).toBe(false); // Entwicklung: ohne Hash, ändert sich
    expect(cacheErlaubt("/static/manifest.json")).toBe(false);
  });

  it("nie Seiten, API oder Anhänge", () => {
    expect(cacheErlaubt("/")).toBe(false);
    expect(cacheErlaubt("/api/planung/raster")).toBe(false);
    expect(cacheErlaubt("/anhaenge/12/")).toBe(false);
    expect(cacheErlaubt("/anhaenge/12/bild.3f2a9c1b7d4e.png")).toBe(false);
  });
});

describe("Service Worker: Ziel einer Benachrichtigung", () => {
  it("Pfade dieser Seite", () => {
    expect(sichereAdresse("/aufgaben/5/", HERKUNFT)).toBe(`${HERKUNFT}/aufgaben/5/`);
    expect(sichereAdresse(`${HERKUNFT}/bestellungen/`, HERKUNFT)).toBe(`${HERKUNFT}/bestellungen/`);
  });

  it("fremde Adressen und Unsinn führen in den Posteingang", () => {
    for (const url of ["https://boese.example/", "//boese.example/x", "javascript:alert(1)", "", null, 42, undefined]) {
      expect(sichereAdresse(url, HERKUNFT)).toBe(`${HERKUNFT}/posteingang/`);
    }
  });
});

describe("Service Worker: Inhalt einer Push-Nachricht", () => {
  it("liest den Inhalt vom Server", () => {
    const daten = pushDatenLesen(JSON.stringify({ titel: "Tagora · Labor", text: "Neue Aufgabe", url: "/aufgaben/3/", kennung: "b7", ungelesen: 4 }));
    expect(daten).toEqual({ titel: "Tagora · Labor", text: "Neue Aufgabe", url: "/aufgaben/3/", kennung: "b7", ungelesen: 4 });
  });

  it("zeigt bei kaputtem Inhalt trotzdem etwas an", () => {
    expect(pushDatenLesen("kein json")).toEqual({ titel: "Tagora", text: "", url: "/posteingang/", kennung: "" });
    expect(pushDatenLesen(undefined).titel).toBe("Tagora");
    expect(pushDatenLesen(JSON.stringify({ titel: 5, ungelesen: -1 }))).toEqual({ titel: "Tagora", text: "", url: "/posteingang/", kennung: "" });
    expect(pushDatenLesen(JSON.stringify({ ungelesen: 2.7 })).ungelesen).toBe(2);
  });
});
