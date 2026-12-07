import type { FloorPlan } from "./floorPlans";

export type BomEntry = FloorPlan & { project_name: string; created_at: string };
export type MaterialRow = { category: string; item: string; quantity: number; unit: string };
export type BomDetail = BomEntry & { rows: MaterialRow[]; summary: string };

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, { cache: "no-store", ...options });
  if (response.status === 401) window.dispatchEvent(new Event("session-expired"));
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Couldn’t complete the BOM request. Please retry.");
  }
  return response.json();
}

export const generateBom = (planUrl: string, id: string) =>
  request<BomEntry>(`${planUrl}/${id}/bom`, { method: "POST", headers: { "X-Requested-With": "SpecPlan" } });
export const listBoms = (signal: AbortSignal, projectId: string) =>
  request<BomEntry[]>("/api/boms?project_id=" + encodeURIComponent(projectId), { signal });
export const getBom = (id: string, signal: AbortSignal) => request<BomDetail>("/api/boms/" + encodeURIComponent(id), { signal });
