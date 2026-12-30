import {
  getCountries,
  getCountryCallingCode,
  parsePhoneNumberFromString,
  type CountryCode,
} from "libphonenumber-js/max";

export type { CountryCode };
const phoneRegions = getCountries();
const supported = new Set<string>(phoneRegions);
export const isPhoneRegion = (value: string): value is CountryCode =>
  supported.has(value);
export const callingCode = (region: CountryCode) =>
  "+" + getCountryCallingCode(region);

export function flag(region: CountryCode) {
  return [...region].map((c) => String.fromCodePoint(0x1f1e6 + c.charCodeAt(0) - 65)).join("");
}

/** Accept common presentation separators and Arabic/Persian digits, but not extensions or text. */
export function phoneInput(raw: string): string | undefined {
  const text = raw.normalize("NFKC").trim()
    .replace(/[\u0660-\u0669\u06f0-\u06f9]/g, (c) =>
      String(c.charCodeAt(0) - (c.charCodeAt(0) < 0x06f0 ? 0x0660 : 0x06f0)),
    );
  if (!/^[+0-9\s().-]+$/.test(text)) return;
  const digits = text.replace(/[\s().-]/g, "");
  if (!/^\+?[0-9]+$/.test(digits)) return;
  return digits.startsWith("00") ? "+" + digits.slice(2) : digits;
}

/** A pasted international number can suggest its own country; never edit the user's raw text. */
export function internationalRegion(raw: string): CountryCode | undefined {
  const text = phoneInput(raw);
  if (!text?.startsWith("+")) return;
  const phone = parsePhoneNumberFromString(text, { extract: false });
  return phone?.isPossible() ? phone.country : undefined;
}

export type PhoneResult =
  | { number: string }
  | { error: "country" | "number" | "mismatch" | "unsupported" };

/** libphonenumber's country-specific national-prefix rules preserve significant leading zeros. */
export function normalizeWhatsApp(raw: string, region: CountryCode | "", allowedRegions: ReadonlySet<string>): PhoneResult {
  const text = phoneInput(raw);
  if (!text) return { error: "number" };
  if (region && !allowedRegions.has(region)) return { error: "unsupported" };
  if (!region && !text.startsWith("+")) return { error: "country" };
  const phone = parsePhoneNumberFromString(text, {
    defaultCountry: region || undefined,
    extract: false,
  });
  if (!phone || !phone.isValid() || !/^\+[1-9][0-9]{6,14}$/.test(phone.number))
    return { error: "number" };
  if (!phone.country || !allowedRegions.has(phone.country))
    return { error: "unsupported" };
  if (region && getCountryCallingCode(region) !== phone.countryCallingCode)
    return { error: "mismatch" };
  // Shared calling codes (US/CA, GB and territories, etc.) are valid independently of residence.
  return { number: phone.number };
}
