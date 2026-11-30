"use client";
import Link from "next/link";
import type { ReactNode } from "react";

import { useRole } from "../lib/useRole";

/** Wraps an operations page. The server enforces the same rule on every admin route; this only
 *  keeps customers from seeing a screen full of errors. */
export function AdminGate({ children }: { children: ReactNode }) {
  const role = useRole();
  if (role === "admin") return <>{children}</>;
  if (role === "loading") return <p className="note" role="status">Checking access…</p>;
  if (role === "signed-out") return <p className="note">Log in to continue. <Link href="/login">Log in</Link></p>;
  return <p className="note" role="alert">This area is for administrators.</p>;
}
