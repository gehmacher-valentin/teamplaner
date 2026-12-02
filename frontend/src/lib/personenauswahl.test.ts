// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { gewaehlteBereiche, initBereichsauswahl, initPersonenauswahl, ueberBereich } from "./personenauswahl";

describe("Personenauswahl mit Bereichen", () => {
  it("liest die gewählten Bereiche und formuliert den Hinweis", () => {
    document.documentElement.lang = "de";
    document.body.innerHTML = `<div>
      <input type="checkbox" value="1" data-bereich-name="Werkstatt" checked>
      <input type="checkbox" value="2" data-bereich-name="Service"></div>`;
    const bereiche = gewaehlteBereiche(document.body);
    expect([...bereiche]).toEqual([["1", "Werkstatt"]]);
    expect(ueberBereich("1", bereiche)).toBe("über Bereich Werkstatt");
    expect(ueberBereich("2", bereiche)).toBe("");
    expect(ueberBereich(undefined, bereiche)).toBe("");
  });

  it("zeigt „über Bereich“ bei Personen gewählter Bereiche und folgt der Auswahl", () => {
    document.documentElement.lang = "de";
    document.body.innerHTML = `<form>
      <fieldset data-bereichsauswahl><div class="personenauswahl__liste">
        <label class="personenauswahl__eintrag"><input type="checkbox" name="b" value="1" data-bereich-name="Werkstatt"><span>Werkstatt</span></label>
      </div></fieldset>
      <fieldset data-personenauswahl><div class="personenauswahl__liste">
        <label class="personenauswahl__eintrag"><input type="checkbox" name="p" value="5" data-bereich="1"><span>Person 05</span><span data-ueber-bereich hidden></span></label>
        <label class="personenauswahl__eintrag"><input type="checkbox" name="p" value="6" data-bereich="2"><span>Person 06</span><span data-ueber-bereich hidden></span></label>
      </div></fieldset></form>`;
    initPersonenauswahl(document);
    initBereichsauswahl(document);
    const hinweise = Array.from(document.querySelectorAll<HTMLElement>("[data-ueber-bereich]"));
    expect(hinweise.map((h) => h.hidden)).toEqual([true, true]);

    const bereich = document.querySelector<HTMLInputElement>('input[name="b"]')!;
    bereich.checked = true;
    bereich.dispatchEvent(new Event("change", { bubbles: true }));
    expect(hinweise.map((h) => [h.hidden, h.textContent])).toEqual([[false, "über Bereich Werkstatt"], [true, ""]]);
    expect(bereich.closest("label")!.classList.contains("personenauswahl__eintrag--an")).toBe(true);
    // Die Personen selbst bleiben unverändert (nur additiv)
    expect(document.querySelectorAll('input[name="p"]:checked').length).toBe(0);

    bereich.checked = false;
    bereich.dispatchEvent(new Event("change", { bubbles: true }));
    expect(hinweise.every((h) => h.hidden)).toBe(true);
  });
});
