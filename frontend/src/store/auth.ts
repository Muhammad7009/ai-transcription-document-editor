/**
 * Auth state store (Zustand).
 *
 * The access token is kept in memory only. The refresh token lives in
 * an httpOnly cookie managed by the server.
 *
 * Every flow that obtains a fresh access token calls `meWithToken()`
 * with that token explicitly. This avoids the refresh/me loop where a
 * stale token triggers a retry that itself triggers another refresh.
 */

import { create } from "zustand";

import * as authApi from "../api/auth";
import type { UserPublic } from "../api/auth";

export type AuthStatus = "idle" | "loading" | "authenticated" | "anonymous";

interface AuthState {
  user: UserPublic | null;
  accessToken: string | null;
  status: AuthStatus;
  error: string | null;

  restore: () => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<boolean>;
  clear: () => void;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  accessToken: null,
  status: "idle",
  error: null,

  clear: () => {
    set({
      user: null,
      accessToken: null,
      status: "anonymous",
      error: null,
    });
  },

  restore: async () => {
    set({ status: "loading", error: null });
    try {
      const tokens = await authApi.refresh();
      const user = await authApi.meWithToken(tokens.access_token);
      set({
        user,
        accessToken: tokens.access_token,
        status: "authenticated",
        error: null,
      });
    } catch {
      set({
        user: null,
        accessToken: null,
        status: "anonymous",
        error: null,
      });
    }
  },

  register: async (email, password) => {
    set({ status: "loading", error: null });
    try {
      const tokens = await authApi.register(email, password);
      const user = await authApi.meWithToken(tokens.access_token);
      set({
        user,
        accessToken: tokens.access_token,
        status: "authenticated",
        error: null,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      set({ status: "anonymous", error: message });
      throw err;
    }
  },

  login: async (email, password) => {
    set({ status: "loading", error: null });
    try {
      const tokens = await authApi.login(email, password);
      const user = await authApi.meWithToken(tokens.access_token);
      set({
        user,
        accessToken: tokens.access_token,
        status: "authenticated",
        error: null,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      set({ status: "anonymous", error: message });
      throw err;
    }
  },

  logout: async () => {
    try {
      await authApi.logout();
    } catch {
      // Best-effort. Clear local state regardless.
    }
    get().clear();
  },

  refresh: async () => {
    try {
      const tokens = await authApi.refresh();
      const user = await authApi.meWithToken(tokens.access_token);
      set({
        user,
        accessToken: tokens.access_token,
        status: "authenticated",
        error: null,
      });
      return true;
    } catch {
      get().clear();
      return false;
    }
  },
}));