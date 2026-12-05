// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { verpassteAenderungenNachholen } from "./inline";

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
