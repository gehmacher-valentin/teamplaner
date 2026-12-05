import { describe, expect, it, vi } from "vitest";
import { wechselMelden } from "./aktualisierung";

describe("Hinweis auf eine neue Version", () => {
  it("meldet den Wechsel zu einem neuen Service Worker genau einmal", () => {
    const melden = vi.fn();
    const wechsel = wechselMelden(true, melden);
    wechsel();
    wechsel();
    expect(melden).toHaveBeenCalledTimes(1);
  });

  it("schweigt, wenn eine Seite ohne Service Worker zum ersten Mal übernommen wird", () => {
    const melden = vi.fn();
    const wechsel = wechselMelden(false, melden);
    wechsel(); // erste Übernahme nach der Installation
    expect(melden).not.toHaveBeenCalled();
    wechsel(); // späteres Update
    expect(melden).toHaveBeenCalledTimes(1);
  });
});
