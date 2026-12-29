import { Container, getContainer } from "@cloudflare/containers";
export { ContainerProxy } from "@cloudflare/containers";

const optional = [
  "ADMIN_USERNAME",
  "ADMIN_PASSWORD",
  "ADMIN_EMAIL",
  "WA_TOKEN",
  "WA_PHONE_ID",
  "WA_TEMPLATE",
  "WA_LANGUAGE",
  "WA_VERSION",
] as const;

type Env = {
  ACADEMY: DurableObjectNamespace<Academy>;
  IMAGES: R2Bucket;
  HOSTS?: string;
  RESEND_API_KEY?: string;
  FEEDBACK_TURNSTILE_SITE_KEY?: string;
  FEEDBACK_TURNSTILE_SECRET_KEY?: string;
  SECRET_KEY: string;
  DATABASE_URL: string;
} & Partial<Record<(typeof optional)[number], string>>;

const imagePath = /^\/public\/[a-f0-9]{32}\.webp$/;

export class Academy extends Container<Env> {
  defaultPort = 8000;
  sleepAfter = "10m";
  enableInternet = true;
  envVars = {
    SECRET_KEY: this.env.SECRET_KEY,
    DATABASE_URL: this.env.DATABASE_URL,
    TRUST_PROXY: "1",
    HOSTS: this.env.HOSTS || ".workers.dev",
    CF_ACADEMY: "1",
    ...Object.fromEntries(
      optional.filter((k) => this.env[k]).map((k) => [k, this.env[k]!]),
    ),
  };

  // These handlers are only reachable through container egress.
  static outboundByHost = {
    "images.internal": async (req: Request, env: Env) => {
      const path = new URL(req.url).pathname;
      if (req.method !== "PUT" || !imagePath.test(path))
        return new Response(null, { status: 403 });
      const bytes = await req.arrayBuffer();
      if (bytes.byteLength > 10_000_000)
        return new Response(null, { status: 413 });
      await env.IMAGES.put(path.slice(1), bytes, {
        httpMetadata: { contentType: "image/webp" },
      });
      return new Response(null, { status: 201 });
    },
  };
}

// Bind the encrypted mail credential to one internal request. The container
// and Worker already share SECRET_KEY, independently of the mail binding.
async function sealMail(secret: string, token: string, scope: string) {
  const utf8 = new TextEncoder();
  const material = await crypto.subtle.digest("SHA-256", utf8.encode("academy-mail-v1:" + secret));
  const key = await crypto.subtle.importKey("raw", material, "AES-GCM", false, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const payload = JSON.stringify([Math.floor(Date.now() / 1000), token]);
  const cipher = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: utf8.encode(scope) }, key, utf8.encode(payload),
  );
  return btoa(String.fromCharCode(...iv, ...new Uint8Array(cipher)));
}

// Keep the Turnstile credential in the Worker. Only a short-lived authenticated
// outcome and the public site key cross the private container boundary.
async function feedbackCheck(proxy: Request, env: Env, url: URL) {
  const sitekey = env.FEEDBACK_TURNSTILE_SITE_KEY?.trim() || "";
  const secret = env.FEEDBACK_TURNSTILE_SECRET_KEY?.trim() || "";
  const available = Boolean(sitekey && secret);
  let verified = false;
  if (available && proxy.method === "POST") {
    try {
      // Browsers submit this form URL-encoded. Avoid multipart parsing for
      // that path, preserving repeated fields and literal "+" in encoded tokens.
      const type = proxy.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
      const body = type === "application/x-www-form-urlencoded"
        ? new URLSearchParams(await proxy.clone().text())
        : await proxy.clone().formData();
      const tokens = body.getAll("cf-turnstile-response");
      const token = tokens.length === 1 ? tokens[0] : null;
      if (typeof token === "string" && token.trim().length > 0 && token.length <= 2048) {
        const result = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
          method: "POST",
          headers: {"Content-Type": "application/x-www-form-urlencoded"},
          body: new URLSearchParams({secret, response: token}),
          redirect: "error",
          signal: AbortSignal.timeout(8000),
        });
        if (result.ok) {
          const data = await result.json() as {
            success?: unknown; action?: unknown; hostname?: unknown; "error-codes"?: unknown;
          };
          verified = data?.success === true && data.action === "feedback" && data.hostname === url.hostname;
          // Only fixed diagnostics: never log tokens, keys, response bodies or PII.
          const codes = data?.["error-codes"];
          if (data?.success === true && !verified) {
            console.warn(data.action !== "feedback" ? "feedback: action mismatch" : "feedback: hostname mismatch");
          } else if (Array.isArray(codes) && codes.includes("invalid-input-secret")) {
            console.warn("feedback: Siteverify rejected credential");
          }
        } else {
          console.warn("feedback: Siteverify unavailable");
        }
      }
    } catch {
      console.warn("feedback: verification request failed");
    }
  }
  return sealMail(env.SECRET_KEY, JSON.stringify({sitekey, available, verified}), "feedback " + proxy.method + " " + url.pathname);
}

export default {
  async fetch(request: Request, env: Env) {
    const url = new URL(request.url);
    if (url.hostname === "minaretclass.com") {
      url.protocol = "https:";
      url.host = "www.minaretclass.com";
      url.port = "";
      return Response.redirect(url.href, ["GET", "HEAD"].includes(request.method) ? 301 : 308);
    }
    if (url.protocol !== "https:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 308);
    }
    if (url.pathname.startsWith("/media/")) {
      const path = url.pathname.slice(6);
      if (!imagePath.test(path) || !["GET", "HEAD"].includes(request.method))
        return new Response(null, { status: 404 });
      const object = await env.IMAGES.get(path.slice(1));
      if (!object) return new Response(null, { status: 404 });
      return new Response(request.method === "HEAD" ? null : object.body, {
        headers: {
          "Content-Type": "image/webp",
          "X-Content-Type-Options": "nosniff",
          "Cache-Control": "public, max-age=3600",
          ETag: object.httpEtag,
        },
      });
    }
    const form = url.pathname.match(/^\/(ar|fr|en)\/(apply|careers|feedback)\/$/);
    let formBody: ArrayBuffer | undefined;
    if (request.method === "POST" && form) {
      const declared = request.headers.get("Content-Length");
      const limit = form[2] === "careers" ? 2_300_000 : 300_000;
      if (declared !== null && (!/^\d+$/.test(declared) || Number(declared) > limit))
        return new Response("Request too large", { status: 413 });
      // Bound the real body even when Content-Length is absent (e.g. chunked).
      if (request.body) {
        const reader = request.body.getReader();
        const chunks: Uint8Array[] = [];
        let length = 0;
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            length += value.byteLength;
            if (length > limit) {
              await reader.cancel();
              return new Response("Request too large", { status: 413 });
            }
            chunks.push(value);
          }
        } finally { reader.releaseLock(); }
        const bytes = new Uint8Array(length);
        let offset = 0;
        for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
        formBody = bytes.buffer;
      }
    }
    if (!env.SECRET_KEY || !env.DATABASE_URL)
      return new Response("Service unavailable", { status: 503 });
    const proxy = formBody === undefined ? new Request(request) :
      new Request(request.url, { method: request.method, headers: request.headers, body: formBody });
    proxy.headers.set("X-Academy-Host", url.host);
    proxy.headers.delete("X-Academy-Mail");
    proxy.headers.delete("X-Academy-Mail-Configured");
    proxy.headers.delete("X-Academy-Feedback");
    if (form?.[2] === "feedback") {
      proxy.headers.set("X-Academy-Feedback", await feedbackCheck(proxy, env, url));
    }

    const needsMail = url.pathname === "/admin/compose/" ||
      (request.method === "POST" && (url.pathname.startsWith("/admin/") ||
        /^\/(ar|fr|en)\/(apply|careers|feedback)\/$/.test(url.pathname)));
    const token = env.RESEND_API_KEY?.trim();
    if (needsMail && token) {
      proxy.headers.set("X-Academy-Mail", await sealMail(
        env.SECRET_KEY, token, request.method + " " + url.pathname,
      ));
    }
    proxy.headers.set(
      "X-Academy-IP",
      request.headers.get("CF-Connecting-IP") || "unknown",
    );
    proxy.headers.set("X-Forwarded-Proto", "https");
    return getContainer(env.ACADEMY, "production").fetch(proxy);
  },
} satisfies ExportedHandler<Env>;
