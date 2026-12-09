// Ablauf 10: Anhänge über die Kachel hochladen: auswählen, ziehen, verwerfen, hochladen, zu große Datei,
// Auswahl bleibt in der Seitenleiste erhalten, Rückfrage vor dem Verlassen, PDF mit Vorschau der ersten Seite.
import type { Locator, Page } from "@playwright/test";
import { deflateSync } from "node:zlib";
import { expect, ruhe, test } from "./hilfen";

const datei = (name: string, inhalt = "Messreihe") => ({ name, mimeType: "text/plain", buffer: Buffer.from(inhalt) });
const fertig = (ort: Page | Locator) => ort.locator(".anhang-kachel:not(.anhang-feld)");

/** Kleines PDF mit einer Seite (oben ein blauer Balken) und richtiger Querverweistabelle. */
function pdf(name: string) {
  const inhalt = "0.12 0.31 0.72 rg 40 700 515 100 re f";
  const objekte = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>",
    `<< /Length ${inhalt.length} >>\nstream\n${inhalt}\nendstream`,
  ];
  let text = "%PDF-1.4\n";
  const stellen = objekte.map((objekt, i) => {
    const stelle = text.length;
    text += `${i + 1} 0 obj\n${objekt}\nendobj\n`;
    return stelle;
  });
  const xref = text.length;
  text += `xref\n0 ${objekte.length + 1}\n0000000000 65535 f \n`;
  text += stellen.map((s) => `${String(s).padStart(10, "0")} 00000 n \n`).join("");
  text += `trailer\n<< /Size ${objekte.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return { name, mimeType: "application/pdf", buffer: Buffer.from(text, "latin1") };
}

/** Einfarbiges PNG (RGB), groß genug, dass es in der Lightbox eingepasst und nicht in Originalgröße erscheint. */
function png(name: string, breite = 1600, hoehe = 1200) {
  const crcTabelle = Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc = (daten: Buffer) => {
    let c = 0xffffffff;
    for (const b of daten) c = crcTabelle[(c ^ b) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const block = (typ: string, daten: Buffer) => {
    const laenge = Buffer.alloc(4);
    laenge.writeUInt32BE(daten.length);
    const inhalt = Buffer.concat([Buffer.from(typ, "latin1"), daten]);
    const pruefsumme = Buffer.alloc(4);
    pruefsumme.writeUInt32BE(crc(inhalt));
    return Buffer.concat([laenge, inhalt, pruefsumme]);
  };
  const kopf = Buffer.alloc(13);
  kopf.writeUInt32BE(breite, 0);
  kopf.writeUInt32BE(hoehe, 4);
  kopf.set([8, 2, 0, 0, 0], 8); // 8 Bit, RGB
  const zeile = Buffer.alloc(1 + breite * 3);
  for (let x = 0; x < breite; x++) zeile.set([200, 120, 60], 1 + x * 3);
  const roh = Buffer.concat(Array.from({ length: hoehe }, () => zeile));
  const buffer = Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    block("IHDR", kopf), block("IDAT", deflateSync(roh)), block("IEND", Buffer.alloc(0)),
  ]);
  return { name, mimeType: "image/png", buffer };
}

/** Vorschau geladen (nicht nur das Element da). */
const geladen = (bild: Locator) => bild.evaluate((b: HTMLImageElement) => b.complete && b.naturalWidth > 0);

/** Dateien aus dem Dateimanager über einem Element ablegen. */
async function ablegen(seite: Page, ziel: Locator, dateien: { name: string; groesse?: number }[], nur: "dragover" | "drop" = "drop") {
  const daten = await seite.evaluateHandle((liste) => {
    const d = new DataTransfer();
    for (const f of liste) d.items.add(new File([new Uint8Array(f.groesse ?? 12)], f.name, { type: "text/plain" }));
    return d;
  }, dateien);
  await ziel.dispatchEvent("dragover", { dataTransfer: daten });
  if (nur === "drop") await ziel.dispatchEvent("drop", { dataTransfer: daten });
}

test("Anhang: auswählen, verwerfen, andere Datei, hochladen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/2/");
  const feld = seite.locator(".anhang-feld");
  const eingabe = feld.locator('input[type="file"]');
  await expect(feld).toContainText("Datei hierher ziehen oder auswählen");
  await expect(feld.getByRole("button", { name: "Hochladen" })).toBeHidden();
  await expect(eingabe).toHaveCSS("clip", "rect(0px, 0px, 0px, 0px)"); // kein Dateifeld des Browsers sichtbar
  const vorher = await fertig(seite).count();

  await eingabe.setInputFiles(datei("falsch.txt"));
  await expect(feld).toContainText("Noch nicht hochgeladen");
  await expect(feld).toContainText("falsch.txt");
  await expect(feld).toContainText("TXT");
  await feld.getByRole("button", { name: "Entfernen" }).click();
  await expect(feld).not.toHaveClass(/anhang-feld--gewaehlt/);
  expect(await eingabe.evaluate((e: HTMLInputElement) => e.files!.length)).toBe(0);

  await eingabe.setInputFiles(datei("erste.txt"));
  await eingabe.setInputFiles(datei("richtig.txt"));
  await expect(feld).toContainText("richtig.txt");
  await expect(fertig(seite)).toHaveCount(vorher);
  await feld.getByRole("button", { name: "Hochladen" }).click();
  await expect(fertig(seite)).toHaveCount(vorher + 1);
  await expect(fertig(seite).last()).toContainText("richtig.txt");
  await expect(seite.locator(".anhang-feld")).not.toHaveClass(/anhang-feld--gewaehlt/);
});

test("Anhang: hineinziehen, mehrere, zu groß, daneben", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/2/");
  const feld = seite.locator(".anhang-feld");
  await ablegen(seite, feld.locator(".anhang-feld__leer"), [{ name: "plan.txt" }], "dragover");
  await expect(feld).toHaveClass(/anhang-feld--ziel/);
  await ablegen(seite, seite.locator("h1, .titel-eingabe").first(), [{ name: "plan.txt" }]);
  await expect(feld).not.toHaveClass(/anhang-feld--(ziel|gewaehlt)/);

  await ablegen(seite, feld, [{ name: "a.txt" }, { name: "b.txt" }]);
  await expect(seite.locator(".toast").filter({ hasText: "Bitte nur eine Datei auf einmal." })).toBeVisible();
  await expect(feld).not.toHaveClass(/anhang-feld--gewaehlt/);

  await ablegen(seite, feld, [{ name: "gross.bin", groesse: 25 * 1024 * 1024 + 1 }]);
  await expect(seite.locator(".toast").filter({ hasText: "„gross.bin“ ist zu groß (höchstens 25 MB)." })).toBeVisible();
  await expect(feld).not.toHaveClass(/anhang-feld--gewaehlt/);

  await ablegen(seite, feld, [{ name: "gezogen.txt" }]);
  await expect(feld).toContainText("gezogen.txt");
  await feld.getByRole("button", { name: "Hochladen" }).click();
  await expect(fertig(seite).last()).toContainText("gezogen.txt");
});

test("Anhang: Rückfrage beim Verlassen der Seite", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/2/");
  await seite.locator('.anhang-feld input[type="file"]').setInputFiles(datei("vergessen.txt"));
  await seite.locator("h2").first().click(); // der Browser fragt nur nach einer Eingabe auf der Seite
  const art = new Promise<string>((gefragt) => {
    seite.once("dialog", async (frage) => {
      await frage.dismiss();
      gefragt(frage.type());
    });
  });
  await seite.locator(".pfad a").first().click({ noWaitAfter: true });
  expect(await art).toBe("beforeunload");
  await expect(seite).toHaveURL(/\/aufgaben\/2\/$/);
  await expect(seite.locator(".anhang-feld")).toContainText("vergessen.txt");
  await seite.locator(".anhang-feld").getByRole("button", { name: "Entfernen" }).click();
});

test("Anhang in der Seitenleiste: Auswahl bleibt, Schließen fragt nach, hochladen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/2/");
  const projekt = await seite.locator(".pfad a[href*='/projekte/']").last().getAttribute("href");
  await seite.goto(`${projekt}?aufgabe=2`);
  const leiste = seite.locator("#seitenleiste");
  const feld = leiste.locator(".anhang-feld");
  await feld.locator('input[type="file"]').setInputFiles(datei("leiste.txt"));
  await expect(feld).toContainText("leiste.txt");

  // Ein Kommentar lädt den Inhalt der Seitenleiste neu, die Auswahl bleibt
  await leiste.locator('.kommentare textarea, textarea[name="text"]').last().fill("Anhang folgt");
  await leiste.getByRole("button", { name: "Kommentieren" }).click();
  await expect(leiste.locator(".kommentar__text").last()).toContainText("Anhang folgt");
  await expect(feld).toContainText("leiste.txt");
  expect(await feld.locator('input[type="file"]').evaluate((e: HTMLInputElement) => e.files![0]?.name)).toBe("leiste.txt");

  // Schließen: erst nachfragen
  await leiste.locator("[data-seitenleiste-schliessen]").click();
  const frage = seite.getByRole("dialog", { name: /noch nicht hochgeladen/ });
  await frage.getByRole("button", { name: "Abbrechen" }).click();
  await expect(feld).toContainText("leiste.txt");

  await feld.getByRole("button", { name: "Hochladen" }).click();
  await expect(fertig(leiste).last()).toContainText("leiste.txt");
  await expect(feld).not.toHaveClass(/anhang-feld--gewaehlt/);
  await ruhe(seite);

  // Verwerfen schließt
  await feld.locator('input[type="file"]').setInputFiles(datei("weg.txt"));
  await leiste.locator("[data-seitenleiste-schliessen]").click();
  await frage.getByRole("button", { name: "Verwerfen" }).click();
  await expect(leiste).toBeHidden();
  await seite.reload();
  await expect(seite.locator("body")).not.toContainText("weg.txt");
});

test("Anhang an einer Notiz: hochladen und löschen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("Anhangprobe");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);
  const feld = seite.locator(".anhang-feld");
  await feld.locator('input[type="file"]').setInputFiles(datei("notiz.txt"));
  await feld.getByRole("button", { name: "Hochladen" }).click();
  await expect(fertig(seite)).toContainText("notiz.txt");
  await fertig(seite).getByRole("button", { name: /Anhang löschen/ }).click();
  await seite.getByRole("dialog").getByRole("button", { name: "Löschen" }).click();
  await expect(fertig(seite)).toHaveCount(0);
});

test("PDF-Anhang zeigt die erste Seite, der Link führt zum PDF", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/2/");
  const feld = seite.locator(".anhang-feld");
  await feld.locator('input[type="file"]').setInputFiles(pdf("Lageplan.pdf"));
  await expect(feld.locator(".anhang-feld__vorschau")).toContainText("PDF"); // vor dem Hochladen: Symbol mit Endung
  await expect(feld.locator(".anhang-feld__vorschau img")).toHaveCount(0);
  await feld.getByRole("button", { name: "Hochladen" }).click();
  const kachel = fertig(seite).filter({ hasText: "Lageplan.pdf" });
  await expect(kachel).toHaveClass(/anhang-kachel--pdf/);
  const bild = kachel.locator("img");
  await expect(bild).toHaveAttribute("src", /\/anhaenge\/\d+\/vorschau\/$/);
  await expect.poll(() => geladen(bild)).toBe(true);
  await expect(kachel.locator(".anhang-kachel__marke")).toHaveText("PDF");
  const link = kachel.locator(".anhang-kachel__vorschau");
  await expect(link).toHaveAttribute("href", /\/anhaenge\/\d+\/$/);
  await expect(link).toHaveAttribute("target", "_blank"); // öffnet das PDF, nicht die Vorschau

  // In der Seitenleiste dieselbe Kachel
  const projekt = await seite.locator(".pfad a[href*='/projekte/']").last().getAttribute("href");
  await seite.goto(`${projekt}?aufgabe=2`);
  const leiste = fertig(seite.locator("#seitenleiste")).filter({ hasText: "Lageplan.pdf" });
  await expect.poll(() => geladen(leiste.locator("img"))).toBe(true);
});

test("PDF-Anhang an einer Notiz mit Vorschau", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("PDF-Probe");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);
  const feld = seite.locator(".anhang-feld");
  await feld.locator('input[type="file"]').setInputFiles(pdf("Angebot.pdf"));
  await feld.getByRole("button", { name: "Hochladen" }).click();
  const kachel = fertig(seite).filter({ hasText: "Angebot.pdf" });
  await expect(kachel.locator("img")).toHaveAttribute("src", /\/notizen\/anhaenge\/\d+\/vorschau\/$/);
  await expect.poll(() => geladen(kachel.locator("img"))).toBe(true);
  await expect(kachel.locator(".anhang-kachel__marke")).toHaveText("PDF");
});

test("Bild-Anhang in der Lightbox: vergrößert bleiben Kopf und Knöpfe bedienbar", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/2/");
  const feld = seite.locator(".anhang-feld");
  await feld.locator('input[type="file"]').setInputFiles(png("Messaufbau.png"));
  await feld.getByRole("button", { name: "Hochladen" }).click();
  const kachel = fertig(seite).filter({ hasText: "Messaufbau.png" });
  await expect.poll(() => geladen(kachel.locator("img"))).toBe(true);

  await kachel.locator(".anhang-kachel__vorschau").click();
  const lightbox = seite.getByRole("dialog", { name: "Messaufbau.png" });
  await expect.poll(() => geladen(lightbox.locator(".lightbox__bild"))).toBe(true);
  // Das vergrößerte Bild darf sich nicht über den Kopf legen und die Klicks abfangen
  const vergroessern = lightbox.getByRole("button", { name: "Vergrößern" });
  for (let i = 0; i < 4; i++) await vergroessern.click({ timeout: 2000 });
  await expect(lightbox).toHaveClass(/lightbox--gezoomt/);
  await lightbox.getByRole("button", { name: "Einpassen" }).click({ timeout: 2000 });
  await expect(lightbox).not.toHaveClass(/lightbox--gezoomt/);
  await vergroessern.click({ timeout: 2000 });
  await lightbox.getByRole("button", { name: "Schließen" }).click({ timeout: 2000 });
  await expect(lightbox).toBeHidden();
});
