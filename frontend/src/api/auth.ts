/**
 * Typed wrappers around the auth endpoints.
 *
 * `meWithToken()` is used internally during refresh/restore flows. It
 * skips the auto-retry interceptor so that a failing `me()` cannot
 * loop back into `refresh()`.
 */

import { get, post } from "./client";

export interface UserPublic {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export function register(
  email: string,
  password: string,
): Promise<TokenResponse> {
  return post<TokenResponse>("/auth/register", { email, password });
}

export function login(
  email: string,
  password: string,
): Promise<TokenResponse> {
  return post<TokenResponse>("/auth/login", { email, password });
}

export function refresh(): Promise<TokenResponse> {
  return post<TokenResponse>(
    "/auth/refresh",
    undefined,
    { skipAuthRetry: true },
  );
}

export function logout(): Promise<void> {
  return post<void>("/auth/logout", undefined, { skipAuthRetry: true });
}

/**
 * Standard /auth/me call. Uses the store's access token and the
 * auto-retry interceptor. Suitable for on-demand calls after login.
 */
export function me(): Promise<UserPublic> {
  return get<UserPublic>("/auth/me");
}

/**
 * Fetch /auth/me using an EXPLICIT token, without auto-retry.
 *
 * Used by the store during register/login/refresh/restore to fetch the
 * user's profile immediately after obtaining a fresh access token.
 * Because it skips the retry interceptor, a failure here cannot loop.
 */
export function meWithToken(token: string): Promise<UserPublic> {
  return get<UserPublic>("/auth/me", {
    headers: { Authorization: `Bearer ${token}` },
    skipAuthRetry: true,
  });
}