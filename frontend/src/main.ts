// Gemeinsames Skript aller Seiten: Schriften, Styles, HTMX und kleine Helfer.
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-ext-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-ext-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-sans/latin-ext-600.css";
import "@fontsource/ibm-plex-sans/latin-700.css";
import "@fontsource/ibm-plex-sans/latin-ext-700.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./styles/app.css";

import htmx from "htmx.org";
import { initAbhaken } from "./lib/abhaken";
import { anhangfelderAbgleichen, initAnhangfelder } from "./lib/anhangfeld";
import { initAufgabenBaum } from "./lib/aufgabenbaum";
import { initDatumLeeren } from "./lib/datumleeren";
import { initBestaetigen } from "./lib/dialog";
import { initErwaehnungen, initKommentarAbbrechen } from "./lib/erwaehnungen";
import { initFeiern } from "./lib/feiern";
import { initFreigaben } from "./lib/freigaben";
import { initHtmxFehler } from "./lib/htmxfehler";
import { initInline, mitwachsen, verpassteAenderungenNachholen } from "./lib/inline";
import { initInstallieren } from "./lib/installieren";
import { initLightbox } from "./lib/lightbox";
import { initListeneditor } from "./lib/listeneditor";
import { initNotizbaum } from "./lib/notizbaum";
import { initBereichsauswahl, initPersonenauswahl } from "./lib/personenauswahl";
import { initPersonenwahl } from "./lib/personenwahl";
import { initPush, pushSpalteAbgleichen } from "./lib/push";
import { initReihenfolge } from "./lib/reihenfolge";
import { initSeitennav } from "./lib/seitennav";
import { initSeitenleiste, seitenleisteAbgleichen } from "./lib/seitenleiste";
import { initSofort } from "./lib/sofort";
import { initSitzungsfrist } from "./lib/sitzungsfrist";
import { initSortierbar } from "./lib/sortierbar";
import { initSpaltenbreiten } from "./lib/spaltenbreiten";
import { initSuchvorschlaege } from "./lib/suchvorschlaege";
import { initToasts, toast } from "./lib/toast";
import { initUnteraufgaben } from "./lib/unteraufgaben";
import { initVorschlaege } from "./lib/vorschlaege";
import { kopieren as inZwischenablage } from "./lib/zwischenablage";
import { csrfToken, zurAnmeldung } from "./lib/csrf";
import { t } from "./lib/texte";

declare global {
  interface Window {
    htmx: typeof htmx;
  }
}
window.htmx = htmx;
// Kein eval: die Content-Security-Policy erlaubt nur Skripte aus eigenen Dateien
htmx.config.allowEval = false;
htmx.config.allowScriptTags = false;

document.addEventListener("htmx:configRequest", (event) => {
  (event as CustomEvent).detail.headers["X-CSRFToken"] = csrfToken();
});

// Abgelaufene Sitzung (z. B. Admin nach Inaktivität abgemeldet): Antworten, die auf der Anmeldeseite
// gelandet sind, nicht in die Seite einsetzen, sondern die ganze Seite zur Anmeldung schicken
document.addEventListener("htmx:beforeSwap", (event) => {
  const xhr = (event as CustomEvent).detail.xhr as XMLHttpRequest | undefined;
  if (xhr?.responseURL && new URL(xhr.responseURL).pathname === "/anmelden/") {
    event.preventDefault();
    zurAnmeldung();
  }
});

// htmx setzt den Fokus nach dem Austausch zurück aufs Feld; am Handy öffnet das die Auswahl erneut
document.addEventListener("htmx:beforeSwap", () => {
  const feld = document.activeElement;
  const auswahl = feld instanceof HTMLSelectElement || (feld instanceof HTMLInputElement && feld.type === "date");
  if (auswahl && matchMedia("(pointer: coarse)").matches) feld.blur();
});

function init(wurzel: ParentNode) {
  pushSpalteAbgleichen(wurzel);
  initSortierbar(wurzel);
  initAufgabenBaum(wurzel);
  initErwaehnungen(wurzel);
  initKategorien(wurzel);
  initPersonenauswahl(wurzel);
  initBereichsauswahl(wurzel);
  initPersonenwahl(wurzel);
  initVorschlaege(wurzel);
  mitwachsen(wurzel);
  initSpaltenbreiten(wurzel);
  initReihenfolge(wurzel);
  initFreigaben(wurzel);
  seitenleisteAbgleichen();
  anhangfelderAbgleichen(wurzel);
}

// Kategorie-Schalter schaltet alle Ereignisse darin (Benachrichtigungen per E-Mail bzw. Push, je
// Spalte ``data-kanal``); gespeichert wird die ganze Kategorie in einer Anfrage
// (verwaltung.einstellungen.benachrichtigung_speichern)
function initKategorien(wurzel: ParentNode) {
  wurzel.querySelectorAll<HTMLInputElement>("input[data-kategorie]").forEach((alle) => {
    const kanal = alle.dataset.kanal ? `[data-kanal="${alle.dataset.kanal}"]` : "";
    const kinder = Array.from(
      alle.closest("section, fieldset")?.querySelectorAll<HTMLInputElement>(`input[type="checkbox"]:not([data-kategorie])${kanal}`) ?? [],
    );
    const aktualisieren = () => {
      const an = kinder.filter((k) => k.checked).length;
      alle.checked = an === kinder.length && an > 0;
      alle.indeterminate = an > 0 && an < kinder.length;
    };
    alle.addEventListener("change", () => kinder.forEach((k) => (k.checked = alle.checked)));
    kinder.forEach((k) => k.addEventListener("change", aktualisieren));
    aktualisieren();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initSeitenleiste();
  init(document);
  initAbhaken();
  initAnhangfelder();
  initFeiern();
  initInline();
  initLightbox();
  initListeneditor();
  initSofort();
  initToasts();
  initUnteraufgaben();
  initNotizbaum();
  initSeitennav();
  initSitzungsfrist();
  initSuchvorschlaege();
  initPush();
  initInstallieren(() => kopfmenue(false));
  // htmx hat die Seite schon verarbeitet (sein DOMContentLoaded kommt vor diesem)
  verpassteAenderungenNachholen();
});
htmx.onLoad((element) => init(element as ParentNode));

// Mitteilungszentrale im Kopf: Glocke öffnet das Feld, Klick daneben oder Esc schließt es
function mitteilungenSchliessen() {
  const knopf = document.querySelector<HTMLButtonElement>(".mitteilungen__knopf");
  const feld = document.getElementById("mitteilungen-feld");
  if (!knopf || !feld || feld.hidden) return;
  feld.hidden = true;
  knopf.setAttribute("aria-expanded", "false");
}
document.addEventListener("keydown", (event) => {
  const aufgeklappt = event.key === "Escape" ? document.querySelector<HTMLDetailsElement>("details.aufklappfeld[open]") : null;
  if (aufgeklappt) {
    aufgeklappt.open = false;
    aufgeklappt.querySelector("summary")?.focus();
  }
  if (event.key === "Escape" && !document.getElementById("mitteilungen-feld")?.hidden) {
    mitteilungenSchliessen();
    document.querySelector<HTMLButtonElement>(".mitteilungen__knopf")?.focus();
  }
});

// Menü der Kopfzeile: Name und Bild öffnen „Einstellungen“ und „Abmelden“
function kopfmenue(oeffnen: boolean, fokus = false) {
  const knopf = document.querySelector<HTMLButtonElement>("[data-kopfmenue] .kopf__nutzer");
  const liste = document.getElementById("kopfmenue-liste");
  if (!knopf || !liste) return;
  liste.hidden = !oeffnen;
  knopf.setAttribute("aria-expanded", String(oeffnen));
  if (oeffnen && fokus) liste.querySelector<HTMLElement>('[role="menuitem"]:not([hidden])')?.focus();
  if (!oeffnen && fokus) knopf.focus();
}
document.addEventListener("keydown", (event) => {
  const liste = document.getElementById("kopfmenue-liste");
  if (!liste || liste.hidden) return;
  const eintraege = Array.from(liste.querySelectorAll<HTMLElement>('[role="menuitem"]:not([hidden])'));
  const i = eintraege.indexOf(document.activeElement as HTMLElement);
  if (event.key === "Escape") kopfmenue(false, true);
  else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    const n = eintraege.length;
    eintraege[(i + (event.key === "ArrowDown" ? 1 : n - 1) + n) % n]?.focus();
  }
});

// Mobile Navigation
document.addEventListener("click", (event) => {
  const ziel = event.target as HTMLElement;
  const nutzer = ziel.closest<HTMLButtonElement>("[data-kopfmenue] .kopf__nutzer");
  if (nutzer) {
    kopfmenue(nutzer.getAttribute("aria-expanded") !== "true", event.detail === 0);
    return;
  }
  if (!ziel.closest("[data-kopfmenue]")) kopfmenue(false);
  const glocke = ziel.closest<HTMLButtonElement>(".mitteilungen__knopf");
  if (glocke) {
    const feld = document.getElementById("mitteilungen-feld")!;
    const oeffnen = feld.hidden;
    if (oeffnen) {
      feld.innerHTML = `<div class="leer">${t("laedt")}</div>`;
      htmx.ajax("get", glocke.dataset.url!, { target: feld, swap: "innerHTML" });
    }
    feld.hidden = !oeffnen;
    glocke.setAttribute("aria-expanded", String(oeffnen));
    return;
  }
  if (!ziel.closest("[data-mitteilungen]")) mitteilungenSchliessen();
  // Aufklappfelder (z. B. „Freigegeben für“ am Handy) schließen bei Klick daneben
  document.querySelectorAll<HTMLDetailsElement>("details.aufklappfeld[open]").forEach((d) => {
    if (!d.contains(ziel)) d.open = false;
  });
  const menue = ziel.closest<HTMLButtonElement>("[data-menue]");
  if (menue) {
    const nav = document.getElementById(menue.dataset.menue!);
    const offen = nav?.classList.toggle("offen") ?? false;
    menue.setAttribute("aria-expanded", String(offen));
    return;
  }
  // Text in die Zwischenablage kopieren (z. B. Einladungslink)
  const kopieren = ziel.closest<HTMLElement>("[data-kopieren]");
  if (kopieren) {
    const text = kopieren.dataset.kopieren!;
    void inZwischenablage(text).then((ok) => {
      if (!ok) return;
      const vorher = kopieren.textContent;
      kopieren.textContent = kopieren.dataset.kopiertText ?? t("kopiert");
      setTimeout(() => (kopieren.textContent = vorher), 1500);
    });
  }
  // Link teilen: am Handy das Teilen-Menü des Systems, sonst in die Zwischenablage (Aufgabendetail)
  const teilen = ziel.closest<HTMLElement>("[data-teilen]");
  if (teilen) {
    const url = teilen.dataset.teilen!;
    if (navigator.share && matchMedia("(pointer: coarse)").matches) {
      navigator.share({ url }).catch(() => {});
    } else {
      // Auch ohne Clipboard-API (HTTP, LAN-Adresse); geht gar nichts, steht der Link im Toast (#135)
      void inZwischenablage(url).then((ok) =>
        ok ? toast(teilen.dataset.kopiertText ?? t("kopiert"))
          : toast(t("kopieren_fehlgeschlagen", { link: url }), { art: "fehler" }));
    }
  }
  // Kommentare: Verlaufseinträge ein- und ausblenden (Aufgabendetail, nicht gespeichert)
  const verlauf = ziel.closest<HTMLElement>("[data-verlauf-umschalten]");
  if (verlauf) {
    const an = verlauf.closest(".kommentare")?.classList.toggle("kommentare--verlauf") ?? false;
    verlauf.setAttribute("aria-pressed", String(an));
  }
  // Drucken (z. B. Ersatzcodes der Zwei-Faktor-Anmeldung)
  if (ziel.closest("[data-drucken]")) window.print();
  // Filter hinter einem Knopf (Projektliste)
  const filter = ziel.closest<HTMLElement>("[data-filter-umschalten]");
  if (filter) {
    const offen = document.getElementById(filter.getAttribute("aria-controls")!)?.classList.toggle("offen") ?? false;
    filter.setAttribute("aria-expanded", String(offen));
  }
  // Filter als Overlay (Projektkopf): Klick daneben schließt
  document.querySelectorAll<HTMLElement>("[data-filter-overlay]").forEach((form) => {
    if (!form.contains(ziel)) filterOverlaySchliessen(form, false);
  });
  // Dialoge öffnen/schließen
  const oeffnen = ziel.closest<HTMLElement>("[data-dialog-oeffnen]");
  if (oeffnen) {
    document.querySelector<HTMLDialogElement>(oeffnen.dataset.dialogOeffnen!)?.showModal();
  }
  const schliessen = ziel.closest<HTMLElement>("[data-dialog-schliessen]");
  if (schliessen) {
    schliessen.closest("dialog")?.close();
  }
});

/** Optionen eines Filter-Overlays zuklappen; ``fokus``: zurück auf den Filter-Knopf (Escape). */
function filterOverlaySchliessen(form: HTMLElement, fokus: boolean) {
  const knopf = form.querySelector<HTMLElement>("[data-filter-umschalten]");
  const optionen = knopf && document.getElementById(knopf.getAttribute("aria-controls")!);
  if (!knopf || !optionen?.classList.contains("offen")) return false;
  optionen.classList.remove("offen");
  knopf.setAttribute("aria-expanded", "false");
  if (fokus) knopf.focus();
  return true;
}

// Escape im offenen Overlay schließt nur das Overlay, vor der Seitenleiste (deshalb in der Capture-Phase)
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || event.defaultPrevented) return;
  const form = (event.target as HTMLElement).closest?.<HTMLElement>("[data-filter-overlay]");
  if (form && filterOverlaySchliessen(form, true)) event.preventDefault();
}, true);

initKommentarAbbrechen();

// Fehlgeschlagene HTMX-Anfragen (Server- oder Netzfehler) als Toast, Hintergrundabfragen still (#149)
initHtmxFehler();

// Formulare mit data-nach-erfolg-leeren nach erfolgreichem HTMX-Absenden leeren (neue Bestellzeile)
document.addEventListener("htmx:afterRequest", (event) => {
  const formular = event.target as HTMLElement;
  const detail = (event as CustomEvent).detail;
  if (formular instanceof HTMLFormElement && formular.matches("[data-nach-erfolg-leeren]") && detail.successful
      && !detail.xhr?.getResponseHeader("X-Fehler")) {
    const datum = formular.querySelector<HTMLInputElement>('input[type="date"][required]');
    const heute = datum?.value;
    formular.reset();
    if (datum && heute) datum.value = heute;
    formular.querySelector<HTMLElement>('textarea, input[type="text"]')?.focus();
  }
});

// Formular-Elemente mit data-auto-absenden schicken das Formular bei Änderung ab (außer, das Formular
// speichert ohnehin bei jeder Änderung per HTMX, hx-trigger="change")
document.addEventListener("change", (event) => {
  const feld = event.target as HTMLElement;
  if (feld.matches("[data-auto-absenden]")) {
    const formular = (feld as HTMLInputElement).form;
    if (formular && !(formular.getAttribute("hx-trigger") ?? "").includes("change")) formular.requestSubmit();
  }
});

// Formulare mit data-bestaetigen fragen vor dem Absenden im eigenen Dialog nach (z. B. Löschen)
initBestaetigen();
initDatumLeeren();
