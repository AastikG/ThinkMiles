"use client";

import { useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { login, register } from "@/lib/api";

type Mode = "login" | "register";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      let res;
      if (mode === "login") {
        res = await login({ username: username.trim(), password });
      } else {
        res = await register({ username: username.trim(), password, email: email.trim() || undefined });
      }
      // Store token in a cookie so Next.js middleware can read it
      document.cookie = `thinkmiles_token=${res.access_token}; path=/; max-age=${60 * 60 * 24}; SameSite=Lax`;
      // Store username for display
      localStorage.setItem("thinkmiles_user", res.username);
      router.push("/home");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  function fillDemo() {
    setUsername("demo");
    setPassword("demo123");
    setMode("login");
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-900 via-blue-950 to-slate-900 p-4">
      <div className="w-full max-w-md">
        {/* Logo / Brand */}
        <div className="mb-8 text-center">
          <div className="inline-flex items-center gap-2 rounded-2xl bg-white/10 px-5 py-3 backdrop-blur-sm">
            <span className="text-2xl">✈</span>
            <span className="text-xl font-bold text-white tracking-tight">ThinkMiles</span>
          </div>
          <p className="mt-3 text-sm text-blue-200/80">
            Maximize the value of your travel rewards
          </p>
        </div>

        {/* Card */}
        <div className="rounded-2xl border border-white/10 bg-white/5 p-8 backdrop-blur-md shadow-2xl">
          {/* Tabs */}
          <div className="mb-6 flex rounded-xl bg-white/5 p-1">
            {(["login", "register"] as Mode[]).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => { setMode(m); setError(null); }}
                className={[
                  "flex-1 rounded-lg py-2 text-sm font-medium transition-all",
                  mode === m
                    ? "bg-white text-slate-900 shadow-sm"
                    : "text-white/60 hover:text-white/90",
                ].join(" ")}
              >
                {m === "login" ? "Sign In" : "Create Account"}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-blue-200 mb-1.5">
                Username
              </label>
              <input
                type="text"
                required
                autoComplete="username"
                className="w-full rounded-xl border border-white/10 bg-white/10 px-4 py-2.5 text-sm text-white placeholder-white/30 outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-400"
                placeholder="Enter your username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
            </div>

            {mode === "register" && (
              <div>
                <label className="block text-xs font-medium text-blue-200 mb-1.5">
                  Email <span className="text-white/30">(optional)</span>
                </label>
                <input
                  type="email"
                  autoComplete="email"
                  className="w-full rounded-xl border border-white/10 bg-white/10 px-4 py-2.5 text-sm text-white placeholder-white/30 outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-400"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-blue-200 mb-1.5">
                Password
              </label>
              <input
                type="password"
                required
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                className="w-full rounded-xl border border-white/10 bg-white/10 px-4 py-2.5 text-sm text-white placeholder-white/30 outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-400"
                placeholder={mode === "register" ? "At least 6 characters" : "Enter your password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {error && (
              <div className="rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-sm text-red-300">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-blue-500 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-500/20 hover:bg-blue-400 active:bg-blue-600 disabled:opacity-50 transition-colors"
            >
              {busy ? "Please wait…" : mode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>

          {/* Demo login — subtle link, no visible credentials */}
          <div className="mt-5 text-center">
            <button
              type="button"
              onClick={fillDemo}
              className="text-xs text-white/40 hover:text-white/70 underline underline-offset-2 transition-colors"
            >
              Use demo account
            </button>
          </div>
        </div>

        <p className="mt-6 text-center text-xs text-white/30">
          ThinkMiles — Award travel optimization powered by your points
        </p>
      </div>
    </div>
  );
}
