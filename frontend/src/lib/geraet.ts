// Was für ein Gerät, und läuft Tagora als installierte App? (push.ts, installieren.ts)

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
