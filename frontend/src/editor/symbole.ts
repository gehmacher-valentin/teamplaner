/** Symbole der Editor-Leiste (index.ts) und der Link-Blase (linkblase.ts). */

// Alle Symbole füllen im Raster 24 × 24 genau die Höhe von 4 bis 20, damit sie gleich hoch wirken
export const symbol = (inhalt: string, groesse = 16) =>
  `<svg width="${groesse}" height="${groesse}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inhalt}</svg>`;
const ziffer = (n: number, y: number) =>
  `<text x="4.5" y="${y}" font-size="10" font-weight="700" text-anchor="middle" fill="currentColor" stroke="none">${n}</text>`;
const KETTE = '<g transform="rotate(-45 12 12) translate(12 12) scale(0.92) translate(-12 -12)"><path d="M10 8H7a4 4 0 0 0 0 8h3"/><path d="M14 8h3a4 4 0 0 1 0 8h-3"/><path d="M8 12h8"/></g>';

export const SYMBOLE = {
  kette: symbol(KETTE),
  punkte: symbol('<path d="M10 5.5h11M10 12h11M10 18.5h11"/><path d="M4.5 5.5h.01M4.5 12h.01M4.5 18.5h.01" stroke-width="3"/>'),
  zitat: symbol('<path d="M3.5 4h7v8c0 4.2-2 7-5.6 8l-.9-2.2c2-.7 3-2.1 3.1-4.3H3.5z" fill="currentColor" stroke="none"/><path d="M13.5 4h7v8c0 4.2-2 7-5.6 8l-.9-2.2c2-.7 3-2.1 3.1-4.3h-3.6z" fill="currentColor" stroke="none"/>'),
  ziffern: symbol(`<path d="M10 7.5h11M10 16.5h11"/>${ziffer(1, 11)}${ziffer(2, 20)}`),
  // Link-Blase: Öffnen (Pfeil aus dem Kasten), Bearbeiten (Stift), Entfernen (durchgestrichene Kette)
  oeffnen: symbol('<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M17 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 4 18.5v-10A1.5 1.5 0 0 1 5.5 7H10"/>', 14),
  stift: symbol('<path d="M14.5 6.5l3 3"/><path d="M16.5 4.5l3 3L8.5 18.5 4 20l1.5-4.5z"/>'),
  kette_weg: symbol(`${KETTE}<path d="M4 4l16 16"/>`),
};
