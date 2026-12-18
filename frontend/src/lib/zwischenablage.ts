/**
 * Text in die Zwischenablage kopieren, auch ohne Clipboard-API (#135).
 *
 * `navigator.clipboard` gibt es nur in sicheren Kontexten (HTTPS, localhost); über HTTP oder eine
 * LAN-Adresse fehlt es, und `writeText()` kann abgelehnt werden (keine Berechtigung, Dokument ohne
 * Fokus). Dann kopiert ein verstecktes Textfeld mit `document.execCommand("copy")`. Gibt zurück, ob
 * das Kopieren geklappt hat, damit die Oberfläche sonst den Text zum Kopieren von Hand zeigen kann.
 */
export async function kopieren(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText && window.isSecureContext !== false) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // weiter mit dem Fallback
    }
  }
  return perTextfeld(text);
}

function perTextfeld(text: string): boolean {
  const vorher = document.activeElement as HTMLElement | null;
  const feld = document.createElement("textarea");
  feld.value = text;
  feld.setAttribute("readonly", "");
  feld.setAttribute("aria-hidden", "true");
  feld.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;";
  document.body.append(feld);
  feld.select();
  let ok = false;
  try {
    ok = typeof document.execCommand === "function" && document.execCommand("copy");
  } catch {
    ok = false;
  }
  feld.remove();
  vorher?.focus?.({ preventScroll: true });
  return ok;
}
