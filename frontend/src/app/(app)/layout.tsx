"use client";

import { Loader2 } from "lucide-react";
import { useEffect } from "react";
import { AppShell } from "@/components/app-shell";
import { AuthProvider, useAuth } from "@/lib/auth";

function Gate({ children }: { children: React.ReactNode }) {
  const { me, loading } = useAuth();
  useEffect(() => {
    if (!loading && !me) window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
  }, [loading, me]);
  if (loading || !me)
    return (
      <div className="flex min-h-screen items-center justify-center text-muted">
        <Loader2 className="h-6 w-6 animate-spin" />
      </div>
    );
  return <AppShell>{children}</AppShell>;
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <Gate>{children}</Gate>
    </AuthProvider>
  );
}
