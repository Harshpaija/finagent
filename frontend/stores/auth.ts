import { create } from "zustand";
import { api, tokenStore } from "@/lib/api";
import type { User } from "@/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
  hydrate: () => Promise<void>;
}

export const useAuth = create<AuthState>((set) => ({
  user: null,
  loading: true,
  async login(email, password) {
    const { access_token } = await api.login(email, password);
    tokenStore.set(access_token);
    set({ user: await api.me(), loading: false });
  },
  async register(email, password) {
    await api.register(email, password);
    const { access_token } = await api.login(email, password);
    tokenStore.set(access_token);
    set({ user: await api.me(), loading: false });
  },
  logout() {
    tokenStore.clear();
    set({ user: null });
  },
  async hydrate() {
    if (!tokenStore.get()) return set({ user: null, loading: false });
    try {
      set({ user: await api.me(), loading: false });
    } catch {
      tokenStore.clear();
      set({ user: null, loading: false });
    }
  },
}));
