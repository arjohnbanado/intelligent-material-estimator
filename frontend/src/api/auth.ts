import { sessionFetch, changeSession } from "./sessionFetch";
type SessionUser = { name: string };

const mutationHeaders = { "X-Requested-With": "SpecPlan" };

export async function signIn(email: string, password: string) {
  const response = await changeSession(() => fetch("/api/auth/login", {
    method: "POST",
    headers: { ...mutationHeaders, "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  }));
  if (response.status === 401 || response.status === 422) return false;
  if (response.status !== 204) throw new Error("Sign-in unavailable");
  return true;
}

export async function getSession(signal: AbortSignal): Promise<SessionUser | null> {
  const response = await sessionFetch("/api/auth/session", { signal, cache: "no-store" });
  if (response.status === 401) return null;
  if (!response.ok) throw new Error("Session unavailable");
  return response.json();
}

export async function signOut() {
  const response = await changeSession(() => fetch("/api/auth/logout", { method: "POST", headers: mutationHeaders }));
  if (response.status !== 204) throw new Error("Sign-out unavailable");
}
