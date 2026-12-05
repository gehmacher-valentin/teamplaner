// Ablauf 13: Web-App. Der Service Worker richtet sich ein und zeigt ohne Netz die Seite „Keine
// Verbindung“; Push lässt sich auf dem Gerät ein- und ausschalten. Den Push-Dienst des Browsers
// ersetzt ein Stellvertreter im Browser (ohne Netz gibt es in der CI kein echtes Abo), der Server
// prüft das Abo aber wie ein echtes (Schlüssel auf der Kurve P-256, erlaubter Push-Dienst).
import { createECDH, randomBytes } from "node:crypto";
import { expect, ruhe, test } from "./hilfen";

test("Web-App: Manifest, Service Worker und Seite ohne Netz", async ({ seiteFuer, waechter }) => {
  // Den Abruf ohne Netz meldet Chromium in der Konsole, bevor der Service Worker einspringt
  waechter.erlauben(/ERR_INTERNET_DISCONNECTED/);
  const seite = await seiteFuer("mitarbeit", { serviceWorkers: "allow" });
  await seite.goto("/meine-aufgaben/");

  const manifest = await seite.evaluate(async () => {
    const link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]')!;
    return (await fetch(link.href)).json();
  });
  expect(manifest.display).toBe("standalone");

  // Service Worker übernimmt die Seite (clients.claim)
  await seite.waitForFunction(() => navigator.serviceWorker.controller !== null);
  expect(await seite.evaluate(async () => (await navigator.serviceWorker.getRegistration("/"))?.scope)).toMatch(/\/$/);

  await seite.context().setOffline(true);
  await seite.goto("/teamplaner/");
  await expect(seite.getByRole("heading", { name: "Keine Verbindung zum Server" })).toBeVisible();
  await seite.context().setOffline(false);
  await seite.getByRole("link", { name: "Erneut versuchen" }).click();
  await expect(seite).toHaveURL(/\/teamplaner\/$/);
  await expect(seite.getByRole("heading", { name: "Keine Verbindung zum Server" })).toHaveCount(0);
});

test("Push auf diesem Gerät ein- und ausschalten", async ({ seiteFuer }) => {
  const seite = await seiteFuer("mitarbeit", { serviceWorkers: "allow", permissions: ["notifications"] });
  const ecdh = createECDH("prime256v1");
  ecdh.generateKeys();
  const schluessel = { p256dh: ecdh.getPublicKey().toString("base64url"), auth: randomBytes(16).toString("base64url") };
  // Stellvertreter für den Push-Dienst; das Abo überdauert das Neuladen (localStorage)
  await seite.context().addInitScript(({ p256dh, auth }) => {
    // Die Headless-Shell von Chromium meldet Benachrichtigungen immer als blockiert
    Object.defineProperty(Notification, "permission", { configurable: true, get: () => "granted" });
    Notification.requestPermission = async () => "granted";
    const abo = () => {
      const gespeichert = localStorage.getItem("e2e-push");
      if (!gespeichert) return null;
      return {
        endpoint: "https://fcm.googleapis.com/fcm/send/e2e-geraet",
        options: { applicationServerKey: new Uint8Array(JSON.parse(gespeichert)).buffer, userVisibleOnly: true },
        toJSON: () => ({ endpoint: "https://fcm.googleapis.com/fcm/send/e2e-geraet", expirationTime: null, keys: { p256dh, auth } }),
        unsubscribe: async () => {
          localStorage.removeItem("e2e-push");
          return true;
        },
      };
    };
    PushManager.prototype.getSubscription = async () => abo() as unknown as PushSubscription;
    PushManager.prototype.subscribe = async (optionen?: PushSubscriptionOptionsInit) => {
      localStorage.setItem("e2e-push", JSON.stringify(Array.from(optionen!.applicationServerKey as Uint8Array)));
      return abo() as unknown as PushSubscription;
    };
  }, schluessel);

  await seite.goto("/einstellungen/benachrichtigungen/");
  const bereich = seite.getByRole("region", { name: "Push auf diesem Gerät" });
  await expect(bereich.getByRole("status")).toHaveText("Push ist auf diesem Gerät aus.");
  await expect(bereich.getByText("Dieses Gerät")).toHaveCount(0);
  // Je Zustand nur der passende Knopf
  await expect(bereich.getByRole("button", { name: "Auf diesem Gerät ausschalten" })).toBeHidden();

  await bereich.getByRole("button", { name: "Auf diesem Gerät einschalten" }).click();
  await expect(seite.locator(".toast", { hasText: "Push eingeschaltet" })).toBeVisible();
  await expect(bereich.getByRole("status")).toHaveText("Push ist auf diesem Gerät eingeschaltet.");
  await expect(bereich.getByText("Dieses Gerät")).toBeVisible();
  await expect(bereich.getByRole("listitem")).toHaveCount(1);
  await expect(bereich.getByRole("button", { name: "Auf diesem Gerät einschalten" })).toBeHidden();
  await expect(bereich.getByRole("button", { name: "Auf diesem Gerät ausschalten" })).toBeVisible();

  // Beim ersten Gerät: Standardereignisse an (Einteilung ganz, Kommentar nicht); E-Mail bleibt aus
  await seite.reload();
  const einteilung = seite.getByRole("switch", { name: "Einteilung im Teamplaner: alle per Push" });
  await expect(einteilung).toBeChecked();
  await expect(seite.getByRole("switch", { name: "Ich werde eingeteilt (Push)" })).toBeChecked();
  await expect(seite.getByRole("switch", { name: /Neuer Kommentar zu einer Aufgabe.*\(Push\)/ })).not.toBeChecked();

  // Kategorie-Schalter schaltet nur die eigene Spalte
  await einteilung.uncheck();
  await ruhe(seite);
  await expect(seite.getByRole("switch", { name: "Ich werde eingeteilt (Push)" })).not.toBeChecked();
  await seite.reload();
  await expect(seite.getByRole("switch", { name: "Einteilung im Teamplaner: alle per Push" })).not.toBeChecked();
  await expect(seite.getByRole("switch", { name: "Ich werde eingeteilt (Push)" })).not.toBeChecked();

  await bereich.getByRole("button", { name: "Auf diesem Gerät ausschalten" }).click();
  await expect(seite.locator(".toast", { hasText: "Push ausgeschaltet" })).toBeVisible();
  await expect(bereich.getByRole("status")).toHaveText("Push ist auf diesem Gerät aus.");
  await expect(bereich.getByRole("listitem")).toHaveCount(0);
  await expect(bereich.getByRole("button", { name: "Auf diesem Gerät ausschalten" })).toBeHidden();
  await expect(bereich.getByRole("button", { name: "Auf diesem Gerät einschalten" })).toBeVisible();
});

test("Ohne HTTPS: Hinweis, keine Knöpfe, Push-Spalte ausgegraut", async ({ seiteFuer }) => {
  const seite = await seiteFuer("mitarbeit");
  // Wie ein Aufruf über http://<IP-Adresse>; localhost gilt für den Browser als sicher
  await seite.context().addInitScript(() => Object.defineProperty(window, "isSecureContext", { configurable: true, get: () => false }));
  await seite.goto("/einstellungen/benachrichtigungen/");
  const bereich = seite.getByRole("region", { name: "Push auf diesem Gerät" });
  await expect(bereich.getByRole("status")).toHaveText("Push-Benachrichtigungen sind nicht verfügbar.");
  await expect(bereich.getByRole("button")).toHaveCount(0);
  const push = seite.locator('input[data-kanal="push"]');
  expect(await push.count()).toBeGreaterThan(5);
  for (const schalter of await push.all()) await expect(schalter).toBeDisabled();
  await expect(seite.getByRole("switch", { name: "Einteilung im Teamplaner: alle per Push" })).toBeDisabled();
});
