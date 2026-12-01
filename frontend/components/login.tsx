"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

interface LoginProps {
  onLoginSuccess: (token: string, userId: string) => void;
}

export function Login({ onLoginSuccess }: LoginProps) {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const router = useRouter();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || "Login failed");
      }

      const data = await response.json();
      localStorage.setItem("auth_token", data.token);
      localStorage.setItem("user_id", data.user_id);
      localStorage.setItem("user_email", email);

      onLoginSuccess(data.token, data.user_id);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-dvh items-center justify-center bg-surface px-4">
      <div className="w-full max-w-md rounded-lg border border-line bg-surface p-8 shadow-lg">
        <div className="mb-8 flex items-center gap-3">
          <Logo />
          <h1 className="text-2xl font-bold text-ink">Papertrail</h1>
        </div>

        <h2 className="mb-2 text-lg font-semibold text-ink">Welcome back</h2>
        <p className="mb-6 text-sm text-ink-subtle">Sign in to access your documents and conversations</p>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-ink">
              Email address
            </label>
            <input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              className="mt-1 w-full rounded border border-line bg-bg px-3 py-2 text-sm text-ink placeholder-ink-subtle focus:border-accent focus:outline-none"
            />
          </div>

          {error && <div className="rounded bg-red-50 p-3 text-sm text-red-700">{error}</div>}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded bg-accent px-4 py-2 font-medium text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {loading ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-ink-subtle">
          No account needed. Enter any email to get started.
        </p>
      </div>
    </div>
  );
}

function Logo() {
  return (
    <svg viewBox="0 0 24 24" className="size-8 shrink-0" aria-hidden>
      <rect width="24" height="24" rx="6" className="fill-accent" />
      <path d="M8 6h5.5L17 9.5V18H8z" fill="white" />
      <path d="M13.5 6v3.5H17" fill="none" className="stroke-accent" strokeWidth="1.2" />
      <path d="M10 12.5h5M10 15h3.5" className="stroke-accent" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}
