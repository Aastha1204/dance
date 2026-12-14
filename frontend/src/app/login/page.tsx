"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "next/navigation";
import { z } from "zod";
import { Logo3D, Scene3D } from "@/components/scene-3d";
import { Button, Field, Input } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";

const schema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(1, "Password is required"),
});
type F = z.infer<typeof schema>;

type DemoAccount = { label: string; email: string };

function LoginForm() {
  const params = useSearchParams();
  const [error, setError] = useState("");
  const { register, handleSubmit, formState } = useForm<F>({ resolver: zodResolver(schema) });

  // Empty unless the server is in demo mode with one-tap sign-in switched on.
  const { data: demo } = useApi<DemoAccount[]>("/auth/demo-accounts");
  const enter = () => {
    localStorage.removeItem("df_branch");
    const next = params.get("next");
    window.location.href = next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
  };
  const oneTap = async (email: string) => {
    setError("");
    try {
      await api("/auth/demo-login", { body: { email }, noBranch: true });
      enter();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const onSubmit = async (v: F) => {
    setError("");
    try {
      await api("/auth/login", { body: v, noBranch: true });
      enter();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="relative min-h-screen overflow-hidden bg-bg">
      <Scene3D variant="hero" className="absolute inset-0" />
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_30%,rgba(247,245,252,0.85)_100%)]" />
      <div className="stage-3d relative z-10 flex min-h-screen items-center justify-center p-4">
        <div className="page-enter w-full max-w-md">
          <div className="mb-6 flex flex-col items-center text-center">
            <div className="float-3d">
              <Logo3D size={72} />
            </div>
            <h1 className="mt-3 text-3xl font-bold tracking-[0.2em]">
              <span className="gradient-text">PIYUSH ACADEMY</span>
            </h1>
            <p className="mt-1 text-xs uppercase tracking-[0.35em] text-muted">Piyush Dance Classes</p>
          </div>
          <div className="card-3d rounded-2xl border border-border bg-surface/90 p-6 backdrop-blur-md">
            {!!demo?.length && (
              <div className="mb-5 border-b border-border pb-5">
                <p className="mb-2 text-sm font-medium">Tap your name to sign in</p>
                <div className="grid grid-cols-2 gap-2">
                  {demo.map((d) => (
                    <Button key={d.email} type="button" variant={d.email.startsWith("owner") || d.email.startsWith("kunali") ? "default" : "secondary"} onClick={() => oneTap(d.email)}>
                      {d.label}
                    </Button>
                  ))}
                </div>
              </div>
            )}
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <Field label="Email" error={formState.errors.email?.message}>
                <Input type="email" autoComplete="username" {...register("email")} placeholder="you@piyushacademy.com" />
              </Field>
              <Field label="Password" error={formState.errors.password?.message}>
                <Input type="password" autoComplete="current-password" {...register("password")} />
              </Field>
              {error && <p className="rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-primary">{error}</p>}
              <Button type="submit" className="w-full" size="lg" loading={formState.isSubmitting}>
                Sign in
              </Button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
