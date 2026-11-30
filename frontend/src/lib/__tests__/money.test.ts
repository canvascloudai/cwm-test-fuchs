import { describe, expect, it } from "vitest";
import { formatMoney, parseMoney } from "../money";

describe("money", () => {
  it("parses into micros without floats", () => {
    expect(parseMoney("12.5", "EUR")).toBe(12_500_000n);
    expect(parseMoney("0.07", "EUR")).toBe(70_000n);
    expect(parseMoney("1000", "JPY")).toBe(1_000_000_000n);
    expect(parseMoney("1,25", "EUR")).toBe(1_250_000n);
  });
  it("rejects too many decimals and junk", () => {
    expect(() => parseMoney("1.234", "EUR")).toThrow();
    expect(() => parseMoney("1.5", "JPY")).toThrow();
    expect(() => parseMoney("-1", "EUR")).toThrow();
    expect(() => parseMoney("1e9", "EUR")).toThrow();
  });
  it("formats beyond 2^53 exactly", () => {
    expect(formatMoney("9007199254740993000000", "EUR")).toBe("9,007,199,254,740,993.00 EUR");
    expect(formatMoney(1_234_567n, "EUR")).toBe("1.23 EUR");
    expect(formatMoney("2000000", "KWD")).toBe("2.000 KWD");
  });
});
