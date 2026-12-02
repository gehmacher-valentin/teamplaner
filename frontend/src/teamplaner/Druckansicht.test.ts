// @vitest-environment jsdom
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it } from "vitest";
import { Druckansicht } from "./Druckansicht";
import { tageZwischen } from "./logik";
import type { Eintrag, Person } from "./typen";

const person = (id: number, name: string, extra: Partial<Person> = {}): Person => ({
  id, name, initialen: name.slice(0, 2), foto: null, bereich_id: 1, gewerke: ["Schlosserei"], gewerk_ids: [1],
  platzhalter: false, archiviert: false, ich: false, einteilbar: true, auswaehlbar: true, ...extra,
});

function rendern(eintraege: Map<number, Eintrag[]> = new Map(), konflikte = new Set<string>()) {
  const wurzel = document.createElement("div");
  wurzel.innerHTML = renderToStaticMarkup(createElement(Druckansicht, {
    titel: "Teamplaner · Werkstatt",
    spalten: tageZwischen("2026-11-30", "2026-12-13"),
    frei: new Map([["2026-12-05", "Wochenende"], ["2026-12-06", "Wochenende"], ["2026-12-08", "Mariä Empfängnis"]]),
    infos: new Map([["2026-12-02", "Lieferung Stahl"]]),
    tagesfreigaben: null,
    freigabeName: "",
    gruppen: [
      { id: 2, name: "Werkstatt", personen: [person(3, "Zoe Zach"), person(1, "Anna Berger")] },
      { id: 1, name: "Büro", personen: [person(2, "Platzhalter Ferialpraxis", { platzhalter: true, gewerke: [] })] },
    ],
    eintraegeJePerson: eintraege,
    konflikte,
    aufgaben: { 7: { id: 7, titel: "Schaltschrank", eltern: null, projekt_id: 4, gewerk: "", gewerk_id: null, status: "", erledigt: false,
      schaetzung: null, eingeteilt: 0, personen: 0, faellig_am: null, anhaenge: 0, url: "/a/7" } },
    projekte: { 4: { id: 4, name: "Rinne 3", farbe: "blau" } },
    gedimmt: () => false,
  }));
  return wurzel;
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("Druckansicht", () => {
  it("druckt je Woche eine eigene Tabelle mit Kopf (Seitenkopf, Tage, Tagesinfo) im <thead>", () => {
    const w = rendern();
    const wochen = w.querySelectorAll("table.tp-druck__woche");
    expect(wochen).toHaveLength(2);
    const kopf = wochen[0].querySelector("thead")!;
    expect(kopf.textContent).toContain("KW 49 · 30.11. – 06.12.2026");
    expect(kopf.querySelectorAll(".tp-druck__tag")).toHaveLength(7);
    expect(kopf.textContent).toContain("Lieferung Stahl");
    expect(wochen[1].querySelector("thead")!.textContent).toContain("Mariä Empfängnis");
    expect(wochen[0].querySelector("tfoot .tp-druck__legende")).not.toBeNull();
  });

  it("markiert Wochenende und Feiertag, Wochenende ohne Namen", () => {
    const tage = rendern().querySelectorAll("table")[1].querySelectorAll("thead .tp-druck__tag");
    expect(tage[1].className).toContain("tp-druck--ft");
    expect(tage[5].className).toContain("tp-druck--we");
    expect(tage[5].textContent).not.toContain("Wochenende");
  });

  it("übernimmt Reihenfolge und Gruppen vom Bildschirm und druckt Platzhalter mit", () => {
    const zeilen = [...rendern().querySelectorAll("table")[0].querySelectorAll("tbody tr")].map((z) => z.textContent);
    expect(zeilen).toEqual([
      "Werkstatt",
      "Zoe ZachSchlosserei",
      "Anna BergerSchlosserei",
      "Büro",
      "Platzhalter FerialpraxisPlatzhalter · kein Konto",
    ]);
  });

  it("schneidet Einträge an der Woche und kennzeichnet Doppelbelegung ohne Rufzeichen", () => {
    const eintraege = new Map<number, Eintrag[]>([[1, [
      { art: "einteilung", id: 1, aufgabe_id: 7, person_id: 1, von: "2026-12-03", bis: "2026-12-09", version: 1 },
      { art: "abwesenheit", id: 2, person_id: 1, von: "2026-12-03", bis: "2026-12-03", version: 1 },
    ]]]);
    const w = rendern(eintraege, new Set(["1:2026-12-03"]));
    const [w1, w2] = w.querySelectorAll("table");
    const balken1 = w1.querySelectorAll(".tp-druck__balken");
    expect(balken1).toHaveLength(2);
    expect(balken1[0].className).toContain("pf-blau");
    expect(balken1[0].className).toContain("tp-druck__balken--rechts-offen");
    expect(balken1[0].textContent).toBe("SchaltschrankRinne 3");
    expect((balken1[1] as HTMLElement).style.gridRow).toBe("2");
    expect(w2.querySelector(".tp-druck__balken")!.className).toContain("tp-druck__balken--links-offen");
    expect(w1.querySelectorAll(".tp-druck--konflikt")).toHaveLength(1);
    expect(w.textContent).not.toContain("!");
  });
});
