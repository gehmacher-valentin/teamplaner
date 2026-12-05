// App installieren: Eintrag „App installieren“ im Menü der Kopfzeile.
//
// * Chrome und Edge (Desktop, Android) melden mit ``beforeinstallprompt``, dass sich die Seite
//   installieren lässt; der Eintrag öffnet dann den Dialog des Browsers.
// * Safari auf iPhone und iPad kennt keinen solchen Dialog: Der Eintrag zeigt eine kurze Anleitung
//   („Teilen“, „Zum Home-Bildschirm“). Push gibt es dort nur in der installierten App.
// * In der installierten App, ohne HTTPS und in anderen Browsern bleibt der Eintrag verborgen.
import { istApp, istIos } from "./geraet";
import { t } from "./texte";

interface InstallationsAufforderung extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let aufforderung: InstallationsAufforderung | null = null;

const eintraege = () => document.querySelectorAll<HTMLButtonElement>("[data-app-installieren]");

function zeigen(sichtbar: boolean) {
  eintraege().forEach((eintrag) => {
    eintrag.hidden = !sichtbar;
  });
}

/** Wie man Tagora auf iPhone oder iPad installiert, als Dialog im Stil der Seite. */
export function anleitungZeigen(): Promise<void> {
  return new Promise((fertig) => {
    const vorher = document.activeElement as HTMLElement | null;
    const dialog = document.createElement("dialog");
    dialog.className = "rueckfrage anleitung";
    dialog.setAttribute("aria-labelledby", "anleitung-titel");
    dialog.innerHTML = `<form method="dialog" class="dialog__inhalt">
      <h2 id="anleitung-titel"></h2>
      <ol class="anleitung__schritte"><li></li><li></li><li></li></ol>
      <p class="anleitung__hinweis"></p>
      <div class="formular__aktionen formular__aktionen--rechts"><button type="submit" class="knopf knopf--primaer"></button></div>
    </form>`;
    dialog.querySelector("h2")!.textContent = t("installieren_titel");
    const schritte = dialog.querySelectorAll("li");
    schritte[0].textContent = t("installieren_schritt_teilen");
    schritte[1].textContent = t("installieren_schritt_home");
    schritte[2].textContent = t("installieren_schritt_oeffnen");
    dialog.querySelector(".anleitung__hinweis")!.textContent = t("installieren_hinweis");
    dialog.querySelector("button")!.textContent = t("installieren_verstanden");
    const schliessen = () => {
      dialog.remove();
      if (vorher?.isConnected) vorher.focus({ preventScroll: true });
      fertig();
    };
    dialog.addEventListener("close", schliessen, { once: true });
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog) dialog.close();
    });
    document.body.append(dialog);
    dialog.showModal();
  });
}

/** Soll der Eintrag eine Anleitung zeigen (iPhone, iPad im Browser)? */
export function anleitungNoetig(m: { sicher: boolean; ios: boolean; app: boolean }): boolean {
  return m.sicher && m.ios && !m.app;
}

/** ``menueSchliessen``: das Menü der Kopfzeile nach dem Antippen zumachen. */
export function initInstallieren(menueSchliessen: () => void = () => undefined) {
  if (istApp()) return;
  const ios = istIos(navigator.userAgent, navigator.maxTouchPoints ?? 0);
  if (anleitungNoetig({ sicher: window.isSecureContext, ios, app: false })) zeigen(true);

  window.addEventListener("beforeinstallprompt", (ereignis) => {
    ereignis.preventDefault(); // kein eigenes Banner des Browsers, dafür der Eintrag im Menü
    aufforderung = ereignis as InstallationsAufforderung;
    zeigen(true);
  });
  window.addEventListener("appinstalled", () => {
    aufforderung = null;
    zeigen(false);
  });

  document.addEventListener("click", async (ereignis) => {
    const eintrag = (ereignis.target as HTMLElement).closest("[data-app-installieren]");
    if (!eintrag) return;
    menueSchliessen();
    if (aufforderung) {
      const jetzt = aufforderung;
      aufforderung = null; // gilt nur einmal; abgelehnt meldet der Browser sich später wieder
      zeigen(false);
      await jetzt.prompt();
      await jetzt.userChoice;
    } else if (ios) {
      await anleitungZeigen();
    }
  });
}
