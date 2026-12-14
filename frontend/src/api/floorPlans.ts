import { sessionFetch } from "./sessionFetch";
export type FloorPlan = { id: string; filename: string; pages: number };
export const planUrl = (projectId: string) => `/api/projects/${encodeURIComponent(projectId)}/floor-plan`;

export async function getLocalAiStatus(projectId: string, signal: AbortSignal): Promise<unknown> {
  const response = await sessionFetch(planUrl(projectId) + "/ai-status", { signal, cache: "no-store" });
  if (!response.ok) throw new Error("Status unavailable");
  return response.json();
}

export async function planRequest(url: string, options?: RequestInit): Promise<FloorPlan | null> {
  const response = await sessionFetch(url, { cache: "no-store", ...options }, true);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Couldn’t complete the drawing request. Please retry.");
  }
  return response.status === 204 ? null : response.json();
}
