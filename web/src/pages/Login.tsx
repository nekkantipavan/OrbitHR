import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useLogin, useMe } from "../api/hooks";
import { RotaStrip } from "../components/RotaStrip";

const field = "mt-1 w-full rounded-control border border-line-strong bg-surface px-3 py-2 text-base";

export function Login() {
  const { data: me } = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const [form, setForm] = useState({ tenant: "", username: "", password: "", code: "" });
  const askCode = login.error instanceof ApiError && login.error.mfaRequired;

  if (me) return <Navigate to="/dashboard" replace />;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate(form, { onSuccess: () => navigate("/dashboard") });
  };
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  return (
    <div className="grid min-h-full lg:grid-cols-[minmax(0,26rem)_1fr]">
      <main className="flex flex-col justify-center bg-surface px-8 py-12 sm:px-12">
        <h1 className="text-2xl font-bold tracking-tight">Sign in to OrbitHR</h1>
        <form onSubmit={submit} className="mt-8 space-y-4" noValidate>
          <label className="block text-sm font-medium">
            Company code
            <input className={field} value={form.tenant} onChange={set("tenant")} autoComplete="organization" autoFocus required />
          </label>
          <label className="block text-sm font-medium">
            Username
            <input className={field} value={form.username} onChange={set("username")} autoComplete="username" required />
          </label>
          <label className="block text-sm font-medium">
            Password
            <input className={field} type="password" value={form.password} onChange={set("password")} autoComplete="current-password" required />
          </label>
          {askCode && (
            <label className="block text-sm font-medium">
              Authenticator code
              <input className={field} value={form.code} onChange={set("code")} inputMode="numeric" autoComplete="one-time-code" maxLength={8} autoFocus />
            </label>
          )}
          {login.isError && (
            <p role="alert" className="text-sm text-danger">
              {login.error.message}
            </p>
          )}
          <button
            type="submit"
            disabled={login.isPending}
            className="w-full rounded-control bg-action px-4 py-2.5 font-semibold text-white hover:bg-action-strong disabled:opacity-60"
          >
            {login.isPending ? "Signing in" : "Sign in"}
          </button>
        </form>
      </main>
      <aside className="hidden items-center justify-center px-16 lg:flex">
        <div className="w-full max-w-xl">
          <p className="mb-6 max-w-sm text-3xl font-bold leading-tight tracking-tight">
            Rosters, attendance and payroll for plants that run in shifts.
          </p>
          <RotaStrip />
        </div>
      </aside>
    </div>
  );
}
