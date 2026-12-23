/**
 * Minimal fetch wrapper with:
 *  - credentials: "include" (needed for the httpOnly refresh cookie)
 *  - automatic access-token injection via an in-memory getter
 *  - a 401-retry path that attempts /auth/refresh once
 *
 * The access token lives in the auth store (Zustand), not here.
 * This module is transport-only.
 */

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type TokenGetter = () => string | null;
type RefreshFn = () => Promise<boolean>;

let getAccessToken: TokenGetter = () => null;
let tryRefresh: RefreshFn = async () => false;

/**
 * Wire the transport layer to the auth store. Called once at app boot.
 * This inverts the dependency: client.ts doesn't import the store.
 */
export function configureAuth(get: TokenGetter, refresh: RefreshFn): void {
  getAccessToken = get;
  tryRefresh = refresh;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  headers?: Record<string, string>;
  /** Set true to skip the automatic refresh-retry loop. */
  skipAuthRetry?: boolean;
  /** Internal: how many refresh attempts have been made for this request. */
  _refreshAttempts?: number;
}

const MAX_REFRESH_ATTEMPTS = 1;

async function request<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { method = "GET", body, headers = {}, skipAuthRetry = false } = options;

  const finalHeaders: Record<string, string> = {
    Accept: "application/json",
    ...headers,
  };

  const token = getAccessToken();
  if (token && !finalHeaders.Authorization) {
    finalHeaders.Authorization = `Bearer ${token}`;
  }

  const init: RequestInit = {
    method,
    headers: finalHeaders,
    credentials: "include",
  };

  if (body !== undefined) {
    finalHeaders["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, init);

   // Automatic refresh + retry on 401 — but only once.
  if (response.status === 401 && !skipAuthRetry) {
    const attempts = options._refreshAttempts ?? 0;
    if (attempts >= MAX_REFRESH_ATTEMPTS) {
      throw new ApiError(401, "Unauthorized after refresh attempt");
    }
    const refreshed = await tryRefresh();
    if (refreshed) {
      return request<T>(path, {
        ...options,
        _refreshAttempts: attempts + 1,
      });
    }
  }

  if (!response.ok) {
    let detail = `Request failed: ${response.status}`;
    try {
      const errorBody = await response.json();
      if (typeof errorBody.detail === "string") {
        detail = errorBody.detail;
      }
    } catch {
      // Response body wasn't JSON; keep default message.
    }
    throw new ApiError(response.status, detail);
  }

  // 204 No Content has no body.
  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function get<T>(path: string, options?: RequestOptions): Promise<T> {
  return request<T>(path, { ...options, method: "GET" });
}

export function post<T>(
  path: string,
  body?: unknown,
  options?: RequestOptions,
): Promise<T> {
  return request<T>(path, { ...options, method: "POST", body });
}
/**
 * Upload a FormData payload with progress reporting.
 *
 * Uses XMLHttpRequest because it reliably exposes upload progress
 * across browsers; fetch's upload streaming is still inconsistent.
 *
 * Returns the parsed JSON response.
 */
export function postFormData<T>(
  path: string,
  formData: FormData,
  onProgress?: (loaded: number, total: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}${path}`, true);
    xhr.withCredentials = true;

    const token = getAccessToken();
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }
    xhr.setRequestHeader("Accept", "application/json");

    if (onProgress && xhr.upload) {
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) {
          onProgress(event.loaded, event.total);
        }
      };
    }

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as T);
        } catch (err) {
          reject(new ApiError(xhr.status, "Invalid JSON response"));
        }
      } else {
        let detail = `Upload failed: ${xhr.status}`;
        try {
          const body = JSON.parse(xhr.responseText);
          if (typeof body.detail === "string") {
            detail = body.detail;
          }
        } catch {
          // keep default
        }
        reject(new ApiError(xhr.status, detail));
      }
    };

    xhr.onerror = () => {
      reject(new ApiError(0, "Network error during upload"));
    };

    xhr.onabort = () => {
      reject(new ApiError(0, "Upload aborted"));
    };

    xhr.send(formData);
  });
}
export function put<T>(
  path: string,
  body?: unknown,
  options?: RequestOptions,
): Promise<T> {
  return request<T>(path, { ...options, method: "PUT", body });
}
export function patch<T>(
  path: string,
  body?: unknown,
  options?: RequestOptions,
): Promise<T> {
  return request<T>(path, { ...options, method: "PATCH", body });
}
export function del<T = void>(
  path: string,
  options?: RequestOptions,
): Promise<T> {
  return request<T>(path, { ...options, method: "DELETE" });
}
// ---------------------------------------------------------------------------
// Binary download helper (for exports — PDF/DOCX/TXT files)
// ---------------------------------------------------------------------------

export interface BlobResponse {
  blob: Blob;
  /** Server-chosen filename from Content-Disposition, if present. */
  filename: string | null;
  contentType: string | null;
}

/**
 * Fetch a binary endpoint (e.g. an export download) with the same auth +
 * refresh-on-401 semantics as `request()`, but returning a Blob instead
 * of JSON. Also parses Content-Disposition for the server-chosen filename.
 */
export async function getBlob(
  path: string,
  options: RequestOptions = {},
): Promise<BlobResponse> {
  const { headers = {}, skipAuthRetry = false } = options;

  const finalHeaders: Record<string, string> = {
    Accept: "*/*",
    ...headers,
  };

  const token = getAccessToken();
  if (token && !finalHeaders.Authorization) {
    finalHeaders.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "GET",
    headers: finalHeaders,
    credentials: "include",
  });

  if (response.status === 401 && !skipAuthRetry) {
    const attempts = options._refreshAttempts ?? 0;
    if (attempts < MAX_REFRESH_ATTEMPTS) {
      const refreshed = await tryRefresh();
      if (refreshed) {
        return getBlob(path, {
          ...options,
          _refreshAttempts: attempts + 1,
        });
      }
    }
    throw new ApiError(401, "Unauthorized after refresh attempt");
  }

  if (!response.ok) {
    let detail = `Request failed: ${response.status}`;
    try {
      const errorBody = await response.json();
      if (typeof errorBody.detail === "string") detail = errorBody.detail;
    } catch {
      // non-JSON error body
    }
    throw new ApiError(response.status, detail);
  }

  const blob = await response.blob();
  const filename = parseContentDispositionFilename(
    response.headers.get("content-disposition"),
  );
  const contentType = response.headers.get("content-type");
  return { blob, filename, contentType };
}

function parseContentDispositionFilename(header: string | null): string | null {
  if (!header) return null;
  // Handles: filename="foo.pdf", filename=foo.pdf, filename*=UTF-8''...
  const quoted = /filename="([^"]+)"/i.exec(header);
  if (quoted) return quoted[1];
  const bare = /filename=([^;\s]+)/i.exec(header);
  if (bare) return bare[1];
  return null;
}