"use client";

import { ReceptionDashboard } from "@/components/dashboard/reception";
import { SimpleHome } from "@/components/dashboard/simple-home";
import { Workspace } from "@/components/dashboard/workspace";
import { useAuth } from "@/lib/auth";

export default function DashboardPage() {
  const { me } = useAuth();
  if (!me) return null;
  if (me.role === "employee") return <Workspace />;
  if (me.role === "receptionist") return <ReceptionDashboard />;
  return <SimpleHome />;
}
