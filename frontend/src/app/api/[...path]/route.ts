/**
 * Same-origin proxy to the Django API.
 *
 * The browser calls /api/v1/... on this Next.js origin; this handler
 * forwards the request (method, cookies, CSRF, Idempotency-Key, body)
 * to the Django origin and streams the response back, including
 * Set-Cookie (session) headers. This avoids CORS entirely and keeps
 * Django session auth working.
 *
 * Django origin: NEXT_PUBLIC_API_URL (runtime env), default
 * http://127.0.0.1:8000. No secrets are read here.
 */
import { NextRequest, NextResponse } from "next/server";

const ORIGIN = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

const HOP_BY_HOP = new Set(["host", "connection", "content-length", "transfer-encoding", "keep-alive"]);

async function proxy(req: NextRequest) {
  // Forward the original pathname verbatim (including any trailing slash):
  // the [...path] segments drop the trailing slash, and Django's
  // APPEND_SLASH would then redirect in a loop.
  const url = `${ORIGIN}${req.nextUrl.pathname}${req.nextUrl.search}`;
  const headers = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) headers.set(key, value);
  });
  let res: Response;
  try {
    res = await fetch(url, {
      method: req.method,
      headers,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer(),
      redirect: "manual",
    });
  } catch {
    return NextResponse.json(
      { error: { code: "backend_unreachable", message: `Django backend is not reachable at ${ORIGIN}. Start it with: python manage.py runserver` } },
      { status: 502 },
    );
  }
  const outHeaders = new Headers();
  res.headers.forEach((value, key) => {
    const k = key.toLowerCase();
    if (k === "content-encoding" || k === "content-length" || k === "transfer-encoding" || k === "connection") return;
    outHeaders.append(key, value);
  });
  return new NextResponse(res.body, { status: res.status, headers: outHeaders });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as OPTIONS };
