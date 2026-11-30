import { randomBytes } from "node:crypto";
import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
const { open, safeEqual, seal } = await import("../server/crypto");

describe("session crypto", () => {
  const key = randomBytes(32);
  it("round-trips and binds to the session id", () => {
    const sealed = seal('{"accessToken":"t"}', key, "sid-1");
    expect(open(sealed, key, "sid-1")).toBe('{"accessToken":"t"}');
    expect(() => open(sealed, key, "sid-2")).toThrow();
    expect(() => open(sealed, randomBytes(32), "sid-1")).toThrow();
  });
  it("compares in constant time", () => {
    expect(safeEqual("abc", "abc")).toBe(true);
    expect(safeEqual("abc", "abd")).toBe(false);
    expect(safeEqual("abc", "abcd")).toBe(false);
  });
});
