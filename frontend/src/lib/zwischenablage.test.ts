// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { kopieren } from "./zwischenablage";

function clipboard(wert: unknown) {
  Object.defineProperty(navigator, "clipboard", { value: wert, configurable: true });
}

afterEach(() => {
  clipboard(undefined);
  vi.restoreAllMocks();
  document.body.innerHTML = "";
});

describe("In die Zwischenablage kopieren (#135)", () => {
  it("nimmt die Clipboard-API, wenn es sie gibt", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    clipboard({ writeText });
    expect(await kopieren("https://tagora.example/aufgaben/1/")).toBe(true);
    expect(writeText).toHaveBeenCalledWith("https://tagora.example/aufgaben/1/");
  });

  it("ohne Clipboard-API (HTTP, LAN-Adresse) über ein verstecktes Textfeld", async () => {
    const befehl = vi.fn().mockReturnValue(true);
    document.execCommand = befehl;
    expect(await kopieren("https://tagora.example/aufgaben/2/")).toBe(true);
    expect(befehl).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).toBeNull(); // wieder entfernt
  });

  it("abgelehntes writeText fällt auf das Textfeld zurück", async () => {
    clipboard({ writeText: vi.fn().mockRejectedValue(new Error("NotAllowedError")) });
    document.execCommand = vi.fn().mockReturnValue(true);
    expect(await kopieren("x")).toBe(true);
  });

  it("meldet, wenn beides scheitert, und gibt den Fokus zurück", async () => {
    document.body.innerHTML = '<button type="button">Teilen</button>';
    const knopf = document.querySelector("button")!;
    knopf.focus();
    document.execCommand = vi.fn().mockReturnValue(false);
    expect(await kopieren("x")).toBe(false);
    expect(document.activeElement).toBe(knopf);
  });
});
