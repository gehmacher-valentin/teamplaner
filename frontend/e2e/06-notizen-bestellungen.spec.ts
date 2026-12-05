// Ablauf 6: Notizen und Bestellungen je einmal anlegen, bearbeiten und wiederfinden.
import { editorBereit, expect, ruhe, test } from "./hilfen";

test("Notiz: anlegen, Text mit Markdown schreiben, über die Suche wiederfinden", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();

  const titel = seite.locator("#notiz-titel-eingabe");
  await titel.fill("Prüfplan Hebebühne");
  await titel.press("Tab");
  const editor = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await editor.click();
  await seite.keyboard.type("## Offene Punkte");
  await seite.keyboard.press("Enter");
  await seite.keyboard.type("Sichtprüfung Hydraulik vor dem Prüftermin");
  await seite.locator("body").click({ position: { x: 5, y: 5 } });
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);
  // Gespeichert wird laufend (gemeinsames Bearbeiten): warten, bis der Server den Text hat
  await expect.poll(async () => (await seite.request.get(seite.url())).text()).toContain("Sichtprüfung Hydraulik");

  // Nach dem Neuladen steht alles da, die Überschrift als Überschrift
  await seite.reload();
  await expect(seite.locator("#notiz-titel-eingabe")).toHaveValue("Prüfplan Hebebühne");
  const neuGeladen = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await expect(neuGeladen.locator("h2")).toHaveText("Offene Punkte");
  await expect(neuGeladen).toContainText("Sichtprüfung Hydraulik");

  // Wiederfinden über die Suche (Volltext)
  await seite.goto("/notizen/");
  await seite.locator("#notiz-suche").fill("Hydraulik");
  await seite.locator("#notiz-suche").press("Enter");
  await expect(seite.getByRole("link", { name: /Prüfplan Hebebühne/ }).first()).toBeVisible();

  // Persönliche Notizen sieht niemand sonst
  const andere = await seiteFuer("leitung");
  await andere.goto("/notizen/?q=Hydraulik");
  await expect(andere.getByRole("link", { name: /Prüfplan Hebebühne/ })).toHaveCount(0);
});

test("Eigene Dialoge statt Browser-Dialog: Link im Editor, Notiz löschen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  seite.on("dialog", (d) => {
    throw new Error(`Browser-Dialog aufgegangen: ${d.message()}`);
  });
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("Dialogprobe");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  const editor = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await editor.click();
  await editorBereit(seite);
  await seite.keyboard.type("Webseite");
  await seite.keyboard.press("Shift+Home");

  // Link: Adresse in der Link-Blase unter der Auswahl, kein Dialog
  await seite.getByRole("button", { name: "Link einfügen" }).click();
  const blase = seite.locator(".linkblase");
  const adresse = blase.getByRole("textbox", { name: "Adresse" });
  await expect(adresse).toBeFocused();
  await expect(adresse).toHaveValue("https://");
  await adresse.fill("https://boku.ac.at");
  await blase.getByRole("button", { name: "Übernehmen" }).click();
  await expect(adresse).toHaveCount(0);
  await expect(seite.getByRole("dialog")).toHaveCount(0);
  await expect(editor.locator('a[href="https://boku.ac.at"]')).toHaveText("Webseite");
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);

  // Löschen: Abbrechen lässt die Notiz stehen, Bestätigen löscht sie
  await seite.getByRole("button", { name: "Löschen", exact: true }).click();
  const frage = seite.getByRole("dialog", { name: "Notiz endgültig löschen?" });
  await expect(frage.getByRole("button", { name: "Abbrechen" })).toBeFocused();
  await frage.getByRole("button", { name: "Abbrechen" }).click();
  await expect(frage).toHaveCount(0);
  await expect(seite.locator("#notiz-titel-eingabe")).toHaveValue("Dialogprobe");

  await seite.getByRole("button", { name: "Löschen", exact: true }).click();
  await frage.getByRole("button", { name: "Löschen" }).click();
  await expect(seite).not.toHaveURL(/\/notizen\/\d+\/$/);
  await seite.goto("/notizen/?q=Dialogprobe");
  await expect(seite.getByRole("link", { name: /Dialogprobe/ })).toHaveCount(0);
});

test("Link-Blase: zeigen, öffnen, bearbeiten, entfernen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  seite.on("dialog", (d) => {
    throw new Error(`Browser-Dialog aufgegangen: ${d.message()}`);
  });
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("Linkprobe");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  const editor = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await editor.click();
  await editorBereit(seite);
  await seite.keyboard.type("Siehe Plan");
  for (let i = 0; i < 4; i++) await seite.keyboard.press("Shift+ArrowLeft");

  // Strg/⌘+K: Blase im Bearbeitungsmodus; Ziel auf derselben Seite, damit der neue Tab nichts von außen lädt
  const ziel = new URL("/notizen/", seite.url()).href;
  await seite.keyboard.press("ControlOrMeta+k");
  const blase = seite.locator(".linkblase");
  const adresse = blase.getByRole("textbox", { name: "Adresse" });
  await adresse.fill(ziel);
  await adresse.press("Enter");
  const link = editor.locator("a");
  await expect(link).toHaveAttribute("href", ziel);
  await expect(link).toHaveText("Plan");

  // Tastatur: Esc schließt (Fokus im Editor), Cursor in den Link zeigt sie wieder
  await expect(blase.locator(".linkblase__adresse")).toHaveText(ziel.replace(/^https?:\/\//, ""));
  await seite.keyboard.press("Escape");
  await expect(blase).toBeHidden();
  await expect(editor).toBeFocused();
  await seite.keyboard.press("ArrowLeft");
  await expect(blase).toBeVisible();
  await seite.keyboard.press("Home");
  await expect(blase).toBeHidden();

  // Maus: darüberfahren zeigt sie, „Öffnen“ öffnet einen neuen Tab
  await link.hover();
  await expect(blase).toBeVisible();
  const [tab] = await Promise.all([seite.context().waitForEvent("page"), blase.getByRole("link", { name: "Öffnen" }).click()]);
  await expect(tab).toHaveURL(ziel);
  await tab.close();

  // Strg/⌘+Klick öffnet direkt, ein normaler Klick setzt nur den Cursor
  const [tab2] = await Promise.all([seite.context().waitForEvent("page"), link.click({ modifiers: ["ControlOrMeta"] })]);
  await expect(tab2).toHaveURL(ziel);
  await tab2.close();
  await link.click();
  await expect(blase).toBeVisible();
  expect(seite.context().pages()).toHaveLength(1);

  // Bearbeiten: Esc bricht ab, Übernehmen setzt die Adresse und speichert
  await blase.getByRole("button", { name: "Link bearbeiten" }).click();
  await expect(adresse).toBeFocused();
  await expect(adresse).toHaveValue(ziel);
  await adresse.fill("https://example.com/x");
  await adresse.press("Escape");
  await expect(adresse).toHaveCount(0);
  await expect(link).toHaveAttribute("href", ziel);
  await blase.getByRole("button", { name: "Link bearbeiten" }).click();
  await adresse.fill("https://example.com/x");
  await blase.getByRole("button", { name: "Übernehmen" }).click();
  await expect(link).toHaveAttribute("href", "https://example.com/x");
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);
  await expect.poll(async () => (await seite.request.get(seite.url())).text()).toContain("[Plan](https://example.com/x)");

  // Entfernen
  await blase.getByRole("button", { name: "Link entfernen" }).click();
  await expect(editor.locator("a")).toHaveCount(0);
  await expect(editor).toHaveText("Siehe Plan");
  await expect(blase).toBeHidden();
});

test("Editor: Schriftfarbe, Marker und Überschrift bleiben nach dem Neuladen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("Farbprobe");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  const editor = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await editor.click();
  await editorBereit(seite);
  // Erst den Text, dann formatieren (Farben setzen sich sonst in der nächsten Zeile fort);
  // Wörter per Doppelklick auswählen, das ist stabiler als Pfeiltasten. Der Absatz ist so breit wie
  // der Editor: auf das Wort am Zeilenanfang klicken, nicht in die Mitte
  for (const [i, zeile] of ["Achtung", "wichtig", "Ablauf"].entries()) {
    if (i) await seite.keyboard.press("Enter");
    await seite.keyboard.type(zeile);
  }
  const wort = { position: { x: 12, y: 8 } };
  await seite.locator('.editor__leiste button[title="Überschrift 3"]').click();
  await editorBereit(seite);
  await editor.getByText("wichtig", { exact: true }).dblclick(wort);
  await seite.getByRole("button", { name: "Marker" }).click();
  await seite.getByRole("group", { name: "Marker" }).getByRole("button", { name: "Gelb" }).click();
  await editorBereit(seite);
  await editor.getByText("Achtung", { exact: true }).dblclick(wort);
  await seite.getByRole("button", { name: "Schriftfarbe" }).click();
  await seite.getByRole("group", { name: "Schriftfarbe" }).getByRole("button", { name: "Rot" }).click();
  await expect(editor.locator('span[data-farbe="rot"]')).toHaveText("Achtung");
  await expect(editor.locator('mark[data-farbe="gelb"]')).toHaveText("wichtig");
  await expect(editor.locator("h3")).toHaveText("Ablauf");
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);
  // Gespeichert wird laufend; im Textfeld der Seite steht das Markdown (HTML-maskiert)
  await expect.poll(async () => (await seite.request.get(seite.url())).text()).toMatch(/mark data-farbe=(&quot;|&#34;|")gelb/);

  // Die Knöpfe zeigen ihre Wirkung; nur die Farbauswahl ist ein Menü
  const leiste = seite.locator(".editor__leiste");
  await expect(leiste.locator('button[title="Fett"]')).toHaveCSS("font-weight", "700");
  await expect(leiste.locator('button[title="Kursiv"]')).toHaveCSS("font-style", "italic");
  for (const name of ["Aufzählung", "Nummerierte Liste", "Zitat", "Link einfügen"]) {
    await expect(leiste.getByRole("button", { name }).locator("svg")).toBeVisible();
  }
  await expect(leiste.locator("button[aria-haspopup]")).toHaveCount(2);

  await seite.reload();
  const neu = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await expect(neu.locator('span[data-farbe="rot"]')).toHaveText("Achtung");
  await expect(neu.locator('mark[data-farbe="gelb"]')).toHaveText("wichtig");
  await expect(neu.locator("h3")).toHaveText("Ablauf");
});

test("Editor: Zitat setzen und entfernen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/notizen/");
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("Zitatprobe");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  const editor = seite.locator("[data-editor='notiz-text'] [contenteditable='true']");
  await editor.click();
  await editorBereit(seite);
  await seite.keyboard.type("Laut Protokoll");
  const zitat = seite.locator(".editor__leiste").getByRole("button", { name: "Zitat" });
  await zitat.click();
  await expect(editor.locator("blockquote")).toHaveText("Laut Protokoll");
  await expect(zitat).toHaveAttribute("aria-pressed", "true");
  await expect(seite.locator("#notiz-text")).toHaveValue(/^> Laut Protokoll\s*$/);
  await zitat.click();
  await expect(editor.locator("blockquote")).toHaveCount(0);
  await expect(zitat).toHaveAttribute("aria-pressed", "false");
  await expect(seite.locator("#notiz-text")).toHaveValue(/^Laut Protokoll\s*$/);
});

test("Bestellung: Zeile anlegen, Status ändern, für alle sichtbar", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/bestellungen/");
  const neu = seite.locator(".bestellzeile--neu");
  await neu.locator("[name='neu-bedarf']").fill("Hydrauliköl HLP 46, 20 Liter");
  await neu.locator("[name='neu-lieferant']").fill("Lieferant Nord");
  await neu.getByRole("button", { name: "Zeile hinzufügen" }).click();

  const zeile = seite.locator("form.bestellzeile:not(.bestellzeile--neu)").filter({ has: seite.locator("textarea[name='bedarf']", { hasText: "Hydrauliköl HLP 46" }) });
  await expect(zeile).toHaveCount(1);
  await expect(neu.locator("[name='neu-bedarf']"), "Eingabezeile ist wieder leer").toHaveValue("");

  // Status direkt in der Zeile ändern
  const status = zeile.locator("select[name='status']");
  const werte = await status.locator("option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value));
  await status.selectOption(werte[1]);
  await ruhe(seite);
  await expect(zeile.locator("select[name='status']")).toHaveValue(werte[1]);

  // Eine Liste für alle: auch die Mitarbeiter:in sieht die Zeile mit dem neuen Status
  const andere = await seiteFuer("mitarbeit");
  await andere.goto("/bestellungen/");
  const dort = andere.locator(".bestellzeile").filter({ hasText: "Hydrauliköl HLP 46" });
  await expect(dort).toHaveCount(1);
});

test("Neue Notiz: Titel vor dem Laden des Skripts getippt legt sie trotzdem an", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/notizen/");
  // Langsame Verbindung: das Skript kommt erst, nachdem der Titel getippt und verlassen ist
  await seite.route("**/static/dist/main*.js", async (route) => {
    await new Promise((fertig) => setTimeout(fertig, 1500));
    await route.continue();
  });
  await seite.getByRole("link", { name: "Neue Notiz" }).click();
  await seite.locator("#notiz-titel-eingabe").fill("Vor dem Skript");
  await seite.locator("#notiz-titel-eingabe").press("Tab");
  await expect(seite).toHaveURL(/\/notizen\/\d+\/$/);
  await seite.reload();
  await expect(seite.locator("#notiz-titel-eingabe")).toHaveValue("Vor dem Skript");
});
