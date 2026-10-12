/**
 * Minimal fetch wrapper.
 *
 * Reads the backend base URL from Vite's environment variables.
 * The URL must be reachable from the *browser*, not from inside
 * Docker. In development that means http://localhost:8000, not
 * http://backend:8000.
 */

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export interface HealthResponse {
  status: string;
  database: "ok" | "unavailable";
  app: string;
  env: string;
}

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    headers: { Accept: "application/json" },
  });

  if (!response.ok) {
    throw new Error(`Health request failed: ${response.status}`);
  }

  return (await response.json()) as HealthResponse;
}