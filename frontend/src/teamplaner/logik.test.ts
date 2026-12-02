import { describe, expect, it } from "vitest";
import {
  doppelbelegungen,
  duplikat,
  istKopierbar,
  kalenderwoche,
  position,
  reihenfolgeVerschieben,
  spuren,
  verschieben,
  zaehlendeTage,
  zielZeile,
} from "./logik";

// Mo 19.10.2026 … So 01.11.2026, Mo 26.10. Nationalfeiertag; Wochenenden kommen vom Server als frei
const FREI = new Map([["2026-10-24", "Wochenende"], ["2026-10-25", "Wochenende"], ["2026-10-26", "Nationalfeiertag"]]);
const SPALTEN = ["2026-10-19", "2026-10-20", "2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24", "2026-10-25",
  "2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", "2026-10-30", "2026-10-31", "2026-11-01"];

describe("zaehlendeTage", () => {
  it("überspringt Wochenende und Feiertag bei mehrtägigen Balken", () => {
    expect(zaehlendeTage("2026-10-23", "2026-10-27", FREI)).toEqual(["2026-10-23", "2026-10-27"]);
  });
  it("zählt eintägige Einteilung auf Feiertag und Wochenende", () => {
    expect(zaehlendeTage("2026-10-26", "2026-10-26", FREI)).toEqual(["2026-10-26"]);
    expect(zaehlendeTage("2026-10-24", "2026-10-24", FREI)).toEqual(["2026-10-24"]);
  });
});

describe("doppelbelegungen", () => {
  it("erkennt Überschneidung und Abwesenheit, nicht aber den Feiertag im Balken", () => {
    const e = [
      { person_id: 1, von: "2026-10-23", bis: "2026-10-27" },
      { person_id: 1, von: "2026-10-26", bis: "2026-10-28" },
    ];
    const a = [{ person_id: 1, von: "2026-10-28", bis: "2026-10-28" }];
    expect([...doppelbelegungen(e, a, FREI)].sort()).toEqual(["1:2026-10-27", "1:2026-10-28"]);
  });
});

describe("position", () => {
  it("setzt Balken über das Wochenende zusammenhängend", () => {
    expect(position("2026-10-22", "2026-10-27", SPALTEN)).toEqual({
      start: 3, ende: 8, linksAbgeschnitten: false, rechtsAbgeschnitten: false,
    });
  });
  it("schneidet Balken am Rand ab", () => {
    expect(position("2026-10-14", "2026-10-20", SPALTEN)).toMatchObject({ start: 0, ende: 1, linksAbgeschnitten: true });
    expect(position("2026-11-02", "2026-11-03", SPALTEN)).toBeNull();
    expect(position("2026-10-31", "2026-11-03", SPALTEN)).toMatchObject({ start: 12, ende: 13, rechtsAbgeschnitten: true });
  });
});

describe("spuren", () => {
  it("legt überlappende Balken in eigene Spuren", () => {
    const p = (start: number, ende: number) => ({ position: { start, ende, linksAbgeschnitten: false, rechtsAbgeschnitten: false } });
    const s = spuren([p(0, 2), p(3, 4), p(1, 1), p(2, 5)]);
    expect(s.map((spur) => spur.map((x) => x.position.start))).toEqual([[0, 3], [1, 2]]);
  });
});

describe("Kalendertage", () => {
  it("verschiebt um sichtbare Spalten, auch aufs Wochenende", () => {
    expect(verschieben("2026-10-21", "2026-10-23", 1)).toEqual({ von: "2026-10-22", bis: "2026-10-24" });
    expect(verschieben("2026-10-26", "2026-10-26", -2)).toEqual({ von: "2026-10-24", bis: "2026-10-24" });
  });
  it("berechnet ISO-Kalenderwochen", () => {
    expect(kalenderwoche("2026-10-19")).toBe(43);
    expect(kalenderwoche("2027-01-01")).toBe(53);
    expect(kalenderwoche("2026-01-01")).toBe(1);
  });
});


describe("duplikat (Umschalttaste + Ziehen)", () => {
  const einteilung = { art: "einteilung" as const, id: 5, aufgabe_id: 7, person_id: 1, von: "2026-10-19", bis: "2026-10-21", version: 3 };
  const freitext = { art: "freitext" as const, id: 6, person_id: 1, von: "2026-10-19", bis: "2026-10-19", text: "Messe", version: 1 };
  const abwesenheit = { art: "abwesenheit" as const, id: 8, person_id: 1, von: "2026-10-19", bis: "2026-10-19", version: 1 };

  it("übernimmt Aufgabe bzw. Text an Zielperson und Zielzeitraum, ohne ID und Version", () => {
    expect(duplikat(einteilung, 2, "2026-10-26", "2026-10-28")).toEqual({
      art: "einteilung", aufgabe_id: 7, person_id: 2, von: "2026-10-26", bis: "2026-10-28",
    });
    expect(duplikat(freitext, 1, "2026-10-20", "2026-10-20")).toEqual({
      art: "freitext", text: "Messe", person_id: 1, von: "2026-10-20", bis: "2026-10-20",
    });
  });
  it("kopiert bei gleicher Person und gleichem Zeitraum nichts", () => {
    expect(duplikat(einteilung, 1, "2026-10-19", "2026-10-21")).toBeNull();
    expect(duplikat(freitext, 1, "2026-10-19", "2026-10-19")).toBeNull();
    // andere Person, gleicher Zeitraum: kopieren
    expect(duplikat(einteilung, 2, "2026-10-19", "2026-10-21")).not.toBeNull();
  });
  it("kopiert keine Abwesenheiten", () => {
    expect(istKopierbar(abwesenheit)).toBe(false);
    expect(istKopierbar(einteilung)).toBe(true);
    expect(istKopierbar(freitext)).toBe(true);
    expect(duplikat(abwesenheit, 2, "2026-10-26", "2026-10-26")).toBeNull();
  });
});

describe("Reihenfolge der Personen", () => {
  it("verschiebt in der vollen Liste nach oben und unten", () => {
    const alle = [1, 2, 3, 4];
    expect(reihenfolgeVerschieben(alle, alle, 3, 0)).toEqual([3, 1, 2, 4]);
    expect(reihenfolgeVerschieben(alle, alle, 1, 3)).toEqual([2, 3, 4, 1]);
    expect(reihenfolgeVerschieben(alle, alle, 2, 2)).toEqual([1, 3, 2, 4]);
    expect(reihenfolgeVerschieben(alle, alle, 2, 1)).toBe(alle); // unverändert
    expect(reihenfolgeVerschieben(alle, alle, 9, 0)).toBe(alle); // unbekannt
  });
  it("lässt ausgeblendete Personen (Filter) an ihrem Platz", () => {
    const alle = [1, 2, 3, 4, 5, 6];
    const sichtbar = [2, 4, 6];
    // 6 an die Spitze der sichtbaren: direkt vor 2, 1 bleibt davor
    expect(reihenfolgeVerschieben(alle, sichtbar, 6, 0)).toEqual([1, 6, 2, 3, 4, 5]);
    // 2 ans Ende der sichtbaren: direkt hinter 6
    expect(reihenfolgeVerschieben(alle, sichtbar, 2, 2)).toEqual([1, 3, 4, 5, 6, 2]);
    // 6 zwischen 2 und 4: direkt hinter 2
    expect(reihenfolgeVerschieben(alle, sichtbar, 6, 1)).toEqual([1, 2, 6, 3, 4, 5]);
  });
  it("findet die Zielzeile aus der Zeigerhöhe", () => {
    const mitten = [10, 30, 50, 70];
    expect(zielZeile(mitten, 0, 2)).toBe(0);
    expect(zielZeile(mitten, 35, 2)).toBe(2); // zwischen 30 und 50: bleibt
    expect(zielZeile(mitten, 60, 0)).toBe(2); // unter 30 und 50, ohne sich selbst
    expect(zielZeile(mitten, 99, 1)).toBe(3);
  });
});
