import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useMe } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "./Form";

/** Two-step sign-in with an authenticator app (a code that changes every 30 seconds). */
export function MfaPanel() {
  const { data: me } = useMe();
  const client = useQueryClient();
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: ["me"] });
  const start = useMutation({ mutationFn: () => api<{ secret: string; uri: string }>("/auth/mfa/setup", { method: "POST" }), onSuccess: setSetup });
  const enable = useMutation({
    mutationFn: () => api("/auth/mfa/enable", { method: "POST", body: { code } }),
    onSuccess: () => {
      setSetup(null);
      setCode("");
      refresh();
    },
  });
  const disable = useMutation({
    mutationFn: () => api("/auth/mfa/disable", { method: "POST", body: { code, password } }),
    onSuccess: () => {
      setCode("");
      setPassword("");
      refresh();
    },
  });
  return (
    <Panel title="Two-step sign-in">
      {!me?.mfa_enabled && !setup && (
        <div className="space-y-3 text-sm">
          <p>Ask for a code from an authenticator app, as well as your password, every time you sign in.</p>
          <button type="button" className={buttonClass} onClick={() => start.mutate()} disabled={start.isPending}>Set up</button>
          <FormError message={start.error?.message} />
        </div>
      )}
      {!me?.mfa_enabled && setup && (
        <form
          className="grid gap-3 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            enable.mutate();
          }}
        >
          <p>
            In your authenticator app, add an account with this key, then type the 6-digit code it shows. On a phone you can open the key
            directly: <a className="underline" href={setup.uri}>open in authenticator</a>.
          </p>
          <p className="break-all rounded-control bg-wash px-3 py-2 font-mono">{setup.secret}</p>
          <Field label="Code from the app">
            <input className={inputClass} inputMode="numeric" autoComplete="one-time-code" maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} />
          </Field>
          <div><button type="submit" className={buttonClass} disabled={!code || enable.isPending}>Turn on</button></div>
          <FormError message={enable.error?.message} />
        </form>
      )}
      {me?.mfa_enabled && (
        <form
          className="grid gap-3 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            disable.mutate();
          }}
        >
          <p role="status">Two-step sign-in is on. To turn it off, enter your password and the next code from the app.</p>
          <Field label="Password"><input type="password" autoComplete="current-password" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
          <Field label="Code from the app"><input className={inputClass} inputMode="numeric" autoComplete="one-time-code" maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} /></Field>
          <div><button type="submit" className={buttonClass} disabled={!code || !password || disable.isPending}>Turn off</button></div>
          <FormError message={disable.error?.message} />
        </form>
      )}
    </Panel>
  );
}
