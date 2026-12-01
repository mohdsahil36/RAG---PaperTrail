"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Workspace } from "@/components/workspace";
import { Login } from "@/components/login";

export default function Home() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [userEmail, setUserEmail] = useState("");
  const router = useRouter();

  useEffect(() => {
    const token = localStorage.getItem("auth_token");
    const email = localStorage.getItem("user_email");
    setIsAuthenticated(!!token);
    if (email) setUserEmail(email);
    setLoading(false);
  }, []);

  const handleLogout = () => {
    localStorage.removeItem("auth_token");
    localStorage.removeItem("user_id");
    localStorage.removeItem("user_email");
    setIsAuthenticated(false);
    router.refresh();
  };

  if (loading) {
    return <div className="flex min-h-dvh items-center justify-center">Loading...</div>;
  }

  if (!isAuthenticated) {
    return <Login onLoginSuccess={(token, userId) => {
      setIsAuthenticated(true);
      const email = localStorage.getItem("user_email");
      if (email) setUserEmail(email);
    }} />;
  }

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-line bg-surface px-4 sm:px-5">
        <div className="flex items-center gap-3">
          <Logo />
          <div className="flex min-w-0 items-baseline gap-2.5">
            <h1 className="text-[15px] font-semibold tracking-tight text-ink">Papertrail</h1>
            <p className="hidden truncate text-sm text-ink-subtle sm:block">
              Your documents, ready to explore.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {userEmail && <span className="text-sm text-ink-subtle">{userEmail}</span>}
          <button
            onClick={handleLogout}
            className="rounded px-3 py-1.5 text-sm font-medium text-ink hover:bg-bg"
          >
            Sign out
          </button>
        </div>
      </header>
      <Workspace />
    </div>
  );
}

function Logo() {
  return (
    <svg viewBox="0 0 24 24" className="size-7 shrink-0" aria-hidden>
      <rect width="24" height="24" rx="6" className="fill-accent" />
      <path d="M8 6h5.5L17 9.5V18H8z" fill="white" />
      <path d="M13.5 6v3.5H17" fill="none" className="stroke-accent" strokeWidth="1.2" />
      <path d="M10 12.5h5M10 15h3.5" className="stroke-accent" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}
