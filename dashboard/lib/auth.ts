const KEY = "ier-token";
export const AUTH_EVENT = "ier-auth";

/** Browser storage can be missing or blocked; a failure just means "signed out". */
export function getToken(): string | null {
  try { return localStorage.getItem(KEY); } catch { return null; }
}

function announce() {
  try { window.dispatchEvent(new Event(AUTH_EVENT)); } catch { /* no window */ }
}

export function setToken(token: string) {
  try { localStorage.setItem(KEY, token); } catch { /* blocked */ }
  announce();
}

export function clearToken() {
  try { localStorage.removeItem(KEY); } catch { /* blocked */ }
  announce();
}
