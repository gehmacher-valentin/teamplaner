// Ablauf 5: Aufgabe in der Projektliste anlegen, in der Seitenleiste direkt bearbeiten, mit
// @-Erwähnung kommentieren und einen Anhang hochladen. Die erwähnte Person findet den Kommentar
// im Posteingang.
import { eingesetzt, expect, ruhe, test } from "./hilfen";

test("Aufgabe: anlegen, in der Seitenleiste bearbeiten, erwähnen, Anhang, Posteingang", async ({ seiteFuer }, info) => {
  // Eigener Titel je Versuch: ein zweiter Versuch (CI) findet sonst die Aufgabe des ersten
  const TITEL = `Messprotokoll Hallenboden${info.retry ? ` V${info.retry + 1}` : ""}`;
  const seite = await seiteFuer("planer");
  await seite.goto("/projekte/1/");

  // Anlegen in der Liste
  const neu = seite.locator(".neue-aufgabe input[name='titel']").first();
  await neu.fill(TITEL);
  await neu.press("Enter");
  const zeile = seite.locator(".aufgabe-zeile", { hasText: TITEL });
  await expect(zeile).toHaveCount(1);
  await expect(neu, "Eingabefeld ist für die nächste Aufgabe wieder leer").toHaveValue("");

  // Anlegen per Knopf neben dem Feld: erscheint mit Fokus oder Text, danach bleibt der Fokus im Feld
  const formular = seite.locator(".neue-aufgabe").first();
  const knopf = formular.getByRole("button", { name: "Hinzufügen" });
  await expect(knopf, "Knopf mit Fokus im Feld sichtbar").toBeVisible();
  const ZWEITE = `Probebohrung Fundament${info.retry ? ` V${info.retry + 1}` : ""}`;
  await neu.fill(ZWEITE);
  await knopf.click();
  await expect(seite.locator(".aufgabe-zeile", { hasText: ZWEITE })).toHaveCount(1);
  await expect(neu).toHaveValue("");
  await expect(neu, "Fokus für die nächste Aufgabe").toBeFocused();
  await neu.blur();
  await expect(knopf, "ohne Fokus und Text zurückhaltend ausgeblendet").toBeHidden();

  // Seitenleiste neben der Liste
  await zeile.locator(".aufgabe-titel").click();
  const leiste = seite.locator("#seitenleiste, .seitenleiste").first();
  await expect(leiste.locator(".titel-eingabe")).toHaveValue(TITEL);
  await eingesetzt(leiste);

  // Titel direkt bearbeiten: gespeichert beim Verlassen, die Zeile in der Liste zieht mit
  const titel = leiste.locator(".titel-eingabe");
  await titel.fill(`${TITEL} Nord`);
  await titel.press("Enter");
  await expect(seite.locator(".aufgabe-zeile", { hasText: `${TITEL} Nord` })).toHaveCount(1);

  // Kommentar mit @-Erwähnung über die Vorschlagsliste
  const feld = leiste.locator("textarea[name='text']");
  await feld.click();
  await feld.pressSequentially("Bitte gegenlesen @Person 01");
  const vorschlag = leiste.locator(".vorschlaege [role='option']", { hasText: "Person 01" }).first();
  await expect(vorschlag).toBeVisible();
  await vorschlag.click();
  await leiste.getByRole("button", { name: "Kommentieren" }).click();
  await expect(leiste.locator(".kommentar__text").last()).toContainText("Bitte gegenlesen");
  await expect(leiste.locator(".kommentar__text").last()).toContainText("Person 01");

  // Eigenen Kommentar bearbeiten (#145): Erwähnung als Name im Feld, Escape bricht ab, Speichern kennzeichnet
  const kommentar = leiste.locator(".kommentar").last();
  await kommentar.getByRole("link", { name: "Kommentar bearbeiten" }).click();
  const bearbeiten = leiste.locator("form[data-kommentar-bearbeiten] textarea");
  await expect(bearbeiten).toHaveValue(/Bitte gegenlesen @Person 01/);
  await expect(bearbeiten).toBeFocused();
  await bearbeiten.press("Escape");
  await expect(leiste.locator("form[data-kommentar-bearbeiten]")).toHaveCount(0);
  await expect(seite.locator("#seitenleiste-inhalt"), "Escape schließt nur das Formular").toBeVisible();
  await leiste.locator(".kommentar").last().getByRole("link", { name: "Kommentar bearbeiten" }).click();
  await bearbeiten.fill((await bearbeiten.inputValue()).replace("gegenlesen", "bis Freitag gegenlesen"));
  await leiste.locator("form[data-kommentar-bearbeiten]").getByRole("button", { name: "Speichern" }).click();
  const geaendert = leiste.locator(".kommentar").last();
  await expect(geaendert.locator(".kommentar__text")).toContainText("bis Freitag gegenlesen");
  await expect(geaendert.locator(".kommentar__text .erwaehnung")).toHaveText("@Person 01");
  await expect(geaendert).toContainText("(bearbeitet)");

  // Anhang hochladen
  await leiste.locator("input[type='file']").setInputFiles({
    name: "messprotokoll.txt", mimeType: "text/plain", buffer: Buffer.from("Messreihe 1: in Ordnung"),
  });
  await leiste.getByRole("button", { name: "Hochladen" }).click();
  await expect(leiste.locator(".anhang-kachel:not(.anhang-feld)")).toContainText("messprotokoll.txt");
  await ruhe(seite);

  // Alles gespeichert: die eigene Seite der Aufgabe zeigt Titel, Kommentar und Anhang
  await seite.reload();
  const eintrag = seite.locator(".aufgabe-zeile", { hasText: `${TITEL} Nord` });
  await expect(eintrag).toHaveCount(1);
  await seite.goto((await eintrag.locator(".aufgabe-titel").getAttribute("href"))!);
  await expect(seite.locator(".titel-eingabe")).toHaveValue(`${TITEL} Nord`);
  await expect(seite.locator(".kommentar__text")).toContainText("Bitte bis Freitag gegenlesen");
  await expect(seite.locator(".anhang-kachel:not(.anhang-feld)")).toContainText("messprotokoll.txt");

  // Die erwähnte Person (Person 01) sieht die Erwähnung im Posteingang
  const erwaehnt = await seiteFuer("mitarbeit");
  await erwaehnt.goto("/posteingang/");
  const meldung = erwaehnt.locator("main").getByText(`${TITEL} Nord`).first();
  await expect(meldung).toBeVisible();
});

test("Link teilen am PC: kopiert den Link und meldet es als Toast (#135)", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/1/");
  await seite.getByRole("button", { name: "Link teilen" }).first().click();
  await expect(seite.locator("#toasts .toast--erfolg", { hasText: "Link in die Zwischenablage kopiert" })).toBeVisible();
  await expect(seite.locator("#toasts .toast--fehler")).toHaveCount(0);
});

test("Projektliste: Filterleiste über Liste und Seitenleiste, Kopfzeilen auf einer Linie (#138)", async ({ seiteFuer }) => {
  // Breit genug, dass die Liste neben der Seitenleiste mit Kopfzeile bleibt (nicht kompakt)
  const seite = await seiteFuer("planer", { viewport: { width: 2200, height: 1000 } });
  await seite.goto("/projekte/1/");
  await seite.locator(".aufgabe-zeile .aufgabe-titel").first().click();
  const leiste = seite.locator("#seitenleiste");
  await expect(leiste.locator("#seitenleiste-inhalt")).toBeVisible();

  const box = async (selektor: string) => (await seite.locator(selektor).first().boundingBox())!;
  const liste = await box("#aufgaben-baum");
  const seitenleiste = await box("#seitenleiste");
  expect(Math.abs(liste.y - seitenleiste.y), "Oberkanten gleich").toBeLessThan(1);
  const listenkopf = await box("#aufgaben-baum .liste__kopf");
  const leistenkopf = await box(".seitenleiste__kopf");
  expect(Math.abs(listenkopf.y + listenkopf.height - (leistenkopf.y + leistenkopf.height)), "Trennlinien auf einer Linie")
    .toBeLessThan(1);

  // Filter ändern: Optionen bleiben offen, Anzahl zieht nach, Seitenleiste lädt nicht neu
  const inhalt = await leiste.locator("#seitenleiste-inhalt").elementHandle();
  // Filter im Projektkopf, die Optionen als Overlay: Liste und Seitenleiste bleiben, wo sie sind
  const filterKnopf = seite.getByRole("button", { name: "Filter" });
  expect((await filterKnopf.boundingBox())!.y, "Filter-Knopf im Kopf, über der Liste").toBeLessThan(liste.y - 40);
  await filterKnopf.click();
  const optionen = seite.locator("#projekt-filter");
  await expect(optionen).toBeVisible();
  expect((await box("#aufgaben-baum")).y, "Liste nicht verschoben").toBeCloseTo(liste.y, 0);
  await seite.keyboard.press("Escape");
  await expect(optionen).toBeHidden();
  await expect(filterKnopf).toBeFocused();
  await filterKnopf.click();
  await seite.locator(".seitenkopf h1").click();
  await expect(optionen, "Klick daneben schließt").toBeHidden();
  await filterKnopf.click();
  await optionen.getByRole("button", { name: "Alle", exact: true }).click();
  await expect(seite.locator("#projekt-filter-anzahl")).toHaveText("1");
  await expect(seite.locator("#projekt-filter-zuruecksetzen")).toContainText("Filter zurücksetzen");
  await expect(optionen.getByRole("button", { name: "Alle", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(optionen).toBeVisible();
  expect(await inhalt!.evaluate((el) => el.isConnected), "Seitenleiste nicht neu geladen").toBe(true);
  // Zweiter Filter behält den gewählten Status (verstecktes Feld nachgezogen)
  await optionen.getByRole("searchbox").fill("zzz-nichts");
  await optionen.getByRole("searchbox").press("Enter");
  await expect(seite).toHaveURL(/status=alle/);
  await expect(seite.locator("#projekt-filter-anzahl")).toHaveText("2");
});

test("Raum frei eintragen mit Vorschlägen, Admin führt Räume zusammen (#146)", async ({ seiteFuer }, info) => {
  const NEU = `Versuchsrinne ${info.retry + 1}`;
  const seite = await seiteFuer("planer");
  await seite.goto("/aufgaben/1/");
  const raum = seite.locator("#eingabe-raum");
  await raum.click();
  const liste = seite.locator(".vorschlaege__liste:not([hidden])");
  await expect(liste.getByRole("option").first(), "Vorschläge aus der Raumliste").toBeVisible();
  await raum.fill(NEU);
  await raum.press("Enter");
  await expect(seite.locator("#eingabe-raum")).toHaveValue(NEU);
  await ruhe(seite);
  await seite.reload();
  await expect(seite.locator("#eingabe-raum")).toHaveValue(NEU);

  // Admin führt den neuen Raum mit einem vorhandenen zusammen
  const admin = await seiteFuer("admin");
  await admin.goto("/einstellungen/listen/");
  const zeile = admin.locator("#liste-raum li", { hasText: NEU });
  await zeile.hover();
  await zeile.getByRole("button", { name: `${NEU} mit einem anderen Raum zusammenführen` }).click();
  const auswahl = admin.locator("#liste-raum select[name='ziel']");
  await expect(auswahl).toBeFocused();
  await eingesetzt(admin.locator("#liste-raum"));  // erst dann hört das Formular auf „change“
  const ziel = (await auswahl.locator("option").nth(1).textContent())!.trim();
  await auswahl.selectOption({ label: ziel });
  await expect(admin.locator("#liste-raum")).toContainText(`„${NEU}“ mit „${ziel}“ zusammenführen? 1 Aufgabe bekommt „${ziel}“.`);
  await admin.getByRole("button", { name: "Zusammenführen", exact: true }).click();
  await expect(admin.locator("#liste-raum li", { hasText: NEU })).toHaveCount(0);
  await seite.reload();
  await expect(seite.locator("#eingabe-raum")).toHaveValue(ziel);
});
