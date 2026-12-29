// Offline integration test. Run from the repository root with Node 22+ and npm ci.
const assert = require("node:assert/strict");
const { build } = require("esbuild");
const { spawnSync } = require("node:child_process");

async function test() {
  const bundled = await build({
    entryPoints: ["cloudflare/worker.ts"], bundle: true, write: false,
    platform: "node", format: "cjs", external: ["@cloudflare/containers"],
  });
  const module = { exports: {} };
  const containers = {
    Container: class {}, ContainerProxy: class {},
    getContainer: () => ({ fetch: request => request }),
  };
  const env = {
    SECRET_KEY: "local-fixture", DATABASE_URL: "unused",
    FEEDBACK_TURNSTILE_SITE_KEY: "public-fixture",
    FEEDBACK_TURNSTILE_SECRET_KEY: "private-fixture",
  };
  const host = "www.minaretclass.com";
  const endpoint = "https://" + host + "/ar/feedback/";
  const success = { success: true, hostname: host, action: "feedback" };
  let calls = 0, verdict;
  async function siteverify(url, init) {
    assert.equal(url, "https://challenges.cloudflare.com/turnstile/v0/siteverify");
    assert.equal(init.body.get("secret"), env.FEEDBACK_TURNSTILE_SECRET_KEY);
    assert.deepEqual(init.body.getAll("response"), ["opaque+/="]);
    calls++;
    return Response.json(verdict);
  }
  new Function("module", "require", "fetch", bundled.outputFiles[0].text)(
    module, () => containers, siteverify,
  );
  const checks = [];
  const one = ["opaque+/="];
  for (const [tokens, result, expected, count] of [
    [[], success, false, 0], [[""], success, false, 0],
    [[...one, ...one], success, false, 0], [["x".repeat(2049)], success, false, 0],
    [one, success, true, 1],
    [one, {success: false, "error-codes": ["timeout-or-duplicate"]}, false, 1],
    [one, {...success, action: "other"}, false, 1],
    [one, {...success, hostname: "other.invalid"}, false, 1],
    [one, {success: false, "error-codes": ["invalid-input-secret"]}, false, 1],
  ]) {
    calls = 0;
    verdict = result;
    const body = new URLSearchParams({message: "اختبار"});
    for (const token of tokens) body.append("cf-turnstile-response", token);
    const request = new Request(endpoint, {method: "POST", body,
      headers: {"X-Academy-Feedback": "forged"}});
    const proxy = await module.exports.default.fetch(request, env);
    assert.equal(calls, count);
    assert.equal(await proxy.text(), body.toString());
    checks.push([body.toString(), proxy.headers.get("X-Academy-Feedback"), expected]);
  }
  // Feed actual Worker envelopes into Django without a database or mail transport.
  const python = spawnSync(process.env.PYTHON || "python", ["-c", `
import json, sys, django
django.setup()
from academy.cloud import Edge
from django.test import RequestFactory, override_settings
from school.feedback import verify_turnstile
with override_settings(FEEDBACK_TURNSTILE_EDGE=True, SECRET_KEY="local-fixture"):
    for body, header, expected in json.load(sys.stdin):
        req = RequestFactory().post("/ar/feedback/", body, content_type="application/x-www-form-urlencoded",
            HTTP_X_ACADEMY_FEEDBACK=header, HTTP_X_ACADEMY_HOST="www.minaretclass.com")
        assert Edge(verify_turnstile)(req) is expected
`], {input: JSON.stringify(checks), encoding: "utf8",
      env: {...process.env, DEV:"1", DJANGO_SETTINGS_MODULE:"academy.settings"}});
  assert.equal(python.status, 0, python.stderr);
  console.log(checks.length, "Worker → Edge → Django checks passed");
}
test().catch(error => { console.error(error); process.exitCode = 1; });
