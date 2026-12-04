// Where to send the browser after signing in, from `?next=`.
//
// Only a site-relative path is followed. `//evil.example` and
// `https://evil.example` are absolute URLs to a browser, so following them
// would turn the login page into an open redirect.

export const DEFAULT_AFTER_AUTH = "/app";

export function safeNextPath(raw: string | null | undefined): string {
  if (!raw) return DEFAULT_AFTER_AUTH;
  if (!raw.startsWith("/")) return DEFAULT_AFTER_AUTH;
  if (raw.startsWith("//")) return DEFAULT_AFTER_AUTH;
  // Backslashes are treated as slashes by some browsers.
  if (raw.includes("\\")) return DEFAULT_AFTER_AUTH;
  return raw;
}

/** The login URL for a page that needs an account, with `next` preserved. */
export function loginHrefFor(pathname: string): string {
  return `/login?next=${encodeURIComponent(safeNextPath(pathname))}`;
}
