// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FIGUREN, feiern, naechsteFigur } from "./feiern";

const einhorn = vi.hoisted(() => ({ einhornFliegen: vi.fn() }));
vi.mock("./feiern/einhorn", () => einhorn);

describe("naechsteFigur", () => {
  const namen = FIGUREN.map((f) => f.name);

  it("wählt nie dieselbe Figur wie zuletzt", () => {
    for (const letzte of namen) {
      for (const z of [0, 0.2, 0.5, 0.8, 0.999999]) {
        expect(naechsteFigur(namen, letzte, () => z)).not.toBe(letzte);
      }
    }
  });

  it("erreicht jede andere Figur", () => {
    const gesehen = new Set<string>();
    for (let i = 0; i < 1000; i += 1) gesehen.add(naechsteFigur(namen, "rakete", () => i / 1000));
    expect([...gesehen].sort()).toEqual(namen.filter((n) => n !== "rakete").sort());
  });

  it("ohne vorherige Figur ist jede möglich, auch bei Zufall nahe 1", () => {
    expect(naechsteFigur(namen, null, () => 0)).toBe(namen[0]);
    expect(naechsteFigur(namen, null, () => 0.9999999)).toBe(namen[namen.length - 1]);
  });

  it("eine einzige Figur darf sich wiederholen", () => {
    expect(naechsteFigur(["rakete"], "rakete", () => 0.5)).toBe("rakete");
  });
});

describe("FIGUREN", () => {
  it("enthält die gewünschte Auswahl, jede mit Grafik außer dem Einhorn", () => {
    expect(FIGUREN.map((f) => f.name)).toEqual([
      "einhorn", "rakete", "ufo", "kaenguru", "trex", "flamingo", "otter", "lama", "geist", "partygesicht", "pinata",
    ]);
    for (const f of FIGUREN) expect(Boolean(f.bild), f.name).toBe(f.name !== "einhorn");
  });
});

describe("feiern bei „Bewegung reduzieren“", () => {
  beforeEach(() => {
    // Systemeinstellung „Bewegung reduzieren“ an; jsdom kennt matchMedia und decode() nicht
    window.matchMedia = vi.fn().mockImplementation((abfrage: string) => ({
      matches: abfrage.includes("reduce"), media: abfrage, addEventListener: vi.fn(), removeEventListener: vi.fn(),
    }));
    HTMLImageElement.prototype.decode = () => Promise.resolve();
    window.sessionStorage.clear();
  });
  afterEach(() => {
    document.querySelectorAll(".feier").forEach((e) => e.remove());
    vi.restoreAllMocks();
    einhorn.einhornFliegen.mockClear();
  });

  it("spielt die volle Animation mit Flug und Konfetti", async () => {
    feiern("rakete");
    await vi.waitFor(() => expect(document.querySelector(".feier")).not.toBeNull());
    const huelle = document.querySelector(".feier")!;
    expect(huelle.className).toBe("feier feier--rakete");
    expect(huelle.querySelectorAll(".feier__konfetti").length).toBeGreaterThan(0);
  });

  it("das Einhorn ist auswählbar", async () => {
    vi.spyOn(Math, "random").mockReturnValue(0);
    feiern();
    await vi.waitFor(() => expect(einhorn.einhornFliegen).toHaveBeenCalledOnce());
    expect(window.sessionStorage.getItem("teamplaner-letzte-feier")).toBe("einhorn");
  });
});
