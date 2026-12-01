"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

interface LoginProps {
  onLoginSuccess: (token: string, userId: string) => void;
}

export function Login({ onLoginSuccess }: LoginProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const router = useRouter();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    // Validate
    if (mode === "register" && password !== confirmPassword) {
      setError("Passwords do not match");
      setLoading(false);
      return;
    }

    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      setLoading(false);
      return;
    }

    try {
      const endpoint =
        mode === "login" ? "/auth/login" : "/auth/register";

      const response = await fetch(
        `${process.env.NEXT_PUBLIC_API_BASE_URL}${endpoint}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        }
      );

      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || `${mode} failed`);
      }

      const data = await response.json();
      localStorage.setItem("auth_token", data.token);
      localStorage.setItem("user_id", data.user_id);
      localStorage.setItem("user_email", email);

      onLoginSuccess(data.token, data.user_id);
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : `${mode} failed`);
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

        <h2 className="mb-2 text-lg font-semibold text-ink">
          {mode === "login" ? "Welcome back" : "Create account"}
        </h2>
        <p className="mb-6 text-sm text-ink-subtle">
          {mode === "login"
            ? "Sign in to access your documents and conversations"
            : "Sign up to get started"}
        </p>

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

          <div>
            <label htmlFor="password" className="block text-sm font-medium text-ink">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="mt-1 w-full rounded border border-line bg-bg px-3 py-2 text-sm text-ink placeholder-ink-subtle focus:border-accent focus:outline-none"
            />
          </div>

          {mode === "register" && (
            <div>
              <label htmlFor="confirm-password" className="block text-sm font-medium text-ink">
                Confirm password
              </label>
              <input
                id="confirm-password"
                type="password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Confirm password"
                className="mt-1 w-full rounded border border-line bg-bg px-3 py-2 text-sm text-ink placeholder-ink-subtle focus:border-accent focus:outline-none"
              />
            </div>
          )}

          {error && <div className="rounded bg-red-50 p-3 text-sm text-red-700">{error}</div>}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded bg-accent px-4 py-2 font-medium text-white hover:bg-accent/90 disabled:opacity-50"
          >
            {loading
              ? mode === "login"
                ? "Signing in..."
                : "Creating account..."
              : mode === "login"
              ? "Sign in"
              : "Create account"}
          </button>
        </form>

        <div className="mt-6 border-t border-line pt-4">
          <button
            type="button"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setError("");
            }}
            className="w-full text-center text-sm text-ink-subtle hover:text-ink"
          >
            {mode === "login"
              ? "Don't have an account? Sign up"
              : "Already have an account? Sign in"}
          </button>
        </div>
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
