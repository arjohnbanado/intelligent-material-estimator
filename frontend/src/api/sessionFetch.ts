// Credentials stay in HttpOnly cookies. The marker only identifies account changes.
const markerKey = "specplan.account-change";
const lockName = "specplan.auth";
let pending: Promise<boolean> | undefined;

function coordinated<T>(work: () => Promise<T>): Promise<T> {
  return navigator.locks ? navigator.locks.request(lockName, work) : work();
}

export function changeSession(request: () => Promise<Response>) {
  return coordinated(async () => {
    const response = await request();
    if (response.ok) localStorage.setItem(markerKey, String(crypto.getRandomValues(new Uint32Array(4))));
    return response;
  });
}

function recoverSession() {
  if (!pending) {
    pending = coordinated(async () => {
      // A newer cookie may already have arrived in this or another tab.
      const probe = await fetch("/api/auth/session", { cache: "no-store" });
      if (probe.ok) return true;
      if (probe.status !== 401) throw new Error("Session check unavailable.");
      const result = await fetch("/api/auth/refresh", {
        method: "POST", headers: { "X-Requested-With": "SpecPlan" }, cache: "no-store",
      });
      if (result.status === 401) return false;
      if (!result.ok) throw new Error("Session renewal unavailable.");
      return true;
    }).finally(() => { pending = undefined; });
  }
  return pending;
}

// Opt in only for foreground feature requests. Polling and session checks use the default.
export async function sessionFetch(url: string, options: RequestInit = {}, activity = false) {
  const account = localStorage.getItem(markerKey);
  const headers = new Headers(options.headers);
  if (activity && document.visibilityState === "visible") headers.set("X-SpecPlan-Activity", "1");
  const init = { ...options, headers };
  let response = await fetch(url, init);
  if (response.status === 401 && !options.signal?.aborted && await recoverSession()) {
    if (account !== localStorage.getItem(markerKey)) throw new Error("Account changed. Reload the page.");
    response = await fetch(url, init);
  }
  if (response.status === 401 && url !== "/api/auth/session") {
    window.dispatchEvent(new Event("session-expired"));
  }
  return response;
}
