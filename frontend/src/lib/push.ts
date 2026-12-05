// Web-App und Push auf diesem Gerät: Service Worker anmelden, Push ein- und ausschalten
// (Seite „Benachrichtigungen“), Abo nach erneuter Anmeldung neu melden, Zahl am App-Symbol.
// Gegenstück auf dem Server: zusammenarbeit.push und kern.views.service_worker.
import { csrfToken } from "./csrf";
import { t } from "./texte";
import { toast } from "./toast";

export type PushZustand = "https" | "ios_home" | "nicht_unterstuetzt" | "verweigert" | "an" | "aus";

export interface PushMoeglichkeiten {
  sicher: boolean;
  serviceWorker: boolean;
  pushManager: boolean;
  ios: boolean;
  app: boolean;
  erlaubnis: NotificationPermission | "fehlt";
  abo: boolean;
}

/** Was die Seite „Benachrichtigungen“ zu Push auf diesem Gerät anzeigt. */
export function pushZustand(m: PushMoeglichkeiten): PushZustand {
  if (!m.sicher) return "https";
  if (!m.serviceWorker || !m.pushManager || m.erlaubnis === "fehlt") {
    // Safari auf iPhone und iPad kennt Push nur in der App auf dem Home-Bildschirm
    return m.ios && !m.app ? "ios_home" : "nicht_unterstuetzt";
  }
  if (m.erlaubnis === "denied") return "verweigert";
  return m.abo && m.erlaubnis === "granted" ? "an" : "aus";
}

/** iPadOS meldet sich als Mac, hat aber einen Touchscreen. */
export function istIos(userAgent: string, beruehrungspunkte: number): boolean {
  return /iPhone|iPad|iPod/.test(userAgent) || (/Macintosh/.test(userAgent) && beruehrungspunkte > 1);
}

export function istApp(): boolean {
  return (
    window.matchMedia?.("(display-mode: standalone)").matches === true ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

export function schluesselBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const b64 = base64url.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (base64url.length % 4)) % 4);
  const text = atob(b64);
  const bytes = new Uint8Array(new ArrayBuffer(text.length));
  for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
  return bytes;
}

export function gleicheBytes(a: ArrayBuffer | null | undefined, b: Uint8Array): boolean {
  if (!a) return false;
  const x = new Uint8Array(a);
  return x.length === b.length && x.every((wert, i) => wert === b[i]);
}

const kannServiceWorker = () => "serviceWorker" in navigator && window.isSecureContext;

/** Service Worker für die ganze Seite anmelden (Seite ohne Netz, statische Dateien, Push). */
export function registrieren(): Promise<ServiceWorkerRegistration | null> {
  if (!kannServiceWorker()) return Promise.resolve(null);
  return navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => null);
}

async function vorhandenesAbo(): Promise<PushSubscription | null> {
  if (!kannServiceWorker() || !("PushManager" in window)) return null;
  const registrierung = await navigator.serviceWorker.getRegistration("/");
  return (await registrierung?.pushManager.getSubscription()) ?? null;
}

async function senden(url: string, daten: unknown, hintergrund = false) {
  const koepfe: Record<string, string> = { "Content-Type": "application/json", "X-CSRFToken": csrfToken() };
  if (hintergrund) koepfe["X-Hintergrund"] = "1";
  const antwort = await fetch(url, { method: "POST", headers: koepfe, body: JSON.stringify(daten), credentials: "same-origin" });
  if (!antwort.ok) throw new Error(`HTTP ${antwort.status}`);
}

const aboMelden = (abo: PushSubscription, hintergrund = false) =>
  senden("/push/abo/", { abo: abo.toJSON(), app: istApp() }, hintergrund);

/** Nach erneuter Anmeldung kennt der Server das Abo dieses Geräts nicht mehr (es hing an der alten
 *  Sitzung). Hat das Gerät noch eins und ist Push erlaubt, still neu melden. */
async function abgleichen() {
  if (document.body.dataset.pushSitzung !== "0" || typeof Notification === "undefined") return;
  if (Notification.permission !== "granted") return;
  const abo = await vorhandenesAbo();
  if (!abo) return;
  await aboMelden(abo, true);
  document.body.dataset.pushSitzung = "1";
}

/** Zahl der ungelesenen Benachrichtigungen am Symbol der installierten App. */
export function abzeichenAbgleichen() {
  const zahl = document.getElementById("ungelesen-zahl");
  const nav = navigator as Navigator & { setAppBadge?: (n?: number) => Promise<void>; clearAppBadge?: () => Promise<void> };
  if (!zahl || !nav.setAppBadge || !istApp()) return;
  const anzahl = Number(zahl.dataset.anzahl ?? "0");
  (anzahl > 0 ? nav.setAppBadge(anzahl) : nav.clearAppBadge?.())?.catch(() => undefined);
}

// ---------- Seite „Benachrichtigungen“ ----------

/** Ohne HTTPS kann kein Gerät Push empfangen: die Push-Spalte ausgrauen, damit nichts so aussieht,
 *  als ließe es sich einschalten. Auch nach einem htmx-Austausch (main.ts, init). */
export function pushSpalteAbgleichen(wurzel: ParentNode = document, sicher = window.isSecureContext) {
  if (sicher) return;
  wurzel.querySelectorAll<HTMLInputElement>('input[data-kanal="push"]').forEach((schalter) => {
    schalter.disabled = true;
  });
}

function geraeteNeuLaden() {
  const htmx = window.htmx;
  if (document.getElementById("push-geraete") && htmx) {
    htmx.ajax("get", window.location.pathname, { target: "#push-geraete", select: "#push-geraete", swap: "outerHTML" });
  }
}

export function initPushEinstellungen(wurzel: ParentNode = document) {
  const bereich = wurzel.querySelector<HTMLElement>("[data-push-einrichten]");
  if (!bereich || bereich.dataset.pushBereit) return;
  bereich.dataset.pushBereit = "1";
  const status = bereich.querySelector<HTMLElement>("[data-push-status]")!;
  const an = bereich.querySelector<HTMLButtonElement>("[data-push-an]")!;
  const aus = bereich.querySelector<HTMLButtonElement>("[data-push-aus]")!;
  const schluessel = schluesselBytes(bereich.dataset.schluessel ?? "");

  const zeigen = async () => {
    const abo = await vorhandenesAbo().catch(() => null);
    const zustand = pushZustand({
      sicher: window.isSecureContext,
      serviceWorker: "serviceWorker" in navigator,
      pushManager: "PushManager" in window,
      ios: istIos(navigator.userAgent, navigator.maxTouchPoints ?? 0),
      app: istApp(),
      erlaubnis: typeof Notification === "undefined" ? "fehlt" : Notification.permission,
      abo: abo !== null,
    });
    status.textContent = t(`push_${zustand}` as Parameters<typeof t>[0]);
    bereich.dataset.pushZustand = zustand;
    an.hidden = zustand !== "aus";
    aus.hidden = zustand !== "an";
  };

  an.addEventListener("click", async () => {
    an.disabled = true;
    try {
      // Auf iOS nur direkt aus dem Klick heraus erlaubt, also vor allem anderen fragen
      const erlaubnis = await Notification.requestPermission();
      if (erlaubnis === "granted") {
        const registrierung = (await registrieren()) && (await navigator.serviceWorker.ready);
        if (!registrierung) throw new Error("Service Worker fehlt");
        let abo = await registrierung.pushManager.getSubscription();
        if (abo && !gleicheBytes(abo.options.applicationServerKey, schluessel)) {
          await abo.unsubscribe(); // Schlüssel des Servers hat sich geändert
          abo = null;
        }
        abo ??= await registrierung.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: schluessel });
        await aboMelden(abo);
        document.body.dataset.pushSitzung = "1";
        toast(t("push_eingeschaltet"));
        geraeteNeuLaden();
      }
    } catch {
      toast(t("push_fehler"), { art: "fehler" });
    } finally {
      an.disabled = false;
      await zeigen();
    }
  });

  aus.addEventListener("click", async () => {
    aus.disabled = true;
    try {
      const abo = await vorhandenesAbo();
      if (abo) {
        const endpunkt = abo.endpoint;
        await abo.unsubscribe();
        await senden("/push/abo/entfernen/", { endpoint: endpunkt });
      }
      document.body.dataset.pushSitzung = "0";
      toast(t("push_ausgeschaltet"));
      geraeteNeuLaden();
    } catch {
      toast(t("push_fehler"), { art: "fehler" });
    } finally {
      aus.disabled = false;
      await zeigen();
    }
  });

  void zeigen();
}

export function initPush() {
  void registrieren();
  abgleichen().catch(() => undefined);
  abzeichenAbgleichen();
  document.addEventListener("htmx:afterSettle", abzeichenAbgleichen);
  initPushEinstellungen(document);
}
