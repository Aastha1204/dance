"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getSelectedBranch, setSelectedBranch } from "./api";
import type { Me, Role } from "./types";

type Ctx = {
  me: Me | null;
  loading: boolean;
  branch: string;
  setBranch: (id: string) => void;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
  can: (...roles: Role[]) => boolean;
};

const AuthCtx = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [branch, setBranchState] = useState("");

  const refresh = useCallback(async () => {
    try {
      const m = await api<Me>("/auth/me", { noBranch: true });
      setMe(m);
      // Drop a stale branch selection the user no longer has access to.
      const sel = getSelectedBranch();
      if (sel && !m.branches.some((b) => b.id === sel)) setSelectedBranch("");
      // Non-owners with a single branch are pinned to it.
      if (m.role !== "owner" && m.branches.length === 1) setSelectedBranch("");
      setBranchState(getSelectedBranch());
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const setBranch = (id: string) => {
    setSelectedBranch(id);
    setBranchState(id);
    window.dispatchEvent(new Event("df:branch-changed"));
  };

  const logout = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => null);
    setSelectedBranch("");
    window.location.href = "/login";
  };

  const can = (...roles: Role[]) => !!me && roles.includes(me.role);

  return <AuthCtx.Provider value={{ me, loading, branch, setBranch, refresh, logout, can }}>{children}</AuthCtx.Provider>;
}

export function useAuth() {
  const c = useContext(AuthCtx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}

export const MANAGERS: Role[] = ["owner", "branch_manager", "department_head"];
export const FRONT_DESK: Role[] = ["owner", "branch_manager", "receptionist"];
