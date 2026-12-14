"use client";

import { CommandCentre } from "@/components/dashboard/command-centre";
import { Empty } from "@/components/ui";
import { MANAGERS, useAuth } from "@/lib/auth";

export default function OverviewPage() {
  const { can } = useAuth();
  return can(...MANAGERS) ? <CommandCentre /> : <Empty title="Not available for your role" />;
}
