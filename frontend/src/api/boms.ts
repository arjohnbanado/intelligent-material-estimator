import { sessionFetch } from "./sessionFetch";
import type { FloorPlan } from "./floorPlans";

export type BomEntry = FloorPlan & { display_name: string | null; project_name: string; created_at: string };
export type MaterialRow = { category: string; item: string; quantity: number; unit: string };
export type BomDetail = BomEntry & { rows: MaterialRow[]; summary: string; has_measurements: boolean };
export type BomFormat = "pdf" | "png" | "json";

async function bomResponse(url: string, options?: RequestInit): Promise<Response> {
  const response = await sessionFetch(url, { cache: "no-store", ...options }, true);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : "Couldn’t complete the BOM request. Please retry.");
  }
  return response;
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  return (await bomResponse(url, options)).json();
}

export const generateBom = (planUrl: string, id: string) =>
  request<BomEntry>(`${planUrl}/${id}/bom`, { method: "POST", headers: { "X-Requested-With": "SpecPlan" } });
export const listBoms = (signal: AbortSignal, projectId: string) =>
  request<BomEntry[]>("/api/boms?project_id=" + encodeURIComponent(projectId), { signal });
export const getBom = (id: string, signal: AbortSignal) => request<BomDetail>("/api/boms/" + encodeURIComponent(id), { signal });

export const renameBom = (id: string, name: string) =>
  request<BomEntry>("/api/boms/" + encodeURIComponent(id), {
    method: "PATCH", headers: { "X-Requested-With": "SpecPlan", "Content-Type": "application/json" },
    body: JSON.stringify({ display_name: name.trim() }),
  });

export const deleteBom = (id: string) =>
  bomResponse("/api/boms/" + encodeURIComponent(id), {
    method: "DELETE", headers: { "X-Requested-With": "SpecPlan" },
  });

export async function downloadBom(entry: BomEntry, format: BomFormat) {
  const response = await bomResponse(`/api/boms/${encodeURIComponent(entry.id)}/export?format=${format}`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = (entry.display_name || entry.filename) + (format === "json" ? " - measurements.json" :
    " - BOM." + (blob.type === "application/zip" ? "zip" : format));
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
