import type { NextRequest } from "next/server";

const routes = {
  GET: /^\/api\/(?:health|search\/meta|schemes\/[^/]+(?:\/evaluation)?)$/,
  POST: /^\/api\/(?:search(?:\/transition)?|schemes\/[^/]+\/(?:evaluation|readiness))$/,
};

function apiError(detail: string, status: number) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

async function proxy(request: NextRequest, method: keyof typeof routes): Promise<Response> {
  const { pathname, search } = request.nextUrl;
  if (!routes[method].test(pathname)) return apiError("Route not found.", 404);

  const requestOrigin = request.headers.get("origin");
  const host = request.headers.get("host");
  if (requestOrigin && requestOrigin !== `https://${host}` && requestOrigin !== `http://${host}`) {
    return apiError("Origin not allowed.", 403);
  }

  const hosted = Boolean(process.env.SITE_ID || process.env.NETLIFY === "true");
  const backendUrl = process.env.LAABH_BACKEND_URL ??
    (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : undefined);
  const proxyToken = process.env.LAABH_PROXY_TOKEN;
  if (!backendUrl || (hosted && !proxyToken)) {
    return apiError("Backend search service is unavailable.", 503);
  }

  try {
    const target = new URL(backendUrl);
    if (
      target.username || target.password ||
      (target.protocol !== "https:" &&
        (hosted || target.protocol !== "http:" ||
          !["localhost", "127.0.0.1", "[::1]"].includes(target.hostname)))
    ) {
      return apiError("Backend search service is unavailable.", 503);
    }

    target.pathname = pathname;
    target.search = search;
    const headers = new Headers();
    if (proxyToken) headers.set("X-Laabh-Proxy-Token", proxyToken);
    const session = request.cookies.get("laabh_search_session")?.value;
    if (session && /^[\w-]{32}$/.test(session)) {
      headers.set("Cookie", `laabh_search_session=${session}`);
    }
    if (method === "POST") {
      const contentType = request.headers.get("content-type");
      if (contentType?.split(";")[0].trim().toLowerCase() !== "application/json") {
        return apiError("Expected application/json.", 415);
      }
      headers.set("Content-Type", contentType);
    }

    const upstream = await fetch(target, {
      method,
      headers,
      body: method === "POST" ? await request.text() : undefined,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(12_000),
    });
    if (upstream.status >= 500) return apiError("Backend search service is unavailable.", 502);

    const responseHeaders = new Headers({
      "Cache-Control": "no-store",
      "Content-Type": upstream.headers.get("Content-Type") ?? "application/json",
      "Referrer-Policy": "no-referrer",
      "X-Content-Type-Options": "nosniff",
    });
    for (const cookie of upstream.headers.getSetCookie()) {
      responseHeaders.append("Set-Cookie", cookie);
    }
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return apiError("Backend search service is unavailable.", 502);
  }
}

export function GET(request: NextRequest) {
  return proxy(request, "GET");
}

export function POST(request: NextRequest) {
  return proxy(request, "POST");
}
