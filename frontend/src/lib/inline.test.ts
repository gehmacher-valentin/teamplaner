// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { einzeiligMachen, initInline, verpassteAenderungenNachholen } from "./inline";

function aufbauen() {
  document.body.innerHTML = `
    <input id="titel" data-inline value="">
    <input id="fokus" data-inline value="">
    <textarea id="text" data-inline>alt</textarea>
    <input id="ohne" value="">`;
  const felder = ["titel", "fokus", "text", "ohne"].map((id) => document.getElementById(id) as HTMLInputElement);
  const geaendert: string[] = [];
  document.addEventListener("change", (e) => geaendert.push((e.target as HTMLElement).id));
  return { felder, geaendert };
}

describe("verpassteAenderungenNachholen", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("löst change für vorab geänderte, verlassene Felder aus", () => {
    const { felder: [titel, fokus, text, ohne], geaendert } = aufbauen();
    titel.value = "Vorab";
    fokus.value = "tippt noch";
    fokus.focus();
    text.value = "neu";
    ohne.value = "kein data-inline";
    verpassteAenderungenNachholen(document, "navigate");
    expect(geaendert).toEqual(["titel", "text"]);
  });

  it("lässt unveränderte Felder in Ruhe", () => {
    const { geaendert } = aufbauen();
    const spion = vi.fn();
    document.addEventListener("change", spion);
    verpassteAenderungenNachholen(document, "navigate");
    expect(geaendert).toEqual([]);
    expect(spion).not.toHaveBeenCalled();
  });

  it("speichert beim Zurückgehen oder Neuladen keine wiederhergestellten Eingaben", () => {
    const { felder: [titel], geaendert } = aufbauen();
    titel.value = "vom Browser wiederhergestellt";
    verpassteAenderungenNachholen(document, "back_forward");
    verpassteAenderungenNachholen(document, "reload");
    expect(geaendert).toEqual([]);
  });
});

describe("Einzeilige Werte in mehrzeiligen Feldern (Aufgabentitel, #136)", () => {
  initInline();
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("macht aus eingefügten Zeilenumbrüchen Leerzeichen, die Schreibmarke bleibt dahinter", () => {
    document.body.innerHTML = '<textarea data-inline data-einzeilig></textarea>';
    const feld = document.querySelector("textarea")!;
    feld.value = "Hallenboden\r\n  Nord\nund Süd";
    const hinterNord = feld.value.indexOf("Nord") + "Nord".length;
    feld.setSelectionRange(hinterNord, hinterNord);
    einzeiligMachen(feld);
    expect(feld.value).toBe("Hallenboden Nord und Süd");
    expect(feld.selectionStart).toBe("Hallenboden Nord".length);
  });

  it("Enter speichert auch mit Umschalttaste, statt eine neue Zeile einzufügen", () => {
    document.body.innerHTML = '<textarea data-inline data-einzeilig>Titel</textarea><textarea id="mehr" data-inline>Text</textarea>';
    const [titel, mehr] = document.querySelectorAll("textarea");
    titel.focus();
    const enter = new KeyboardEvent("keydown", { key: "Enter", shiftKey: true, bubbles: true, cancelable: true });
    titel.dispatchEvent(enter);
    expect(enter.defaultPrevented).toBe(true);
    expect(document.activeElement).not.toBe(titel);
    mehr.focus();
    const umbruch = new KeyboardEvent("keydown", { key: "Enter", shiftKey: true, bubbles: true, cancelable: true });
    mehr.dispatchEvent(umbruch);
    expect(umbruch.defaultPrevented).toBe(false); // gewöhnliche Textfelder: Umschalt+Enter bleibt Zeilenumbruch
  });

  it("räumt beim Tippen auf", () => {
    document.body.innerHTML = '<textarea data-inline data-einzeilig></textarea>';
    const feld = document.querySelector("textarea")!;
    feld.value = "a\nb";
    feld.dispatchEvent(new Event("input", { bubbles: true }));
    expect(feld.value).toBe("a b");
  });
});
