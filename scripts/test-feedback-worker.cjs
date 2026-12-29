// Offline integration test. Run from the repository root with Node 22+ and npm ci.
const assert = require("node:assert/strict");
const { Miniflare, convertV4MiniflareOptions } = require("miniflare");
const { build } = require("esbuild");
const { spawnSync } = require("node:child_process");

async function test() {
  const bundled = await build({
    entryPoints: ["cloudflare/worker.ts"],
    bundle: true,
    write: false,
    platform: "browser",
    format: "esm",
    plugins: [
      {
        name: "offline-container",
        setup(builder) {
          builder.onResolve({ filter: /^@cloudflare\/containers$/ }, () => ({
            path: "container",
            namespace: "fixture",
          }));
          builder.onLoad({ filter: /.*/, namespace: "fixture" }, () => ({
            contents: `
          export class Container {}
          export class ContainerProxy {}
          export function getContainer() {
            return {fetch: async request => Response.json([
              await request.text(), request.headers.get("X-Academy-Feedback")
            ])};
          }
        `,
          }));
        },
      },
    ],
  });
  const env = {
    SECRET_KEY: "local-fixture",
    DATABASE_URL: "unused",
    FEEDBACK_TURNSTILE_SITE_KEY: "public-fixture",
    FEEDBACK_TURNSTILE_SECRET_KEY: "private-fixture",
  };
  const host = "www.minaretclass.com";
  const endpoint = "https://" + host + "/ar/feedback/";
  const success = { success: true, hostname: host, action: "feedback" };
  let verdict;
  const calls = [];
  // Keep the real workerd fetch implementation, including redirect validation.
  // Only intercept outbound traffic after workerd has constructed its request.
  const mf = new Miniflare(
    await convertV4MiniflareOptions({
      workers: [
        {
          name: "feedback",
          modules: true,
          compatibilityDate: "2026-06-01",
          script: bundled.outputFiles[0].text,
          bindings: env,
          outboundService: async (request) => {
            calls.push([
              request.url,
              request.method,
              request.headers.get("content-type"),
              await request.text(),
            ]);
            if (verdict === "slow") {
              await new Promise((resolve) => setTimeout(resolve, 9000));
              return Response.json(success);
            }
            if (verdict === "redirect")
              return Response.redirect("https://other.invalid/", 307);
            if (verdict === "bad-json") return new Response("invalid");
            if (verdict === "http") return new Response(null, { status: 503 });
            return Response.json(verdict);
          },
        },
      ],
    }),
  );
  const checks = [];
  const one = ["opaque+/="];
  try {
    for (const [tokens, result, expected, count] of [
      [[], success, false, 0],
      [[""], success, false, 0],
      [[...one, ...one], success, false, 0],
      [["x".repeat(2049)], success, false, 0],
      [one, success, true, 1],
      [one, "redirect", false, 1],
      [one, "bad-json", false, 1],
      [one, "http", false, 1],
      [one, "slow", false, 1],
      [one, { ...success, success: "true" }, false, 1],
      [
        one,
        { success: false, "error-codes": ["timeout-or-duplicate"] },
        false,
        1,
      ],
      [one, { ...success, action: "other" }, false, 1],
      [one, { ...success, hostname: "other.invalid" }, false, 1],
      [
        one,
        { success: false, "error-codes": ["invalid-input-secret"] },
        false,
        1,
      ],
    ]) {
      calls.length = 0;
      verdict = result;
      const body = new URLSearchParams({ message: "اختبار" });
      for (const token of tokens) body.append("cf-turnstile-response", token);
      const response = await mf.dispatchFetch(endpoint, {
        method: "POST",
        body: body.toString(),
        headers: {
          "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
          "X-Academy-Feedback": "forged",
        },
      });
      assert.equal(response.status, 200);
      assert.equal(calls.length, count);
      if (count)
        assert.deepEqual(calls[0], [
          "https://challenges.cloudflare.com/turnstile/v0/siteverify",
          "POST",
          "application/json",
          JSON.stringify({
            secret: env.FEEDBACK_TURNSTILE_SECRET_KEY,
            response: one[0],
          }),
        ]);
      const [forwarded, header] = await response.json();
      assert.equal(forwarded, body.toString());
      checks.push([forwarded, header, expected]);
    }
    calls.length = 0;
    const oversized = await mf.dispatchFetch(endpoint, {
      method: "POST",
      body: "x".repeat(300001),
    });
    assert.equal(oversized.status, 413);
    assert.equal(calls.length, 0);
  } finally {
    await mf.dispose();
  }
  // Feed actual Worker envelopes into Django without a database or mail transport.
  const python = spawnSync(
    process.env.PYTHON || "python",
    [
      "-c",
      `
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
`,
    ],
    {
      input: JSON.stringify(checks),
      encoding: "utf8",
      env: {
        ...process.env,
        DEV: "1",
        DJANGO_SETTINGS_MODULE: "academy.settings",
      },
    },
  );
  assert.equal(python.status, 0, python.stderr);
  console.log(checks.length, "Worker → Edge → Django checks passed");
}
test().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
