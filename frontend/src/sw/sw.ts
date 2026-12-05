// Service Worker der Web-App, ausgeliefert unter /sw.js (kern.views.service_worker, Scope /).
//
// * Statische Dateien mit Hash im Namen kommen aus dem Cache, alles andere immer vom Server.
// * Ohne Netz zeigt eine Seitennavigation die Seite /offline/ statt einer Fehlermeldung des Browsers.
// * Push-Nachrichten (zusammenarbeit.push) werden als Benachrichtigung angezeigt; Antippen öffnet das Ziel.
//
// Keine Importe zur Laufzeit außer ./regeln (wird mit eingebaut): Die Datei muss als klassisches
// Skript laufen, Safari lädt Service Worker nicht überall als Modul.
import { cacheErlaubt, pushDatenLesen, sichereAdresse } from "./regeln";

declare const self: ServiceWorkerGlobalScope;

// Setzt der Server beim Ausliefern ein: ändert sich mit jedem Build, dann gilt ein neuer Cache
const VERSION = "__TAGORA_VERSION__";
const CACHE = `tagora-${VERSION}`;
const OFFLINE = "/offline/";
const SYMBOL = "/static/marke/icon-192.png";

self.addEventListener("install", (ereignis) => {
  ereignis.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      await cache.add(new Request(OFFLINE, { cache: "reload" }));
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (ereignis) => {
  ereignis.waitUntil(
    (async () => {
      const namen = await caches.keys();
      await Promise.all(namen.filter((n) => n.startsWith("tagora-") && n !== CACHE).map((n) => caches.delete(n)));
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (ereignis) => {
  const anfrage = ereignis.request;
  if (anfrage.method !== "GET") return;
  const url = new URL(anfrage.url);
  if (url.origin !== self.location.origin) return;
  if (anfrage.mode === "navigate") {
    ereignis.respondWith(seite(anfrage));
  } else if (cacheErlaubt(url.pathname)) {
    ereignis.respondWith(statisch(anfrage));
  }
});

async function seite(anfrage: Request): Promise<Response> {
  try {
    return await fetch(anfrage);
  } catch {
    const ersatz = await caches.match(OFFLINE, { cacheName: CACHE });
    return ersatz ?? Response.error();
  }
}

async function statisch(anfrage: Request): Promise<Response> {
  const cache = await caches.open(CACHE);
  const treffer = await cache.match(anfrage);
  if (treffer) return treffer;
  const antwort = await fetch(anfrage);
  if (antwort.ok && antwort.type === "basic") await cache.put(anfrage, antwort.clone());
  return antwort;
}

// ---------- Push ----------

self.addEventListener("push", (ereignis) => {
  const daten = pushDatenLesen(ereignis.data?.text());
  ereignis.waitUntil(
    (async () => {
      await self.registration.showNotification(daten.titel, {
        body: daten.text,
        tag: daten.kennung || undefined,
        icon: SYMBOL,
        badge: SYMBOL,
        data: { url: daten.url },
      });
      if (daten.ungelesen !== undefined) await abzeichen(daten.ungelesen);
    })(),
  );
});

async function abzeichen(anzahl: number) {
  const nav = self.navigator as WorkerNavigator & { setAppBadge?: (n?: number) => Promise<void>; clearAppBadge?: () => Promise<void> };
  try {
    if (anzahl > 0) await nav.setAppBadge?.(anzahl);
    else await nav.clearAppBadge?.();
  } catch {
    // Abzeichen gibt es nicht überall (nur installierte Apps)
  }
}

self.addEventListener("notificationclick", (ereignis) => {
  ereignis.notification.close();
  const ziel = sichereAdresse((ereignis.notification.data as { url?: unknown } | null)?.url, self.location.origin);
  ereignis.waitUntil(
    (async () => {
      const fenster = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const offen = fenster.find((f) => new URL(f.url).origin === self.location.origin);
      if (offen) {
        try {
          const fokus = await offen.focus();
          await fokus.navigate(ziel);
          return;
        } catch {
          // Fenster ohne Service Worker lässt sich nicht steuern: neues öffnen
        }
      }
      await self.clients.openWindow(ziel);
    })(),
  );
});
