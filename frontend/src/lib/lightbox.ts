/**
 * Bild-Anhänge im Overlay (Lightbox) statt in einem neuen Tab: Blättern zwischen den Bildern derselben
 * Liste, Zoom und Download.
 *
 * Kacheln mit data-lightbox (templates/teile/anhaenge.html, nur PNG, JPEG, GIF, WEBP) tragen Adresse
 * und Dateiname. Die Links bleiben gewöhnliche Links mit target="_blank": Ohne JavaScript und bei
 * Strg-/Cmd-/Shift-/Alt- oder Mittelklick öffnet weiter ein neuer Tab, nur der normale Linksklick
 * öffnet das Overlay. Eingehängt per Event-Delegation am document, daher auch nach HTMX-Austausch.
 *
 * Bedienung: Pfeile links/rechts (Knöpfe, Tasten, Wischen), Zoom per Doppelklick/Doppeltipp, Mausrad,
 * Zwei-Finger-Geste und Knöpfe bzw. Tasten + / - / 0, Verschieben per Ziehen im gezoomten Zustand.
 * Esc, Schließen-Knopf oder Klick neben das Bild schließen; der Fokus kehrt zum angeklickten Link zurück.
 */
import { t } from "./texte";

export interface Bild {
  adresse: string;
  name: string;
}

const MIN_ZOOM = 1;
const MAX_ZOOM = 8;
const SCHRITT = 1.5;
const WISCHEN_PX = 50;
const DOPPELTIPP_MS = 300;

const SYMBOLE = {
  zurueck: '<path d="M15 18l-6-6 6-6"/>',
  weiter: '<path d="M9 18l6-6-6-6"/>',
  plus: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M8 11h6M11 8v6"/>',
  minus: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M8 11h6"/>',
  einpassen: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  herunterladen: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  neuer_tab: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  schliessen: '<path d="M6 6l12 12M18 6L6 18"/>',
};

function symbol(name: keyof typeof SYMBOLE): string {
  return `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${SYMBOLE[name]}</svg>`;
}

/** Bilder einer Anhangliste in der Reihenfolge der Kacheln. */
export function bilderVon(liste: ParentNode): { kacheln: HTMLElement[]; bilder: Bild[] } {
  const kacheln = Array.from(liste.querySelectorAll<HTMLElement>("[data-lightbox]"));
  return { kacheln, bilder: kacheln.map((k) => ({ adresse: k.dataset.adresse ?? "", name: k.dataset.name ?? "" })) };
}

/** Nur der normale Linksklick ohne Zusatztaste öffnet das Overlay. */
export function normalerKlick(e: MouseEvent): boolean {
  return e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
}

function begrenzt(wert: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, wert));
}

export class Lightbox {
  readonly dialog: HTMLDialogElement;
  index: number;
  zoom = 1;
  x = 0;
  y = 0;
  private readonly bild: HTMLImageElement;
  private readonly buehne: HTMLElement;
  private readonly zeiger = new Map<number, { x: number; y: number }>();
  private geste: { abstand: number; zoom: number; mitteX: number; mitteY: number; x: number; y: number } | null = null;
  private start: { x: number; y: number; px: number; py: number } | null = null;
  private bewegt = false;
  private letzterTipp = { zeit: 0, x: 0, y: 0 };
  private letzterZeiger = "";

  constructor(
    private readonly bilder: Bild[],
    start: number,
    private readonly ausloeser: HTMLElement | null = null,
  ) {
    this.index = begrenzt(start, 0, bilder.length - 1);
    const dialog = document.createElement("dialog");
    dialog.className = "lightbox";
    dialog.setAttribute("aria-labelledby", "lightbox-titel");
    const mehrere = bilder.length > 1;
    dialog.innerHTML = `
      <div class="lightbox__kopf">
        <div class="lightbox__titel"><span id="lightbox-titel" class="lightbox__name"></span><span class="lightbox__position"${mehrere ? "" : " hidden"}></span></div>
        <div class="lightbox__aktionen">
          <button type="button" class="lightbox__knopf" data-lb="verkleinern">${symbol("minus")}</button>
          <button type="button" class="lightbox__knopf" data-lb="einpassen">${symbol("einpassen")}</button>
          <button type="button" class="lightbox__knopf" data-lb="vergroessern">${symbol("plus")}</button>
          <a class="lightbox__knopf" data-lb="herunterladen" download>${symbol("herunterladen")}</a>
          <a class="lightbox__knopf" data-lb="neuer_tab" target="_blank" rel="noopener">${symbol("neuer_tab")}</a>
          <button type="button" class="lightbox__knopf" data-lb="schliessen">${symbol("schliessen")}</button>
        </div>
      </div>
      <div class="lightbox__buehne">
        <img class="lightbox__bild" alt="" draggable="false">
        <button type="button" class="lightbox__knopf lightbox__pfeil lightbox__pfeil--zurueck" data-lb="zurueck"${mehrere ? "" : " hidden"}>${symbol("zurueck")}</button>
        <button type="button" class="lightbox__knopf lightbox__pfeil lightbox__pfeil--weiter" data-lb="weiter"${mehrere ? "" : " hidden"}>${symbol("weiter")}</button>
      </div>`;
    const beschriftungen: Record<string, string> = {
      verkleinern: t("lightbox_verkleinern"),
      einpassen: t("lightbox_einpassen"),
      vergroessern: t("lightbox_vergroessern"),
      herunterladen: t("lightbox_herunterladen"),
      neuer_tab: t("lightbox_neuer_tab"),
      schliessen: t("schliessen"),
      zurueck: t("lightbox_zurueck"),
      weiter: t("lightbox_weiter"),
    };
    dialog.querySelectorAll<HTMLElement>("[data-lb]").forEach((el) => {
      const text = beschriftungen[el.dataset.lb!];
      el.setAttribute("aria-label", text);
      el.title = text;
    });
    this.dialog = dialog;
    this.bild = dialog.querySelector(".lightbox__bild")!;
    this.buehne = dialog.querySelector(".lightbox__buehne")!;
    this.verbinden();
    document.body.append(dialog);
    this.zeigen();
    dialog.showModal();
    dialog.querySelector<HTMLElement>('[data-lb="schliessen"]')!.focus();
  }

  private knopf<T extends HTMLElement = HTMLElement>(name: string): T {
    return this.dialog.querySelector<T>(`[data-lb="${name}"]`)!;
  }

  private verbinden() {
    const d = this.dialog;
    d.addEventListener("cancel", (e) => {
      e.preventDefault();
      this.schliessen();
    });
    d.addEventListener("click", (e) => {
      const ziel = e.target as HTMLElement;
      const aktion = ziel.closest<HTMLElement>("[data-lb]")?.dataset.lb;
      if (aktion === "schliessen") this.schliessen();
      else if (aktion === "zurueck") this.blaettern(-1);
      else if (aktion === "weiter") this.blaettern(1);
      else if (aktion === "vergroessern") this.zoomen(this.zoom * SCHRITT);
      else if (aktion === "verkleinern") this.zoomen(this.zoom / SCHRITT);
      else if (aktion === "einpassen") this.einpassen();
      else if (!aktion && (ziel === d || ziel === this.buehne) && !this.bewegt) this.schliessen();
      this.bewegt = false;
    });
    d.addEventListener("keydown", (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const tasten: Record<string, () => void> = {
        ArrowLeft: () => this.blaettern(-1),
        ArrowRight: () => this.blaettern(1),
        "+": () => this.zoomen(this.zoom * SCHRITT),
        "=": () => this.zoomen(this.zoom * SCHRITT),
        "-": () => this.zoomen(this.zoom / SCHRITT),
        "0": () => this.einpassen(),
      };
      const aktion = tasten[e.key];
      aktion?.();
      const behandelt = Boolean(aktion);
      if (behandelt) {
        e.preventDefault();
        e.stopPropagation();
      }
    });
    this.bild.addEventListener("dblclick", (e) => {
      if (this.letzterZeiger === "touch") return; // Doppeltipp erkennt pointerup selbst
      this.umschalten(e.clientX, e.clientY);
    });
    this.buehne.addEventListener("wheel", (e) => {
      e.preventDefault();
      this.zoomen(this.zoom * Math.exp(-e.deltaY * 0.002), e.clientX, e.clientY);
    }, { passive: false });
    this.buehne.addEventListener("pointerdown", (e) => this.zeigerRunter(e));
    this.buehne.addEventListener("pointermove", (e) => this.zeigerBewegt(e));
    this.buehne.addEventListener("pointerup", (e) => this.zeigerHoch(e));
    this.buehne.addEventListener("pointercancel", (e) => this.zeigerHoch(e, true));
    this.bild.addEventListener("load", () => this.anwenden());
  }

  get anzahl(): number {
    return this.bilder.length;
  }

  private zeigen() {
    const b = this.bilder[this.index];
    this.bild.src = b.adresse;
    this.bild.alt = b.name;
    this.dialog.querySelector(".lightbox__name")!.textContent = b.name;
    this.dialog.querySelector(".lightbox__position")!.textContent = t("lightbox_position", { i: this.index + 1, n: this.anzahl });
    const download = this.knopf<HTMLAnchorElement>("herunterladen");
    download.href = b.adresse;
    download.setAttribute("download", b.name);
    this.knopf<HTMLAnchorElement>("neuer_tab").href = b.adresse;
    this.knopf<HTMLButtonElement>("zurueck").disabled = this.index === 0;
    this.knopf<HTMLButtonElement>("weiter").disabled = this.index === this.anzahl - 1;
    this.einpassen();
    // Nachbarbilder vorladen, damit das Blättern ohne Wartezeit geht
    for (const i of [this.index - 1, this.index + 1]) {
      if (i >= 0 && i < this.anzahl) new Image().src = this.bilder[i].adresse;
    }
  }

  /** Ein Bild weiter (1) oder zurück (-1); an den Enden bleibt es stehen. */
  blaettern(richtung: 1 | -1) {
    const neu = this.index + richtung;
    if (neu < 0 || neu >= this.anzahl) return;
    const fokus = document.activeElement as HTMLElement | null;
    this.index = neu;
    this.zeigen();
    // Fokus nicht auf einem eben deaktivierten Pfeil stehen lassen
    if (fokus instanceof HTMLButtonElement && fokus.disabled) this.knopf(richtung > 0 ? "zurueck" : "weiter").focus();
  }

  einpassen() {
    this.zoom = 1;
    this.x = 0;
    this.y = 0;
    this.anwenden();
  }

  /** Zoom auf ``neu``; mit Bildschirmpunkt bleibt dieser Punkt des Bildes, wo er ist. */
  zoomen(neu: number, punktX?: number, punktY?: number) {
    const alt = this.zoom;
    neu = begrenzt(neu, MIN_ZOOM, MAX_ZOOM);
    if (neu === MIN_ZOOM) return this.einpassen();
    const r = this.bild.getBoundingClientRect();
    // Mittelpunkt des Bildes ohne Verschiebung und Zoom
    const mx = r.left + r.width / 2 - this.x;
    const my = r.top + r.height / 2 - this.y;
    const sx = (punktX ?? mx) - mx;
    const sy = (punktY ?? my) - my;
    this.x = sx - (sx - this.x) * (neu / alt);
    this.y = sy - (sy - this.y) * (neu / alt);
    this.zoom = neu;
    this.anwenden();
  }

  /** Doppelklick/Doppeltipp: eingepasst ↔ Originalgröße (mindestens 2x). */
  private umschalten(punktX?: number, punktY?: number) {
    if (this.zoom > 1) return this.einpassen();
    const breite = this.bild.clientWidth;
    const original = breite > 0 ? this.bild.naturalWidth / breite : 0;
    this.zoomen(original > 1.1 ? original : 2, punktX, punktY);
  }

  private anwenden() {
    // Nicht weiter verschieben, als das vergrößerte Bild über den eingepassten Rahmen hinausragt
    const randX = (this.bild.clientWidth * (this.zoom - 1)) / 2;
    const randY = (this.bild.clientHeight * (this.zoom - 1)) / 2;
    this.x = begrenzt(this.x, -randX, randX);
    this.y = begrenzt(this.y, -randY, randY);
    this.bild.style.transform = this.zoom === 1 ? "" : `translate(${this.x}px, ${this.y}px) scale(${this.zoom})`;
    this.dialog.classList.toggle("lightbox--gezoomt", this.zoom > 1);
  }

  private zeigerRunter(e: PointerEvent) {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    if ((e.target as HTMLElement).closest("[data-lb]")) return;
    this.letzterZeiger = e.pointerType;
    this.zeiger.set(e.pointerId, { x: e.clientX, y: e.clientY });
    this.bewegt = false;
    if (this.zeiger.size === 2) {
      const [a, b] = [...this.zeiger.values()];
      this.geste = {
        abstand: Math.hypot(a.x - b.x, a.y - b.y) || 1, zoom: this.zoom,
        mitteX: (a.x + b.x) / 2, mitteY: (a.y + b.y) / 2, x: this.x, y: this.y,
      };
      this.start = null;
    } else if (this.zeiger.size === 1) {
      this.start = { x: e.clientX, y: e.clientY, px: this.x, py: this.y };
    }
  }

  private zeigerBewegt(e: PointerEvent) {
    if (!this.zeiger.has(e.pointerId)) return;
    this.zeiger.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (this.geste && this.zeiger.size === 2) {
      const [a, b] = [...this.zeiger.values()];
      const abstand = Math.hypot(a.x - b.x, a.y - b.y);
      this.bewegt = true;
      this.zoomen(this.geste.zoom * (abstand / this.geste.abstand), this.geste.mitteX, this.geste.mitteY);
      return;
    }
    if (!this.start) return;
    const dx = e.clientX - this.start.x;
    const dy = e.clientY - this.start.y;
    if (Math.abs(dx) > 4 || Math.abs(dy) > 4) this.bewegt = true;
    if (this.zoom > 1) {
      this.dialog.classList.add("lightbox--zieht");
      this.x = this.start.px + dx;
      this.y = this.start.py + dy;
      this.anwenden();
    }
  }

  private zeigerHoch(e: PointerEvent, abgebrochen = false) {
    if (!this.zeiger.has(e.pointerId)) return;
    this.zeiger.delete(e.pointerId);
    this.dialog.classList.remove("lightbox--zieht");
    if (this.zeiger.size > 0) {
      // Von zwei Fingern auf einen: dort weiter verschieben
      this.geste = null;
      const [rest] = [...this.zeiger.values()];
      this.start = { x: rest.x, y: rest.y, px: this.x, py: this.y };
      return;
    }
    const start = this.start;
    this.geste = null;
    this.start = null;
    if (abgebrochen || !start) return;
    const dx = e.clientX - start.x;
    const dy = e.clientY - start.y;
    // Wischen (nur eingepasst): nach links = nächstes Bild
    if (this.zoom === 1 && Math.abs(dx) > WISCHEN_PX && Math.abs(dx) > Math.abs(dy) * 1.5) {
      this.blaettern(dx < 0 ? 1 : -1);
      return;
    }
    if (e.pointerType === "touch" && !this.bewegt && e.target === this.bild) {
      const jetzt = e.timeStamp || Date.now();
      const t0 = this.letzterTipp;
      if (jetzt - t0.zeit < DOPPELTIPP_MS && Math.hypot(e.clientX - t0.x, e.clientY - t0.y) < 30) {
        this.letzterTipp = { zeit: 0, x: 0, y: 0 };
        this.umschalten(e.clientX, e.clientY);
      } else {
        this.letzterTipp = { zeit: jetzt, x: e.clientX, y: e.clientY };
      }
    }
  }

  schliessen() {
    if (!this.dialog.isConnected) return;
    this.dialog.close();
    this.dialog.remove();
    if (this.ausloeser?.isConnected) this.ausloeser.focus({ preventScroll: true });
  }
}

/** Overlay für die Kachel, in der ``link`` liegt; ``null``, wenn sie kein Bild ist. */
export function oeffnenFuer(link: HTMLElement): Lightbox | null {
  const kachel = link.closest<HTMLElement>("[data-lightbox]");
  if (!kachel) return null;
  const { kacheln, bilder } = bilderVon(kachel.closest(".anhaenge") ?? kachel.parentElement ?? document);
  return new Lightbox(bilder, Math.max(0, kacheln.indexOf(kachel)), link);
}

export function initLightbox() {
  document.addEventListener("click", (event) => {
    if (event.defaultPrevented || !normalerKlick(event)) return;
    const link = (event.target as HTMLElement).closest?.<HTMLAnchorElement>("[data-lightbox] a[href]");
    if (!link) return;
    event.preventDefault();
    oeffnenFuer(link);
  });
}
