// The signed-in account's bearer token, kept in localStorage.
//
// Read defensively everywhere: private browsing can make localStorage throw,
// and a console that crashes on load because of it is worse than one that
// simply asks the user to sign in again.

export const TOKEN_STORAGE_KEY = "scar.authToken";

export function readToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const token = window.localStorage.getItem(TOKEN_STORAGE_KEY);
    return token && token.length > 0 ? token : null;
  } catch {
    return null;
  }
}

export function writeToken(token: string): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Non-fatal: the console still works until the tab is closed.
  }
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Nothing to clean up if storage is unavailable.
  }
}
