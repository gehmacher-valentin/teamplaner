import { describe, expect, it } from "vitest";
import { anleitungNoetig } from "./installieren";

describe("Eintrag „App installieren“: Anleitung", () => {
  it("nur auf iPhone und iPad im Browser über HTTPS", () => {
    expect(anleitungNoetig({ sicher: true, ios: true, app: false })).toBe(true);
    expect(anleitungNoetig({ sicher: true, ios: true, app: true })).toBe(false);
    expect(anleitungNoetig({ sicher: false, ios: true, app: false })).toBe(false);
    expect(anleitungNoetig({ sicher: true, ios: false, app: false })).toBe(false);
  });
});
