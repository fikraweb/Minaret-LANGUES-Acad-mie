import { Container, getContainer } from "@cloudflare/containers";
export { ContainerProxy } from "@cloudflare/containers";

const optional = [
  "ADMIN_USERNAME",
  "ADMIN_PASSWORD",
  "ADMIN_EMAIL",

  "WA_TOKEN",
  "WA_PHONE_ID",
  "WA_TEMPLATE",
  "WA_VERSION",
] as const;

type Env = {
  ACADEMY: DurableObjectNamespace<Academy>;
  IMAGES: R2Bucket;
  HOSTS?: string;
  RESEND_API_KEY?: string;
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
    "mail.internal": async (req: Request, env: Env) => {
      const path = new URL(req.url).pathname;
      const token = env.RESEND_API_KEY?.trim();
      if (path === "/status" && req.method === "GET")
        return new Response(null, { status: token ? 204 : 503 });
      if (path !== "/emails" || req.method !== "POST")
        return new Response(null, { status: 403 });
      if (!token) return new Response(null, { status: 503 });

      const headers = new Headers({
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
      });
      const key = req.headers.get("Idempotency-Key");
      if (key) headers.set("Idempotency-Key", key);
      return fetch("https://api.resend.com/emails", {
        method: "POST",
        headers,
        body: await req.arrayBuffer(),
        redirect: "error",
      });
    },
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
    if (!env.SECRET_KEY || !env.DATABASE_URL)
      return new Response("Service unavailable", { status: 503 });
    const proxy = new Request(request);
    proxy.headers.set("X-Academy-Host", url.host);
    proxy.headers.set(
      "X-Academy-IP",
      request.headers.get("CF-Connecting-IP") || "unknown",
    );
    proxy.headers.set("X-Forwarded-Proto", "https");
    return getContainer(env.ACADEMY, "production").fetch(proxy);
  },
} satisfies ExportedHandler<Env>;
