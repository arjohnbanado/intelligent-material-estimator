export type FloorPlan = { id: string; filename: string; pages: number };
export const planUrl = (projectId: string) => `/api/projects/${encodeURIComponent(projectId)}/floor-plan`;

export async function planRequest(url: string, options?: RequestInit): Promise<FloorPlan | null> {
  const response = await fetch(url, { cache: "no-store", ...options });
  if (response.status === 401) window.dispatchEvent(new Event("session-expired"));
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Couldn’t complete the drawing request. Please retry.");
  }
  return response.status === 204 ? null : response.json();
}
