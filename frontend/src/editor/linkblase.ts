/**
 * Link-Blase im bearbeitbaren Editor: Ein Klick in einen Link setzt dort nur den Cursor. Steht der
 * Cursor in einem Link oder ist die Maus darüber, erscheint darunter eine kleine Blase mit der
 * Adresse, „Öffnen“ (neuer Tab), „Bearbeiten“ und „Entfernen“. „Link einfügen“ in der Leiste und
 * Strg/⌘+K öffnen dieselbe Blase gleich im Bearbeitungsmodus. Strg/⌘+Klick öffnet einen Link direkt.
 *
 * Die Blase ist reines DOM im Halter (.editor) neben der Fläche, also nie Teil von HTML, Markdown
 * oder Yjs-Dokument. Geöffnet werden nur http:, https: und mailto: (wie die Server-Bereinigung in
 * notizen/markdown.py), alles andere zeigt nur Adresse, Bearbeiten und Entfernen.
 */
import { getMarkRange, type Editor } from "@tiptap/core";
import type { MarkType, Node as PMNode } from "@tiptap/pm/model";
import type { Transaction } from "@tiptap/pm/state";
import { ReplaceStep } from "@tiptap/pm/transform";
import { t } from "../lib/texte";
import { SYMBOLE } from "./symbole";

/**
 * Position über eine Transaktion abbilden. Das gemeinsame Bearbeiten (Yjs) ersetzt bei jeder fremden
 * Änderung und beim ersten Verbinden das ganze Dokument in einem Schritt; über das normale Mapping
 * fiele jede Position dann an den Anfang oder das Ende. Bei so einem Komplett-Austausch zählt deshalb
 * nur der Teil, der sich wirklich unterscheidet (wie ein Diff der beiden Fassungen).
 */
export function positionAbbilden(tr: Transaction): (pos: number, assoc: -1 | 1) => number {
  const schritt = tr.steps.length === 1 ? tr.steps[0] : null;
  const ganz = schritt instanceof ReplaceStep && schritt.from === 0 && schritt.to === tr.before.content.size;
  if (!ganz) return (pos, assoc) => tr.mapping.map(pos, assoc);
  return (pos, assoc) => diffAbbilden(tr.before, tr.doc, pos, assoc);
}

/** Position aus ``vorher`` in ``nachher`` übertragen: vor der ersten und nach der letzten Abweichung exakt. */
export function diffAbbilden(vorher: PMNode, nachher: PMNode, pos: number, assoc: -1 | 1): number {
  const start = vorher.content.findDiffStart(nachher.content);
  if (start === null) return pos; // inhaltlich gleich
  if (pos <= start) return pos;
  const ende = vorher.content.findDiffEnd(nachher.content);
  if (!ende) return start;
  // Überlappen sich Anfang und Ende der Abweichung (wiederholte Zeichen), das Ende nach hinten schieben
  const endeA = Math.max(ende.a, start);
  const endeB = ende.b + (endeA - ende.a);
  if (pos >= endeA) return pos + (endeB - endeA);
  return assoc < 0 ? start : endeB;
}

// So lange bleibt die Blase nach dem Verlassen des Links, damit man die Maus hineinbewegen kann
export const NACHLAUF_MS = 250;
const SCHEMAS = new Set(["http:", "https:", "mailto:"]);

/** Darf der Link geöffnet werden? Nur http, https und mailto; relative Adressen gelten für die Seite selbst. */
export function oeffnenErlaubt(href: string | null | undefined, basis = globalThis.location?.href ?? "http://localhost/"): boolean {
  if (!href) return false;
  // Wie der Browser: Steuerzeichen und Leerraum zählen nicht („java\tscript:“)
  const bereinigt = href.replace(/[\u0000- \u007f]/g, "");
  try {
    return SCHEMAS.has(new URL(bereinigt, basis).protocol);
  } catch {
    return false;
  }
}

/** Adresse für die Anzeige: ohne http(s):// und ohne abschließenden Schrägstrich. */
export function adresseKurz(href: string): string {
  return href.replace(/^https?:\/\//i, "").replace(/^([^/?#]+)\/$/, "$1");
}

/**
 * Eingabe im Feld zur Adresse: leer (oder nur „https://“) heißt entfernen. Ohne Schema wird eine
 * E-Mail-Adresse zu mailto:, alles andere (außer relativen Adressen) bekommt https:// davor.
 */
export function adresseErgaenzen(eingabe: string): string {
  const a = eingabe.trim();
  if (!a || /^https?:\/*$/i.test(a)) return "";
  if (/^[a-z][a-z\d+.-]*:/i.test(a) || /^[/#?]/.test(a)) return a;
  if (/^[^\s@/:]+@[^\s@/:]+\.[^\s@/:]+$/.test(a)) return `mailto:${a}`;
  return `https://${a}`;
}

/** Linke Kante der Blase, so begrenzt, dass sie im Halter bleibt (rechter Rand vor linkem). */
export function blasenLinks(ziel: number, breite: number, platz: number, rand = 4): number {
  return Math.max(rand, Math.min(ziel, platz - breite - rand));
}

export interface LinkBereich {
  from: number;
  to: number;
  href: string;
}

/** Der Link an dieser Position (auch direkt davor oder dahinter) mit Bereich und Adresse. */
export function linkBereich(doc: PMNode, pos: number, typ: MarkType): LinkBereich | null {
  if (pos < 0 || pos > doc.content.size) return null;
  const bereich = getMarkRange(doc.resolve(pos), typ);
  if (!bereich) return null;
  const href = doc.nodeAt(bereich.from)?.marks.find((m) => m.type === typ)?.attrs.href;
  return typeof href === "string" ? { ...bereich, href } : null;
}

/** Der Link, in dem die Auswahl liegt (ganz darin, nicht darüber hinaus). */
export function linkDerAuswahl(doc: PMNode, from: number, to: number, typ: MarkType): LinkBereich | null {
  const link = linkBereich(doc, from, typ);
  return link && to <= link.to ? link : null;
}

type Modus = "zu" | "ansicht" | "bearbeiten";

export function linkBlase(editor: Editor, halter: HTMLElement) {
  const view = editor.view;
  const typ = editor.schema.marks.link;
  const blase = document.createElement("div");
  blase.className = "linkblase";
  blase.hidden = true;
  halter.append(blase);

  let modus: Modus = "zu";
  let bereich: { from: number; to: number } | null = null; // gezeigter Link, beim Einfügen die Auswahl
  let href = "";
  let neu = false; // Einfügen ohne vorhandenen Link
  let mausPos: number | null = null; // Position im Link unter der Maus
  let mausDa = false; // Maus über einem Link oder der Blase
  let nachlauf: number | undefined;
  // Cursor-Link nicht zeigen: Editor ohne Fokus, nach Tippen oder Esc (bis sich der Cursor bewegt)
  let ruhe = !view.hasFocus();

  function aktuellerLink(): LinkBereich | null {
    const doc = editor.state.doc;
    const unterMaus = mausPos === null ? null : linkBereich(doc, mausPos, typ);
    if (unterMaus) return unterMaus;
    if (ruhe) return null;
    const { from, to } = editor.state.selection;
    return linkDerAuswahl(doc, from, to, typ);
  }

  function aktualisieren() {
    if (modus === "bearbeiten") return position();
    const link = editor.isEditable && halter.isConnected ? aktuellerLink() : null;
    if (!link) return schliessen();
    bereich = link;
    // Gleicher Link: nur neu ausrichten, sonst ginge der Fokus in der Blase verloren
    if (modus === "ansicht" && link.href === href) return position();
    href = link.href;
    ansicht();
  }

  function knopf(klasse: string, inhalt: string, titel: string, aktion: () => void) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = klasse;
    b.innerHTML = inhalt;
    b.title = titel;
    b.setAttribute("aria-label", titel);
    b.addEventListener("click", aktion);
    return b;
  }

  function ansicht() {
    beenden();
    modus = "ansicht";
    neu = false;
    blase.classList.remove("linkblase--bearbeiten");
    const adresse = document.createElement("span");
    adresse.className = "linkblase__adresse";
    adresse.textContent = adresseKurz(href);
    adresse.title = href;
    const teile: HTMLElement[] = [adresse];
    if (oeffnenErlaubt(href)) {
      const a = document.createElement("a");
      a.className = "linkblase__oeffnen";
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.title = t("link_oeffnen_titel");
      a.innerHTML = `${SYMBOLE.oeffnen}<span>${t("link_oeffnen")}</span>`;
      teile.push(a);
    }
    const trenner = document.createElement("span");
    trenner.className = "linkblase__trenner";
    teile.push(
      trenner,
      knopf("linkblase__knopf", SYMBOLE.stift, t("link_bearbeiten"), () => bearbeiten(href)),
      knopf("linkblase__knopf", SYMBOLE.kette_weg, t("link_entfernen"), entfernen),
    );
    blase.replaceChildren(...teile);
    zeigen();
  }

  function bearbeiten(wert: string) {
    modus = "bearbeiten";
    blase.classList.add("linkblase--bearbeiten");
    const feld = document.createElement("input");
    feld.type = "text";
    feld.className = "linkblase__feld";
    feld.inputMode = "url";
    feld.autocomplete = "off";
    feld.spellcheck = false;
    feld.value = wert;
    feld.setAttribute("aria-label", t("link_adresse"));
    feld.addEventListener("input", () => feld.removeAttribute("aria-invalid"));
    // Kein <form>: der Editor steht oft selbst in einem Formular, Enter darf das nicht absenden
    feld.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || e.isComposing) return;
      e.preventDefault();
      uebernehmen(feld);
    });
    const ok = document.createElement("button");
    ok.type = "button";
    ok.className = "linkblase__uebernehmen";
    ok.textContent = t("uebernehmen");
    ok.addEventListener("click", () => uebernehmen(feld));
    blase.replaceChildren(feld, ok);
    zeigen();
    feld.focus({ preventScroll: true });
    feld.select();
    document.addEventListener("mousedown", draussen, true);
  }

  /** Bearbeiten verlassen (Zuhörer aufräumen). */
  function beenden() {
    document.removeEventListener("mousedown", draussen, true);
  }

  function draussen(e: MouseEvent) {
    if (!blase.contains(e.target as Node)) abbrechen(false);
  }

  function abbrechen(fokus: boolean) {
    beenden();
    modus = "zu";
    if (!mausDa) mausPos = null;
    if (fokus) {
      ruhe = false;
      view.focus();
    }
    aktualisieren();
  }

  function uebernehmen(feld: HTMLInputElement) {
    const b = bereich;
    if (!b) return abbrechen(true);
    const ziel = adresseErgaenzen(feld.value);
    const kette = () => editor.chain().setTextSelection(b);
    let geht: boolean;
    if (!ziel) {
      geht = true;
      if (!neu) kette().unsetLink().run();
    } else if (!editor.can().setLink({ href: ziel })) {
      geht = false; // z. B. javascript:
    } else if (neu && b.from === b.to) {
      // Ohne Auswahl: die Adresse selbst wird zum Linktext
      geht = editor.chain()
        .insertContentAt(b.from, { type: "text", text: ziel, marks: [{ type: "link", attrs: { href: ziel } }] })
        .run();
    } else {
      geht = kette().setLink({ href: ziel }).run();
    }
    if (!geht) {
      feld.setAttribute("aria-invalid", "true");
      feld.focus();
      return;
    }
    abbrechen(true); // zurück zur Ansicht (der Cursor steht jetzt im Link) oder zu
  }

  function entfernen() {
    if (!bereich) return;
    editor.chain().setTextSelection(bereich).unsetLink().run();
    ruhe = false;
    view.focus();
  }

  /** Esc oder Tippen: Blase zu, bis sich Cursor oder Maus wieder bewegen. */
  function verbergen() {
    ruhe = true;
    mausPos = null;
    schliessen();
  }

  function schliessen() {
    window.clearTimeout(nachlauf);
    beenden();
    const hatteFokus = blase.contains(document.activeElement);
    modus = "zu";
    bereich = null;
    href = "";
    neu = false;
    blase.hidden = true;
    blase.replaceChildren();
    if (hatteFokus) view.focus();
  }

  function zeigen() {
    blase.hidden = false;
    position();
  }

  /** Element des Links (beim Einfügen ohne Link keins). */
  function linkElement(): HTMLAnchorElement | null {
    if (!bereich || neu) return null;
    try {
      const { node, offset } = view.domAtPos(Math.max(bereich.from, bereich.to - 1), 1);
      const el = node.nodeType === Node.TEXT_NODE ? node.parentElement : ((node.childNodes[offset] ?? node) as Element);
      const a = el?.closest?.("a");
      return a && view.dom.contains(a) ? a : null;
    } catch {
      return null;
    }
  }

  /** Unter dem Ende des Links (letztes Rechteck) bzw. unter der Auswahl. */
  function anker(): { left: number; bottom: number } | null {
    if (!bereich) return null;
    const rechtecke = linkElement()?.getClientRects();
    if (rechtecke?.length) return rechtecke[rechtecke.length - 1];
    try {
      const anfang = view.coordsAtPos(bereich.from, 1);
      const ende = view.coordsAtPos(bereich.to, -1);
      const eineZeile = Math.abs(anfang.bottom - ende.bottom) < 2;
      return { left: eineZeile ? anfang.left : ende.left, bottom: ende.bottom };
    } catch {
      return null; // ohne Layout (Tests)
    }
  }

  function position() {
    if (blase.hidden) return;
    const a = anker();
    if (!a) return;
    const h = halter.getBoundingClientRect();
    blase.style.top = `${a.bottom - h.top - halter.clientTop + 6}px`;
    blase.style.left = `${blasenLinks(a.left - h.left - halter.clientLeft, blase.offsetWidth, halter.clientWidth)}px`;
  }

  function einfuegen() {
    if (!editor.isEditable) return;
    // Eine eben per Tastatur geänderte Auswahl (Umschalt+Pfeil, gleich danach Strg+K) steht schon im
    // Browser, ProseMirror übernimmt sie aber erst beim nächsten selectionchange: jetzt abgleichen
    (view as unknown as { domObserver?: { flush?: () => void } }).domObserver?.flush?.();
    const { from, to } = editor.state.selection;
    window.clearTimeout(nachlauf);
    mausPos = null;
    const link = linkDerAuswahl(editor.state.doc, from, to, typ);
    neu = !link;
    bereich = link ?? { from, to };
    href = link?.href ?? "";
    bearbeiten(link?.href ?? "https://");
  }

  // Maus: zeigen beim Darüberfahren, mit Nachlauf schließen
  const loslassen = () => {
    mausDa = false;
    window.clearTimeout(nachlauf);
    nachlauf = window.setTimeout(() => {
      if (mausDa || modus === "bearbeiten") return;
      mausPos = null;
      aktualisieren();
    }, NACHLAUF_MS);
  };
  view.dom.addEventListener("mouseover", (e) => {
    const a = (e.target as Element).closest?.("a");
    if (!a || !view.dom.contains(a)) return;
    mausDa = true;
    window.clearTimeout(nachlauf);
    if (modus === "bearbeiten") return;
    try {
      mausPos = view.posAtDOM(a, 0);
    } catch {
      return;
    }
    aktualisieren();
  });
  view.dom.addEventListener("mouseout", (e) => {
    const von = (e.target as Element).closest?.("a");
    const nach = (e.relatedTarget as Element | null)?.closest?.("a");
    if (von && von !== nach) loslassen();
  });
  blase.addEventListener("mouseenter", () => {
    mausDa = true;
    window.clearTimeout(nachlauf);
  });
  blase.addEventListener("mouseleave", loslassen);
  // Klicks in der Blase lassen den Fokus im Editor (außer im Eingabefeld)
  blase.addEventListener("mousedown", (e) => {
    if (!(e.target as Element).closest("input")) e.preventDefault();
  });

  // Tastatur im Editor: Strg/⌘+K, Esc, Tippen
  view.dom.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
      e.preventDefault();
      einfuegen();
    } else if (e.key === "Escape") {
      if (modus === "zu") return;
      e.preventDefault();
      e.stopPropagation();
      verbergen();
    } else if ((e.key.length === 1 && !e.ctrlKey && !e.metaKey) || ["Backspace", "Delete", "Enter"].includes(e.key)) {
      verbergen();
    }
  });
  blase.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    e.preventDefault();
    e.stopPropagation();
    if (modus === "bearbeiten") return abbrechen(true);
    verbergen();
    view.focus();
  });

  // Strg/⌘+Klick öffnet den Link in einem neuen Tab, ein normaler Klick setzt nur den Cursor
  view.dom.addEventListener("click", (e) => {
    if (!(e.ctrlKey || e.metaKey) || !editor.isEditable) return;
    const ziel = (e.target as Element).closest?.("a")?.getAttribute("href");
    if (!ziel || !oeffnenErlaubt(ziel)) return;
    e.preventDefault();
    window.open(ziel, "_blank", "noopener,noreferrer");
  });

  // Fokus: Tab vom Editor in die Blase lässt sie offen, Fokus ganz weg schließt die Cursor-Blase
  editor.on("focus", () => {
    ruhe = false;
    aktualisieren();
  });
  editor.on("blur", ({ event }) => {
    if (blase.contains(event.relatedTarget as Node | null)) return;
    if (modus !== "bearbeiten") ruhe = true;
    aktualisieren();
  });
  blase.addEventListener("focusout", (e) => {
    const nach = e.relatedTarget as Node | null;
    if (blase.contains(nach) || view.dom.contains(nach)) return;
    if (modus === "bearbeiten") {
      if (nach) abbrechen(false);
      return;
    }
    // Ohne Ziel (Klick ins Leere oder ein Knopf verschwindet): erst danach entscheiden
    queueMicrotask(() => {
      if (modus === "ansicht" && !blase.contains(document.activeElement) && !view.hasFocus()) verbergen();
    });
  });

  editor.on("transaction", ({ transaction: tr }) => {
    if (tr.docChanged) {
      // Fremde Änderungen (gemeinsames Bearbeiten) verschieben den Link
      const abbilden = positionAbbilden(tr);
      if (mausPos !== null) mausPos = abbilden(mausPos, 1);
      if (bereich && modus === "bearbeiten") {
        const from = abbilden(bereich.from, 1);
        bereich = { from, to: Math.max(from, abbilden(bereich.to, -1)) };
      }
    } else if (tr.selectionSet) {
      ruhe = !view.hasFocus() && !blase.contains(document.activeElement);
    }
    aktualisieren();
  });

  // Fenstergröße: Maus-Blase schließen; die Cursor-Blase nur neu ausrichten (Bildschirmtastatur am Handy)
  window.addEventListener("resize", () => {
    if (modus === "ansicht" && mausPos !== null) {
      mausPos = null;
      aktualisieren();
    } else {
      position();
    }
  });
  halter.addEventListener("scroll", position, true);

  return { einfuegen, element: blase };
}
