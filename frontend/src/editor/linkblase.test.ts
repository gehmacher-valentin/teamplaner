// @vitest-environment jsdom
// Link-Blase (linkblase.ts): reine Hilfen und das Verhalten mit einem echten Editor ohne Layout.
// Lage auf der Seite, neuer Tab und Touch prüft E2E 05/06.
import { Editor } from "@tiptap/core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { erweiterungen } from "./erweiterungen";
import { adresseErgaenzen, adresseKurz, blasenLinks, linkBereich, linkBlase, NACHLAUF_MS, oeffnenErlaubt } from "./linkblase";

describe("Öffnen nur für http, https und mailto", () => {
  it.each(["https://boku.ac.at/plan.pdf", "http://example.com", "HTTPS://EXAMPLE.COM", "mailto:office@example.com", "/aufgaben/3/", "#abschnitt"])(
    "%s darf geöffnet werden",
    (href) => expect(oeffnenErlaubt(href, "https://planer.example/")).toBe(true),
  );
  it.each(["javascript:alert(1)", " javascript:alert(1)", "java\tscript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,<b>x</b>", "vbscript:x", "file:///etc/passwd", "tel:+43123", "ftp://example.com", "", null, undefined])(
    "%s nicht",
    (href) => expect(oeffnenErlaubt(href, "https://planer.example/")).toBe(false),
  );
});

describe("Adresse", () => {
  it("kurz ohne Schema und ohne Schrägstrich am Ende", () => {
    expect(adresseKurz("https://boku.ac.at/")).toBe("boku.ac.at");
    expect(adresseKurz("http://example.com/a/b/")).toBe("example.com/a/b/");
    expect(adresseKurz("mailto:office@example.com")).toBe("mailto:office@example.com");
  });

  it("ergänzt das Schema, leer heißt entfernen", () => {
    expect(adresseErgaenzen("  ")).toBe("");
    expect(adresseErgaenzen("https://")).toBe("");
    expect(adresseErgaenzen(" https://boku.ac.at ")).toBe("https://boku.ac.at");
    expect(adresseErgaenzen("boku.ac.at/plan")).toBe("https://boku.ac.at/plan");
    expect(adresseErgaenzen("office@example.com")).toBe("mailto:office@example.com");
    expect(adresseErgaenzen("/notizen/4/")).toBe("/notizen/4/");
    expect(adresseErgaenzen("javascript:alert(1)")).toBe("javascript:alert(1)"); // lehnt setLink ab
  });

  it("Blase bleibt im Halter", () => {
    expect(blasenLinks(20, 200, 600)).toBe(20);
    expect(blasenLinks(500, 200, 600)).toBe(396);
    expect(blasenLinks(-10, 200, 600)).toBe(4);
    expect(blasenLinks(50, 800, 600)).toBe(4);
  });
});

let editor: Editor;
let halter: HTMLElement;
let blase: ReturnType<typeof linkBlase>;

function starten(html: string, bearbeitbar = true) {
  document.body.innerHTML = '<div class="editor"><div class="editor__flaeche"></div></div>';
  halter = document.querySelector(".editor")!;
  editor = new Editor({ element: halter.firstElementChild as HTMLElement, content: html, extensions: erweiterungen(false, ""), editable: bearbeitbar });
  // jsdom: contenteditable bekommt keinen Fokus, der Editor gilt hier als fokussiert
  editor.view.hasFocus = () => true;
  blase = linkBlase(editor, halter);
}

const el = () => blase.element;
const sichtbar = () => !el().hidden;
const knopf = (name: string) => el().querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)!;
const feld = () => el().querySelector<HTMLInputElement>("input")!;
const html = () => editor.getHTML();
function enter(ziel: HTMLElement, key: string, mehr: KeyboardEventInit = {}) {
  ziel.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...mehr }));
}

// „Siehe “ = 1..6, Link „Plan“ = 7..11
const INHALT = '<p>Siehe <a href="https://boku.ac.at/plan">Plan</a> und mehr</p>';

describe("Link-Blase im Editor", () => {
  beforeEach(() => starten(INHALT));
  afterEach(() => {
    editor.destroy();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("Cursor im Link zeigt Adresse, Öffnen, Bearbeiten und Entfernen; außerhalb zu", () => {
    expect(sichtbar()).toBe(false);
    editor.commands.setTextSelection(9);
    expect(sichtbar()).toBe(true);
    expect(el().parentElement).toBe(halter); // nicht im Text
    expect(el().querySelector(".linkblase__adresse")!.textContent).toBe("boku.ac.at/plan");
    expect(el().querySelector<HTMLElement>(".linkblase__adresse")!.title).toBe("https://boku.ac.at/plan");
    const a = el().querySelector<HTMLAnchorElement>("a.linkblase__oeffnen")!;
    expect(a.getAttribute("href")).toBe("https://boku.ac.at/plan");
    expect(a.target).toBe("_blank");
    expect(a.rel).toBe("noopener noreferrer");
    expect(a.textContent).toBe("Öffnen");
    expect(knopf("Link bearbeiten")).not.toBeNull();
    expect(knopf("Link entfernen")).not.toBeNull();
    expect(html()).not.toContain("linkblase");

    editor.commands.setTextSelection(3);
    expect(sichtbar()).toBe(false);
  });

  it("andere Schemas: kein Öffnen, nur Adresse, Bearbeiten und Entfernen", () => {
    editor.destroy();
    starten('<p>Ruf an: <a href="tel:+43123">Büro</a></p>');
    editor.commands.setTextSelection(12);
    expect(sichtbar()).toBe(true);
    expect(el().querySelector("a")).toBeNull();
    expect(knopf("Link bearbeiten")).not.toBeNull();
  });

  it("Bearbeiten: Enter übernimmt, Esc bricht ab, leer entfernt", () => {
    editor.commands.setTextSelection(9);
    knopf("Link bearbeiten").click();
    expect(feld().value).toBe("https://boku.ac.at/plan");
    expect(document.activeElement).toBe(feld());

    feld().value = "boku.ac.at/neu";
    enter(feld(), "Enter");
    expect(html()).toContain('href="https://boku.ac.at/neu"');
    expect(feld()).toBeNull(); // zurück zur Ansicht
    expect(el().querySelector(".linkblase__adresse")!.textContent).toBe("boku.ac.at/neu");

    knopf("Link bearbeiten").click();
    feld().value = "https://anders.example";
    enter(feld(), "Escape");
    expect(html()).toContain('href="https://boku.ac.at/neu"');
    expect(sichtbar()).toBe(true);
    expect(feld()).toBeNull();

    knopf("Link bearbeiten").click();
    feld().value = "";
    el().querySelector<HTMLButtonElement>(".linkblase__uebernehmen")!.click();
    expect(html()).not.toContain("<a");
    expect(html()).toContain("Plan");
    expect(sichtbar()).toBe(false);
  });

  it("ungültige Adresse bleibt im Feld", () => {
    editor.commands.setTextSelection(9);
    knopf("Link bearbeiten").click();
    feld().value = "javascript:alert(1)";
    enter(feld(), "Enter");
    expect(feld().getAttribute("aria-invalid")).toBe("true");
    expect(html()).toContain('href="https://boku.ac.at/plan"');
  });

  it("Klick außerhalb bricht das Bearbeiten ab, Selektionswechsel nicht", () => {
    editor.commands.setTextSelection(9);
    knopf("Link bearbeiten").click();
    editor.commands.setTextSelection(2);
    expect(feld()).not.toBeNull();
    document.body.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    expect(feld()).toBeNull();
    expect(sichtbar()).toBe(false); // Cursor steht nicht mehr im Link
  });

  it("Entfernen", () => {
    editor.commands.setTextSelection(9);
    knopf("Link entfernen").click();
    expect(html()).toBe("<p>Siehe Plan und mehr</p>");
    expect(sichtbar()).toBe(false);
  });

  it("Link einfügen mit Auswahl: Blase im Bearbeitungsmodus mit https://", () => {
    editor.commands.setTextSelection({ from: 16, to: 20 }); // „mehr“
    blase.einfuegen();
    expect(feld().value).toBe("https://");
    feld().value = "https://example.com";
    enter(feld(), "Enter");
    expect(html()).toContain('<a target="_blank" rel="noopener noreferrer nofollow" href="https://example.com">mehr</a>');
    expect(sichtbar()).toBe(true); // Ansicht des neuen Links
  });

  it("Link einfügen ohne Auswahl fügt die Adresse als Linktext ein; Strg+K ebenso", () => {
    editor.commands.setTextSelection(20);
    enter(editor.view.dom, "k", { ctrlKey: true });
    expect(feld().value).toBe("https://");
    feld().value = "example.com";
    enter(feld(), "Enter");
    expect(html()).toContain('href="https://example.com">https://example.com</a></p>');
  });

  it("Link einfügen im Link bearbeitet diesen Link; Abbrechen ändert nichts", () => {
    editor.commands.setTextSelection(9);
    blase.einfuegen();
    expect(feld().value).toBe("https://boku.ac.at/plan");
    enter(feld(), "Escape");
    expect(html()).toBe(INHALT.replace("<a ", '<a target="_blank" rel="noopener noreferrer nofollow" '));
  });

  it("Esc und Tippen schließen, Cursorbewegung zeigt wieder", () => {
    editor.commands.setTextSelection(9);
    enter(editor.view.dom, "Escape");
    expect(sichtbar()).toBe(false);
    editor.commands.setTextSelection(10);
    expect(sichtbar()).toBe(true);
    enter(editor.view.dom, "x");
    expect(sichtbar()).toBe(false);
  });

  it("Maus: zeigt beim Darüberfahren, schließt nach dem Nachlauf, Blase hält sie offen", () => {
    vi.useFakeTimers();
    const a = editor.view.dom.querySelector("a")!;
    a.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    expect(sichtbar()).toBe(true);
    a.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: editor.view.dom }));
    el().dispatchEvent(new MouseEvent("mouseenter"));
    vi.advanceTimersByTime(NACHLAUF_MS + 10);
    expect(sichtbar()).toBe(true);
    el().dispatchEvent(new MouseEvent("mouseleave"));
    vi.advanceTimersByTime(NACHLAUF_MS - 50);
    expect(sichtbar()).toBe(true);
    vi.advanceTimersByTime(60);
    expect(sichtbar()).toBe(false);
  });

  it("Strg+Klick öffnet einen neuen Tab, normaler Klick nicht, javascript: nie", () => {
    const oeffnen = vi.spyOn(window, "open").mockReturnValue(null);
    const a = editor.view.dom.querySelector("a")!;
    a.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    expect(oeffnen).not.toHaveBeenCalled();
    a.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, ctrlKey: true }));
    expect(oeffnen).toHaveBeenCalledWith("https://boku.ac.at/plan", "_blank", "noopener,noreferrer");
    a.setAttribute("href", "javascript:alert(1)");
    a.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, metaKey: true }));
    expect(oeffnen).toHaveBeenCalledTimes(1);
  });

  it("fremde Änderungen vor dem Link: Blase bleibt beim Link, verschwindet mit ihm", () => {
    editor.commands.setTextSelection(9);
    editor.view.dispatch(editor.state.tr.insertText("Bitte ", 1)); // wie eine fremde Änderung
    expect(editor.state.selection.from).toBe(15);
    expect(sichtbar()).toBe(true);
    const link = linkBereich(editor.state.doc, 15, editor.schema.marks.link)!;
    expect(link).toEqual({ from: 13, to: 17, href: "https://boku.ac.at/plan" });
    editor.commands.setTextSelection(link);
    editor.commands.unsetLink();
    expect(sichtbar()).toBe(false);
  });
});

describe("Dokument wird komplett ersetzt (gemeinsames Bearbeiten)", () => {
  afterEach(() => editor.destroy());

  it("Auswahl bleibt erhalten, wenn Yjs das Dokument beim Verbinden gleich ersetzt", () => {
    starten("<p>Siehe Plan und mehr</p>");
    editor.commands.setTextSelection({ from: 7, to: 11 }); // „Plan“
    blase.einfuegen();
    editor.commands.setContent("<p>Siehe Plan und mehr</p>"); // ein Schritt über das ganze Dokument
    feld().value = "https://boku.ac.at/plan";
    enter(feld(), "Enter");
    expect(html()).toBe('<p>Siehe <a target="_blank" rel="noopener noreferrer nofollow" href="https://boku.ac.at/plan">Plan</a> und mehr</p>');
  });

  it("fremder Text davor verschiebt die Auswahl mit", () => {
    starten("<p>Siehe Plan und mehr</p>");
    editor.commands.setTextSelection({ from: 7, to: 11 });
    blase.einfuegen();
    editor.commands.setContent("<p>Bitte Siehe Plan und mehr</p>");
    feld().value = "https://boku.ac.at/plan";
    enter(feld(), "Enter");
    expect(editor.view.dom.querySelector("a")!.textContent).toBe("Plan");
  });
});

describe("schreibgeschützter Editor", () => {
  it("zeigt keine Blase", () => {
    starten(INHALT, false);
    editor.commands.setTextSelection(9);
    editor.view.dom.querySelector("a")!.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    blase.einfuegen();
    expect(sichtbar()).toBe(false);
    editor.destroy();
  });
});
