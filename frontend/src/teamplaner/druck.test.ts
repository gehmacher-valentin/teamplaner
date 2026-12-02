import { describe, expect, it } from "vitest";
import { konfliktTageDerWoche, spaltenVorlage, wochenBloecke, wochenSpuren } from "./druck";
import { tageZwischen } from "./logik";

// Mo 30.11.2026 bis So 13.12.2026: zwei volle Wochen
const ZWEI_WOCHEN = tageZwischen("2026-11-30", "2026-12-13");
const WOCHE_1 = ZWEI_WOCHEN.slice(0, 7);
const WOCHE_2 = ZWEI_WOCHEN.slice(7);

describe("wochenBloecke", () => {
  it("teilt den Zeitraum in Wochen Mo bis So", () => {
    expect(wochenBloecke(ZWEI_WOCHEN)).toEqual([WOCHE_1, WOCHE_2]);
  });
  it("ergibt bei vier Wochen vier Blöcke zu je sieben Tagen", () => {
    const bloecke = wochenBloecke(tageZwischen("2026-11-30", "2026-12-27"));
    expect(bloecke).toHaveLength(4);
    expect(bloecke.every((b) => b.length === 7)).toBe(true);
    expect(bloecke.map((b) => b[0])).toEqual(["2026-11-30", "2026-12-07", "2026-12-14", "2026-12-21"]);
  });
  it("schneidet einen Zeitraum, der nicht am Montag beginnt, an der Wochengrenze", () => {
    expect(wochenBloecke(tageZwischen("2026-12-05", "2026-12-08"))).toEqual([
      ["2026-12-05", "2026-12-06"],
      ["2026-12-07", "2026-12-08"],
    ]);
  });
  it("liefert für keine Tage keine Blöcke", () => {
    expect(wochenBloecke([])).toEqual([]);
  });
});

describe("spaltenVorlage", () => {
  it("macht Samstag und Sonntag schmal", () => {
    expect(spaltenVorlage(WOCHE_1)).toBe("1fr 1fr 1fr 1fr 1fr 0.55fr 0.55fr");
  });
  it("lässt einen Feiertag unter der Woche breit", () => {
    // Di 08.12. ist Feiertag, zählt aber als normale Spalte
    expect(spaltenVorlage(WOCHE_2).split(" ")[1]).toBe("1fr");
  });
});

describe("wochenSpuren", () => {
  const e = (id: number, von: string, bis: string) => ({ id, von, bis });

  it("schneidet einen Eintrag über zwei Wochen in je einen Teil mit offenem Rand", () => {
    const eintraege = [e(1, "2026-12-03", "2026-12-09")];
    const w1 = wochenSpuren(eintraege, WOCHE_1);
    const w2 = wochenSpuren(eintraege, WOCHE_2);
    expect(w1).toHaveLength(1);
    expect(w1[0][0].position).toEqual({ start: 3, ende: 6, linksAbgeschnitten: false, rechtsAbgeschnitten: true });
    expect(w2[0][0].position).toEqual({ start: 0, ende: 2, linksAbgeschnitten: true, rechtsAbgeschnitten: false });
  });

  it("lässt Einträge anderer Wochen weg", () => {
    expect(wochenSpuren([e(1, "2026-12-14", "2026-12-15"), e(2, "2026-11-20", "2026-11-29")], WOCHE_1)).toEqual([]);
  });

  it("legt nicht überlappende Einträge in dieselbe Spur", () => {
    const spuren = wochenSpuren([e(1, "2026-11-30", "2026-12-01"), e(2, "2026-12-02", "2026-12-04")], WOCHE_1);
    expect(spuren).toHaveLength(1);
    expect(spuren[0].map((b) => b.eintrag.id)).toEqual([1, 2]);
  });

  it("verteilt Überschneidungen auf eigene Spuren", () => {
    const spuren = wochenSpuren(
      [e(1, "2026-11-30", "2026-12-04"), e(2, "2026-12-02", "2026-12-02"), e(3, "2026-12-03", "2026-12-03")],
      WOCHE_1,
    );
    expect(spuren.map((s) => s.map((b) => b.eintrag.id))).toEqual([[1], [2, 3]]);
  });

  it("spurt je Woche neu: ein langer Eintrag der Vorwoche erzwingt keine zweite Spur", () => {
    const eintraege = [e(1, "2026-11-30", "2026-12-04"), e(2, "2026-11-30", "2026-11-30"), e(3, "2026-12-08", "2026-12-08")];
    expect(wochenSpuren(eintraege, WOCHE_1)).toHaveLength(2);
    expect(wochenSpuren(eintraege, WOCHE_2)).toHaveLength(1);
  });
});

describe("konfliktTageDerWoche", () => {
  it("liefert nur die Tage dieser Person in dieser Woche", () => {
    const konflikte = new Set(["1:2026-12-02", "2:2026-12-02", "1:2026-12-09"]);
    expect([...konfliktTageDerWoche(konflikte, 1, WOCHE_1)]).toEqual(["2026-12-02"]);
    expect([...konfliktTageDerWoche(konflikte, 1, WOCHE_2)]).toEqual(["2026-12-09"]);
    expect(konfliktTageDerWoche(konflikte, 3, WOCHE_1).size).toBe(0);
  });
});
