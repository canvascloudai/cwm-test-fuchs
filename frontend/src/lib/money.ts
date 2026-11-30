/** Money is BIGINT micros on the wire as strings (ADR-0008). Never use floats. */

const MICROS = 1_000_000n;

// ISO 4217 minor-unit exponents that differ from 2.
const EXPONENT: Record<string, number> = { JPY: 0, KRW: 0, HUF: 2, CLP: 0, ISK: 0, BHD: 3, KWD: 3, OMR: 3, TND: 3, JOD: 3 };

export function exponent(currency: string): number {
  return EXPONENT[currency] ?? 2;
}

/** "12.5" → 12500000n (rejects more decimals than the currency allows). */
export function parseMoney(input: string, currency: string): bigint {
  const value = input.trim().replace(",", ".");
  const match = /^(\d{1,15})(?:\.(\d+))?$/.exec(value);
  if (!match) throw new Error("invalid amount");
  const whole = match[1] ?? "0";
  const fraction = match[2] ?? "";
  if (fraction.length > exponent(currency)) throw new Error(`at most ${exponent(currency)} decimals for ${currency}`);
  return BigInt(whole) * MICROS + BigInt(fraction.padEnd(6, "0"));
}

export function formatMoney(micros: string | bigint, currency: string, locale = "en"): string {
  const value = typeof micros === "bigint" ? micros : BigInt(micros);
  const digits = exponent(currency);
  const negative = value < 0n;
  const abs = negative ? -value : value;
  const whole = abs / MICROS;
  const fraction = (abs % MICROS).toString().padStart(6, "0").slice(0, digits);
  const grouped = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(whole);
  const sep = new Intl.NumberFormat(locale).formatToParts(1.1).find((p) => p.type === "decimal")?.value ?? ".";
  return `${negative ? "-" : ""}${grouped}${digits ? sep + fraction : ""} ${currency}`;
}
