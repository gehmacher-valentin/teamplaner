import { describe, expect, it } from "vitest";
import { gleicheBytes, istIos, pushZustand, schluesselBytes, type PushMoeglichkeiten } from "./push";

const ALLES: PushMoeglichkeiten = {
  sicher: true, serviceWorker: true, pushManager: true, ios: false, app: false, erlaubnis: "default", abo: false,
};

describe("Push auf diesem Gerät: was die Seite anzeigt", () => {
  it("einschaltbar, eingeschaltet, blockiert", () => {
    expect(pushZustand(ALLES)).toBe("aus");
    expect(pushZustand({ ...ALLES, erlaubnis: "granted", abo: true })).toBe("an");
    expect(pushZustand({ ...ALLES, erlaubnis: "granted", abo: false })).toBe("aus");
    expect(pushZustand({ ...ALLES, erlaubnis: "denied", abo: true })).toBe("verweigert");
  });

  it("ohne HTTPS geht nichts", () => {
    expect(pushZustand({ ...ALLES, sicher: false })).toBe("https");
  });

  it("iPhone im Browser: Hinweis auf den Home-Bildschirm", () => {
    const safari = { ...ALLES, ios: true, pushManager: false, erlaubnis: "fehlt" as const };
    expect(pushZustand(safari)).toBe("ios_home");
    expect(pushZustand({ ...safari, app: true })).toBe("nicht_unterstuetzt"); // älteres iOS
    expect(pushZustand({ ...ALLES, ios: true, app: true })).toBe("aus");
    expect(pushZustand({ ...ALLES, pushManager: false })).toBe("nicht_unterstuetzt");
  });

  it("erkennt iPhone und iPad, auch das iPad, das sich als Mac meldet", () => {
    expect(istIos("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15", 5)).toBe(true);
    expect(istIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15", 5)).toBe(true);
    expect(istIos("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15", 0)).toBe(false);
    expect(istIos("Mozilla/5.0 (Linux; Android 15; Pixel 9) Chrome/131.0", 5)).toBe(false);
  });
});

describe("Schlüssel des Servers (applicationServerKey)", () => {
  it("Base64url mit und ohne Auffüllung", () => {
    expect(Array.from(schluesselBytes("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(schluesselBytes("_-8"))).toEqual([255, 239]);
  });

  it("vergleicht mit dem Schlüssel eines vorhandenen Abos", () => {
    const schluessel = schluesselBytes("AQID");
    expect(gleicheBytes(new Uint8Array([1, 2, 3]).buffer, schluessel)).toBe(true);
    expect(gleicheBytes(new Uint8Array([1, 2, 4]).buffer, schluessel)).toBe(false);
    expect(gleicheBytes(null, schluessel)).toBe(false);
  });
});
