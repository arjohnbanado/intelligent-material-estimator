export function bomRoute(projectId?: string | null, bomId?: string) {
  const path = bomId ? "/boms/" + encodeURIComponent(bomId) : "/boms";
  return projectId ? path + "?project=" + encodeURIComponent(projectId) : path;
}
