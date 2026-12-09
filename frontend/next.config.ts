import type { NextConfig } from "next";

/**
 * No rewrites: /api/* is proxied by the route handler at
 * src/app/api/[...path]/route.ts (a real route, so Next's trailing-slash
 * redirect does not intercept it — rewrites looped with a 308).
 * NEXT_PUBLIC_API_URL is the Django origin, read at runtime by the handler.
 *
 * skipTrailingSlashRedirect: Django (APPEND_SLASH) requires trailing
 * slashes on API URLs; without this, Next strips the slash (308) and
 * Django re-adds it (301) in an infinite loop.
 */
const nextConfig: NextConfig = {
  skipTrailingSlashRedirect: true,
};

export default nextConfig;
