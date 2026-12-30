import { test } from "node:test";
import assert from "node:assert/strict";
import { callingCode, internationalRegion, isPhoneRegion, normalizeWhatsApp, type CountryCode } from "./phone.ts";

const listed = "MA DZ TN LY EG MR PS JO LB SY IQ SA AE QA KW BH OM YE FR ES IT BE NL DE PT GB IE CH AT LU SE NO DK FI PL GR US CA BR AU NZ TR IN CN JP KR MY ID".split(" ");
const allowed = new Set(listed);
const normalize = (raw: string, region: CountryCode | "") => normalizeWhatsApp(raw, region, allowed);

test("all residence countries have a calling code, including shared codes", () => {
  for (const country of listed) {
    assert.ok(isPhoneRegion(country), country);
    if (isPhoneRegion(country)) assert.match(callingCode(country), /^\+[1-9][0-9]{0,2}$/);
  }
  assert.equal(callingCode("US"), "+1");
  assert.equal(callingCode("CA"), "+1");
  assert.equal(callingCode("MA"), "+212");
});
test("normalizes country-specific local trunk digits without losing Italian significant zero", () => {
  for (const [region, raw, expected] of [
    ["MA", "0612345678", "+212612345678"],
    ["FR", "06 12 34 56 78", "+33612345678"],
    ["GB", "(020) 7946 0958", "+442079460958"],
    ["IT", "02 12345678", "+390212345678"],
    ["US", "202-555-0123", "+12025550123"],
    ["CA", "416 555 0123", "+14165550123"],
    ["MA", "٠٦١٢٣٤٥٦٧٨", "+212612345678"],
    ["MA", "۰۶۱۲۳۴۵۶۷۸", "+212612345678"],
  ] as const) assert.deepEqual(normalize(raw, region), { number: expected }, raw);
});
test("pasted international numbers never duplicate the calling code", () => {
  assert.deepEqual(normalize("+212 612-345-678", "MA"), { number: "+212612345678" });
  assert.deepEqual(normalize("0039 02 12345678", "IT"), { number: "+390212345678" });
  assert.deepEqual(normalize("+1 416 555 0123", "US"), { number: "+14165550123" });
  assert.deepEqual(normalize("+212600000000", ""), { number: "+212600000000" });
  assert.equal(internationalRegion("+212600000000"), "MA");
  assert.equal(internationalRegion("+1 416 555 0123"), "CA");
});
test("rejects missing region, mismatched code, impossible number and extensions", () => {
  assert.deepEqual(normalize("0612345678", ""), { error: "country" });
  assert.deepEqual(normalize("+33612345678", "MA"), { error: "mismatch" });
  assert.deepEqual(normalize("+420601123456", ""), { error: "unsupported" });
  assert.deepEqual(normalize("+420601123456", "MA"), { error: "unsupported" });
  assert.deepEqual(normalize("601123456", "CZ"), { error: "unsupported" });
  for (const raw of ["+21212", "+99912345678", "+212612345678 ext 2", "+212612345678;ext=2", "+212+212612345678", "abc0612345678"])
    assert.deepEqual(normalize(raw, "MA"), { error: "number" }, raw);
});
