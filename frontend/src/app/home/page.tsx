"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

const STATS = [
  { value: "22", label: "Airline Programs" },
  { value: "45K+", label: "Routes Covered" },
  { value: "3", label: "Card Programs" },
  { value: "4", label: "Cabin Classes" },
];

const FEATURES = [
  {
    icon: "💳",
    title: "Multi-Card Optimization",
    desc: "Connect your Amex, Chase, and Citi balances. ThinkMiles finds the best transfer path to maximize value across all your cards simultaneously.",
  },
  {
    icon: "🧠",
    title: "AI-Powered Knowledge",
    desc: "Ask anything about award travel — transfer bonuses, sweet spots, redemption strategies. Get grounded answers backed by real data.",
  },
  {
    icon: "✈",
    title: "Global Route Coverage",
    desc: "Economy to First Class, domestic to international. Search across 22 airline programs with real award pricing and seat availability.",
  },
  {
    icon: "⚡",
    title: "Instant Results",
    desc: "No waiting. Our engine scores and ranks every option by value in real time, showing you exactly what your points are worth.",
  },
];

export default function HomePage() {
  const router = useRouter();
  const [username, setUsername] = useState("");

  useEffect(() => {
    const name = localStorage.getItem("thinkmiles_user") || "traveler";
    setUsername(name);
  }, []);

  function handleLogout() {
    document.cookie = "thinkmiles_token=; path=/; max-age=0";
    localStorage.removeItem("thinkmiles_user");
    localStorage.removeItem("thinkmiles_messages");
    localStorage.removeItem("thinkmiles_step");
    localStorage.removeItem("thinkmiles_travel");
    localStorage.removeItem("thinkmiles_results");
    localStorage.removeItem("thinkmiles_shown_count");
    router.push("/login");
  }

  const displayName = username
    ? username.charAt(0).toUpperCase() + username.slice(1)
    : "traveler";

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-950 to-slate-900 text-white">

      {/* Nav */}
      <nav className="flex items-center justify-between px-6 py-4 border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-500/20 border border-blue-400/30 text-lg">
            ✈
          </div>
          <span className="text-lg font-bold tracking-tight">ThinkMiles</span>
        </div>
        <div className="flex items-center gap-4">
          <span className="text-sm text-white/50">
            Hello, <span className="text-white/80 font-medium">{displayName}</span>
          </span>
          <button
            onClick={handleLogout}
            className="rounded-lg border border-white/10 px-3 py-1.5 text-xs font-medium text-white/50 hover:text-white hover:border-white/20 transition-colors"
          >
            Sign out
          </button>
        </div>
      </nav>

      <main className="mx-auto max-w-5xl px-6 py-16 space-y-20">

        {/* Hero */}
        <section className="text-center space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-400/30 bg-blue-500/10 px-4 py-1.5 text-xs font-medium text-blue-300 uppercase tracking-widest">
            Award Travel Optimizer
          </div>
          <h1 className="text-5xl font-bold tracking-tight leading-tight">
            Welcome back,{" "}
            <span className="bg-gradient-to-r from-blue-400 to-cyan-400 bg-clip-text text-transparent">
              {displayName}!
            </span>
          </h1>
          <p className="mx-auto max-w-xl text-lg text-white/60 leading-relaxed">
            Your points are worth more than you think. ThinkMiles finds the best award flights
            across every airline program — so you fly in style for a fraction of the cash price.
          </p>
          <div className="flex items-center justify-center gap-3 pt-2">
            <button
              onClick={() => router.push("/")}
              className="rounded-2xl bg-blue-500 hover:bg-blue-400 active:bg-blue-600 px-8 py-3.5 text-base font-semibold shadow-lg shadow-blue-500/25 transition-colors"
            >
              Start Planning Your Trip →
            </button>
          </div>
        </section>

        {/* Stats */}
        <section className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {STATS.map((s) => (
            <div
              key={s.label}
              className="rounded-2xl border border-white/10 bg-white/5 backdrop-blur-sm p-5 text-center"
            >
              <div className="text-3xl font-bold text-white">{s.value}</div>
              <div className="mt-1 text-xs text-white/50 font-medium">{s.label}</div>
            </div>
          ))}
        </section>

        {/* Features */}
        <section className="space-y-6">
          <h2 className="text-center text-2xl font-bold text-white/90">
            Everything you need to fly smarter
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className="rounded-2xl border border-white/10 bg-white/5 backdrop-blur-sm p-6 space-y-3 hover:border-blue-400/30 hover:bg-white/8 transition-all"
              >
                <div className="text-2xl">{f.icon}</div>
                <h3 className="text-base font-semibold text-white">{f.title}</h3>
                <p className="text-sm text-white/50 leading-relaxed">{f.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* CTA banner */}
        <section className="rounded-3xl border border-blue-400/20 bg-gradient-to-r from-blue-600/20 to-cyan-600/10 p-10 text-center space-y-4">
          <h2 className="text-2xl font-bold">Ready to maximize your points?</h2>
          <p className="text-white/60 text-sm max-w-md mx-auto">
            Enter your origin, destination, and card balances — our AI handles the rest.
          </p>
          <button
            onClick={() => router.push("/")}
            className="mt-2 rounded-2xl bg-white text-blue-900 hover:bg-blue-50 px-8 py-3 text-sm font-bold shadow-lg transition-colors"
          >
            Open ThinkMiles Chat →
          </button>
        </section>
      </main>

      <footer className="border-t border-white/5 py-8 text-center text-xs text-white/25">
        ThinkMiles — Award data is simulated for demonstration purposes
      </footer>
    </div>
  );
}
