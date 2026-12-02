// @vitest-environment jsdom
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { initLightbox } from "./lightbox";

beforeAll(() => {
  // jsdom kennt showModal/close noch nicht
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); };
  initLightbox();
});

afterEach(() => {
  document.body.innerHTML = "";
});

function kachel(pk: number, name: string, bild = true) {
  const daten = bild ? ` data-lightbox data-adresse="/anhaenge/${pk}/" data-name="${name}"` : "";
  return `<div class="anhang-kachel"${daten}>
    <a class="anhang-kachel__vorschau" href="/anhaenge/${pk}/" target="_blank" id="vorschau-${pk}">x</a>
    <a class="anhang-kachel__name" href="/anhaenge/${pk}/" target="_blank" id="name-${pk}">${name}</a>
  </div>`;
}

function seite() {
  document.body.innerHTML = `<div class="anhaenge">${kachel(1, "a.jpg")}${kachel(2, "plan.pdf", false)}${kachel(3, "b.png")}${kachel(4, "c.webp")}</div>
    <div class="anhaenge">${kachel(9, "andere.gif")}</div>`;
}

function klick(id: string, init: MouseEventInit = {}) {
  const el = document.getElementById(id)!;
  el.focus();
  const e = new MouseEvent("click", { bubbles: true, cancelable: true, button: 0, ...init });
  el.dispatchEvent(e);
  return e;
}

const lightbox = () => document.querySelector<HTMLDialogElement>("dialog.lightbox");
const knopf = <T extends HTMLElement = HTMLButtonElement>(name: string) => lightbox()!.querySelector<T>(`[data-lb="${name}"]`)!;
const bild = () => lightbox()!.querySelector<HTMLImageElement>(".lightbox__bild")!;
const position = () => lightbox()!.querySelector(".lightbox__position")!;
const taste = (key: string) => lightbox()!.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));

describe("Bild-Anhänge im Overlay", () => {
  it("normaler Klick öffnet das Overlay mit Bild, Name, Position, Download und neuem Tab", () => {
    seite();
    const e = klick("vorschau-3");
    expect(e.defaultPrevented).toBe(true);
    expect(lightbox()!.hasAttribute("open")).toBe(true);
    expect(bild().getAttribute("src")).toBe("/anhaenge/3/");
    expect(bild().alt).toBe("b.png");
    expect(lightbox()!.querySelector(".lightbox__name")!.textContent).toBe("b.png");
    expect(position().textContent).toBe("2 / 3"); // nur Bilder derselben Liste, PDF zählt nicht
    expect(knopf<HTMLAnchorElement>("herunterladen").getAttribute("href")).toBe("/anhaenge/3/");
    expect(knopf<HTMLAnchorElement>("herunterladen").getAttribute("download")).toBe("b.png");
    expect(knopf<HTMLAnchorElement>("neuer_tab").target).toBe("_blank");
    expect(knopf("schliessen").getAttribute("aria-label")).toBe("Schließen");
    lightbox()!.querySelectorAll("[data-lb]").forEach((k) => expect(k.getAttribute("aria-label")).toBeTruthy());
  });

  it("Modifier-Klick, Mittelklick und PDF öffnen kein Overlay", () => {
    seite();
    for (const init of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }]) {
      expect(klick("vorschau-1", init).defaultPrevented).toBe(false);
      expect(lightbox()).toBeNull();
    }
    expect(klick("vorschau-2").defaultPrevented).toBe(false);
    expect(klick("name-2").defaultPrevented).toBe(false);
    expect(lightbox()).toBeNull();
  });

  it("blättert mit Knöpfen und Pfeiltasten, an den Enden ist Schluss", () => {
    seite();
    klick("name-1"); // auch der Dateiname öffnet das Overlay
    expect(position().textContent).toBe("1 / 3");
    expect(knopf("zurueck").disabled).toBe(true);
    taste("ArrowLeft");
    expect(position().textContent).toBe("1 / 3");
    knopf("weiter").click();
    expect(bild().getAttribute("src")).toBe("/anhaenge/3/");
    expect(knopf("zurueck").disabled).toBe(false);
    taste("ArrowRight");
    expect(position().textContent).toBe("3 / 3");
    expect(bild().getAttribute("src")).toBe("/anhaenge/4/");
    expect(knopf("weiter").disabled).toBe(true);
    expect(knopf<HTMLAnchorElement>("herunterladen").getAttribute("download")).toBe("c.webp");
    taste("ArrowRight");
    expect(position().textContent).toBe("3 / 3");
    knopf("zurueck").click();
    expect(position().textContent).toBe("2 / 3");
  });

  it("ein einzelnes Bild hat keine Pfeile und keine Position", () => {
    seite();
    klick("vorschau-9");
    expect(knopf("zurueck").hidden).toBe(true);
    expect(knopf("weiter").hidden).toBe(true);
    expect((position() as HTMLElement).hidden).toBe(true);
  });

  it("Zoom per Knopf, Taste, Doppelklick und Rad; Einpassen und Blättern setzen ihn zurück", () => {
    seite();
    klick("vorschau-1");
    expect(bild().style.transform).toBe("");
    knopf("vergroessern").click();
    expect(bild().style.transform).toContain("scale(1.5)");
    expect(lightbox()!.classList.contains("lightbox--gezoomt")).toBe(true);
    taste("+");
    expect(bild().style.transform).toContain("scale(2.25)");
    taste("-");
    expect(bild().style.transform).toContain("scale(1.5)");
    taste("0");
    expect(bild().style.transform).toBe("");
    bild().dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    expect(bild().style.transform).toContain("scale(2)");
    bild().dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    expect(bild().style.transform).toBe("");
    lightbox()!.querySelector(".lightbox__buehne")!.dispatchEvent(new WheelEvent("wheel", { deltaY: -200, bubbles: true, cancelable: true }));
    expect(bild().style.transform).toMatch(/scale\(1\.4/);
    knopf("einpassen").click();
    expect(bild().style.transform).toBe("");
    taste("+");
    knopf("weiter").click();
    expect(bild().style.transform).toBe("");
    expect(lightbox()!.classList.contains("lightbox--gezoomt")).toBe(false);
    // Verkleinern geht nicht unter „eingepasst“
    knopf("verkleinern").click();
    expect(bild().style.transform).toBe("");
  });

  it("Esc, Schließen-Knopf und Klick neben das Bild schließen, Fokus zurück auf den Link", () => {
    seite();
    klick("vorschau-3");
    lightbox()!.dispatchEvent(new Event("cancel", { cancelable: true }));
    expect(lightbox()).toBeNull();
    expect(document.activeElement).toBe(document.getElementById("vorschau-3"));

    klick("name-1");
    knopf("schliessen").click();
    expect(lightbox()).toBeNull();
    expect(document.activeElement).toBe(document.getElementById("name-1"));

    klick("vorschau-1");
    bild().click(); // Klick aufs Bild selbst schließt nicht
    expect(lightbox()).not.toBeNull();
    lightbox()!.querySelector<HTMLElement>(".lightbox__buehne")!.click();
    expect(lightbox()).toBeNull();
  });
});
