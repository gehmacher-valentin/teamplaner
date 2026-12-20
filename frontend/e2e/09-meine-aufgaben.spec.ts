// Ablauf 9: Meine Aufgaben. Abgehakte Aufgaben bleiben 5 s sichtbar und lassen sich zurücknehmen, die
// Folgeaufgabe einer wiederkehrenden Aufgabe erscheint erst danach; dasselbe in der Projektliste.
// Betreute Platzhalter: Auswahl bei „Eingeteilt“, „Platzhaltern zugewiesen“ breit als dritte Spalte,
// schmaler im Wechsel per Umschalter. Mehrere Einteilungen eines Tages stehen nebeneinander.
// Den Nachlauf überspringt die Uhr von Playwright (clock.runFor), statt ihn abzuwarten.
import { expect, HANDY, ruhe, test } from "./hilfen";

const NACHLAUF = 5000;

test("Abhaken: bleibt 5 s sichtbar, Folgeaufgabe erst danach", async ({ seiteFuer }) => {
  const seite = await seiteFuer("mitarbeit");
  await seite.clock.install();
  await seite.goto("/meine-aufgaben/");
  const zeilen = seite.locator("#karte-mir .zugewiesen__zeile", { hasText: "Wochencheck Hebebühne" });
  await expect(zeilen).toHaveCount(1);
  const zaehler = seite.locator("#karte-mir [data-zaehler]");
  const vorher = Number(await zaehler.textContent());

  await zeilen.getByRole("button", { name: /Als erledigt markieren/ }).click();
  const erledigt = zeilen.first();
  await expect(erledigt).toHaveClass(/zugewiesen__zeile--erledigt/);
  await expect(erledigt.getByRole("button", { name: /Als offen markieren/ })).toBeVisible();
  await expect(seite.getByText("Nächster Termin angelegt: Wochencheck Hebebühne")).toBeVisible();
  // Die Folgeaufgabe steht noch nicht in der Liste: ein schneller zweiter Klick träfe sonst sie
  await expect(zeilen).toHaveCount(1);
  await expect(zaehler).toHaveText(String(vorher - 1));

  await seite.clock.runFor(NACHLAUF - 500);
  await expect(erledigt, "kurz vor Ablauf noch da").toHaveClass(/zugewiesen__zeile--erledigt/);
  await seite.clock.runFor(1000);
  await expect(seite.locator("#karte-mir .zugewiesen__zeile--erledigt")).toHaveCount(0);
  await expect(zeilen, "Folgeaufgabe nach Ablauf").toHaveCount(1);
  await expect(zeilen.first().getByRole("button", { name: /Als erledigt markieren/ })).toBeVisible();
  await expect(zaehler).toHaveText(String(vorher));
});

test("Abhaken: innerhalb von 5 s rückgängig, Aufgabe bleibt offen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("mitarbeit");
  await seite.clock.install();
  await seite.goto("/meine-aufgaben/");
  const zeile = seite.locator("#karte-mir .zugewiesen__zeile", { hasText: "Regal Lager" });
  await zeile.getByRole("button", { name: /Als erledigt markieren/ }).click();
  await expect(zeile).toHaveClass(/zugewiesen__zeile--erledigt/);
  await zeile.getByRole("button", { name: /Als offen markieren/ }).click();
  await expect(zeile).not.toHaveClass(/zugewiesen__zeile--erledigt/);
  await seite.clock.runFor(NACHLAUF + 500);
  await ruhe(seite);
  await expect(zeile).toBeVisible();
  await seite.reload();
  await expect(seite.locator("#karte-mir .zugewiesen__zeile", { hasText: "Regal Lager" })).toBeVisible();
});

test("Projektliste: abgehakte Aufgabe bleibt 5 s, dann ausgeblendet (Filter „Offen“)", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.clock.install();
  await seite.goto("/projekte/");
  await seite.getByRole("link", { name: "Prototyp Förderband" }).first().click();
  await ruhe(seite);
  const zeile = seite.locator(".aufgabe-zeile", { hasText: "Steuerung verdrahten" });
  await expect(zeile).toBeVisible();
  await zeile.getByRole("button", { name: /Als erledigt markieren: Steuerung verdrahten/ }).click();
  await expect(zeile.getByRole("button", { name: /Als offen markieren/ })).toBeVisible();
  await seite.clock.runFor(NACHLAUF - 500);
  await expect(zeile, "kurz vor Ablauf noch sichtbar").toBeVisible();
  await seite.clock.runFor(1000);
  await expect(zeile).toHaveCount(0);
});

test("Platzhalter: Auswahl bei „Eingeteilt“, Spalten und Umschalter je Breite", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.goto("/meine-aufgaben/");
  const eingeteilt = seite.locator("#karte-eingeteilt");
  // Zwei Einteilungen am selben Tag nebeneinander (Demodaten: nächste Woche Mi/Do der Planerin)
  const kacheln = eingeteilt.locator(".tageskacheln").filter({ has: seite.locator(".tageskarte + .tageskarte") }).first();
  const [links, rechts] = await kacheln.locator(".tageskarte").evaluateAll((k) => k.map((e) => e.getBoundingClientRect().top));
  expect(Math.abs(links - rechts), "Kacheln in einer Zeile").toBeLessThan(2);

  // Breit: drei Spalten, kein Umschalter
  await expect(seite.getByRole("heading", { name: "Platzhaltern zugewiesen" })).toBeVisible();
  await expect(seite.locator("#karte-platzhalter")).toContainText("Bohrungen Rahmen");
  await expect(seite.locator("#karte-platzhalter")).toContainText("Prüfprotokolle ablegen");
  await expect(seite.locator(".meine-umschalter").first()).toBeHidden();

  // Filter auf einen Platzhalter
  await seite.locator("#platzhalter-filter").selectOption({ label: "Leihkraft Prüfung" });
  await expect(seite).toHaveURL(/platzhalter=\d+/);
  await expect(seite.locator("#karte-platzhalter")).not.toContainText("Bohrungen Rahmen");
  await expect(seite.locator("#karte-platzhalter")).toContainText("Prüfprotokolle ablegen");

  // Eingeteilt für einen Platzhalter, mit Abwesenheit
  await seite.locator("#eingeteilt-wahl").selectOption({ label: "Aushilfe Montage" });
  await expect(seite).toHaveURL(/eingeteilt=\d+/);
  await expect(seite.locator("#karte-eingeteilt")).toContainText("Abwesend");
  await expect(seite.locator("#karte-eingeteilt")).toContainText("Bohrungen Rahmen");
  await expect(seite.locator("#karte-eingeteilt")).toContainText("Lager aufräumen");
  await expect(seite).toHaveURL(/platzhalter=\d+/); // Filter bleibt erhalten

  // Mittel: zwei Spalten, Umschalter statt dritter Spalte. Der Filter hat „Platzhaltern zugewiesen“ gewählt
  await seite.setViewportSize({ width: 1280, height: 900 });
  await expect(seite).toHaveURL(/zugewiesen=platzhalter/);
  await expect(seite.locator("#karte-platzhalter .meine-umschalter")).toBeVisible();
  await expect(seite.locator("#karte-mir")).toBeHidden();
  await seite.locator("#karte-platzhalter .meine-umschalter").getByRole("link", { name: "Mir zugewiesen" }).click();
  await expect(seite).not.toHaveURL(/zugewiesen=platzhalter/);
  await expect(seite.locator("#karte-mir")).toBeVisible();
  await expect(seite.locator("#karte-platzhalter")).toBeHidden();
  await seite.locator("#karte-mir .meine-umschalter").getByRole("link", { name: "Platzhaltern zugewiesen" }).click();
  await expect(seite).toHaveURL(/zugewiesen=platzhalter/);
  await expect(seite.locator("#karte-platzhalter")).toBeVisible();
  await expect(seite.locator("#eingeteilt-wahl")).toHaveValue(/\d+/); // Auswahl bei „Eingeteilt“ bleibt
  await ruhe(seite);
});

test("Platzhalter am Handy: untereinander, ohne waagrechtes Scrollen", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer", HANDY);
  await seite.goto("/meine-aufgaben/?zugewiesen=platzhalter");
  await expect(seite.locator("#eingeteilt-wahl")).toBeVisible();
  await expect(seite.locator("#karte-platzhalter .meine-umschalter")).toBeVisible();
  await expect(seite.locator("#karte-platzhalter")).toContainText("Bohrungen Rahmen");
  const breite = await seite.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(breite, "kein waagrechtes Scrollen").toBeLessThanOrEqual(0);
});

test("To-do-Liste: anlegen, überfällig, abhaken und einblenden, Platz je Breite (#147)", async ({ seiteFuer }) => {
  const seite = await seiteFuer("planer");
  await seite.clock.install();
  await seite.goto("/meine-aufgaben/");
  const karte = seite.locator("#karte-todo");
  // Breit mit betreuten Platzhaltern: dritte Spalte, direkt unter „Platzhaltern zugewiesen“
  const oben = (await seite.locator("#karte-platzhalter").boundingBox())!;
  const todo = (await karte.boundingBox())!;
  expect(Math.abs(todo.x - oben.x), "gleiche Spalte").toBeLessThan(1);
  expect(todo.y - (oben.y + oben.height), "direkt darunter").toBeLessThan(20);

  // Anlegen: Enter legt an, Fokus bleibt im Feld; mit Datum in der Vergangenheit rot
  const neu = karte.getByPlaceholder("+ To-do hinzufügen");
  await neu.fill("Akku-Schrauber laden");
  await neu.press("Enter");
  await expect(karte.locator(".todo__zeile input[name='wert'][value='Akku-Schrauber laden']")).toHaveCount(1);
  await expect(karte.getByPlaceholder("+ To-do hinzufügen")).toBeFocused();
  await karte.getByPlaceholder("+ To-do hinzufügen").fill("Prüfbericht abgeben");
  await karte.getByLabel("Datum (optional)").fill("2020-01-15");
  await karte.getByRole("button", { name: "Hinzufügen" }).click();
  const alt = karte.locator(".todo__zeile", { has: seite.locator(".todo__titel input[value='Prüfbericht abgeben']") });
  await expect(alt.locator(".faellig--ueberfaellig")).toHaveCount(1);
  await expect(karte.locator("#todo-zaehler")).toHaveText("2");

  // Abhaken: bleibt 5 s, dann weg; „Abgeschlossene einblenden“ zeigt es durchgestrichen
  await alt.getByRole("button", { name: /Als erledigt markieren/ }).click();
  await expect(alt).toHaveClass(/todo__zeile--erledigt/);
  await seite.clock.runFor(NACHLAUF + 500);
  await expect(alt).toHaveCount(0);
  await expect(karte.locator("#todo-zaehler")).toHaveText("1");
  await seite.reload();
  await seite.locator("#karte-todo").getByRole("link", { name: "Abgeschlossene einblenden (1)" }).click();
  await expect(seite).toHaveURL(/todos=alle/);
  const erledigt = seite.locator("#karte-todo .todo__zeile--erledigt");
  await expect(erledigt.locator(".todo__titel input[name='wert']")).toHaveValue("Prüfbericht abgeben");
  await expect(erledigt.locator(".faellig--ueberfaellig"), "abgehakt nicht mehr rot").toHaveCount(0);

  // Mittel (Umschalter): sichtbar in beiden Zuständen
  await seite.setViewportSize({ width: 1280, height: 900 });
  await expect(seite.locator("#karte-todo")).toBeVisible();
  await seite.locator("#karte-mir .meine-umschalter").getByRole("link", { name: "Platzhaltern zugewiesen" }).click();
  await expect(seite).toHaveURL(/zugewiesen=platzhalter/);
  await expect(seite.locator("#karte-mir")).toBeHidden();
  await expect(seite.locator("#karte-todo")).toBeVisible();
});

test("To-do-Liste ohne Platzhalter: unter „Mir zugewiesen“ (#147)", async ({ seiteFuer }) => {
  const seite = await seiteFuer("mitarbeit");
  await seite.goto("/meine-aufgaben/");
  const mir = (await seite.locator(".meine-raster__mir").boundingBox())!;
  const todo = (await seite.locator("#karte-todo").boundingBox())!;
  expect(Math.abs(todo.x - mir.x), "gleiche Spalte").toBeLessThan(1);
  expect(todo.y - (mir.y + mir.height), "direkt darunter").toBeLessThan(20);
});
