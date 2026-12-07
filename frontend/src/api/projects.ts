export type Project = {
  id: string;
  name: string;
  site_address: string | null;
  created_at: string;
};

async function requestProjects(options: RequestInit, path = "") {
  const response = await fetch("/api/projects" + path, { cache: "no-store", ...options });
  if (response.status === 401) window.dispatchEvent(new Event("session-expired"));
  if (!response.ok) throw new Error("Project request failed");
  if (response.status !== 204) return response.json();
}

export function getProject(id: string, signal: AbortSignal): Promise<Project> {
  return requestProjects({ signal }, "/" + encodeURIComponent(id));
}

export function listProjects(signal: AbortSignal): Promise<Project[]> {
  return requestProjects({ signal });
}

export function saveProject(name: string, address: string, id?: string): Promise<Project> {
  return requestProjects({
    method: id ? "PUT" : "POST",
    headers: { "Content-Type": "application/json", "X-Requested-With": "SpecPlan" },
    body: JSON.stringify({ name: name.trim(), site_address: address.trim() || null }),
  }, id ? "/" + encodeURIComponent(id) : "");
}

export function deleteProject(id: string): Promise<void> {
  return requestProjects({ method: "DELETE", headers: { "X-Requested-With": "SpecPlan" } }, "/" + encodeURIComponent(id));
}
