"use client";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { apiPostJson } from "../lib/api";
import { setToken } from "../lib/auth";

type Mode = "login" | "signup";

/** One page for both logging in and creating an account. */
export function LoginView() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await apiPostJson<{ token: string }>(mode === "login" ? "/auth/login" : "/auth/signup", mode === "login" ? { email, password } : { email, password, accepted_terms: agreed });
      setToken(s.token);
      router.push("/watchlist");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="lg-page sb fit">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">{mode === "login" ? "Log in" : "Create your account"}</h1>
          <p className="sb-sub">Your account gives you the research, your watchlist and your daily summary.</p>
        </div>
      </div>
      <form className="sb-card lg-form" onSubmit={submit}>
        <label>Email<input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "signup" ? 8 : undefined} value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {mode === "signup" ? <p className="sb-sub">Use at least 8 characters.</p> : null}
        {mode === "signup" ? (
          <label className="lg-consent">
            <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} required />
            {" "}I understand these are research signals, not investment advice, and I will make my own decisions.
          </label>
        ) : null}
        {error ? <p role="alert" className="sb-down">{error}</p> : null}
        <button type="submit" className="wl-follow" disabled={busy}>{mode === "login" ? "Log in" : "Sign up"}</button>
        <p className="sb-sub">
          {mode === "login" ? "New here? " : "Already have an account? "}
          <button type="button" className="lg-switch" onClick={() => { setMode(mode === "login" ? "signup" : "login"); setError(null); }}>
            {mode === "login" ? "Create account" : "Log in instead"}
          </button>
        </p>
      </form>
    </section>
  );
}
