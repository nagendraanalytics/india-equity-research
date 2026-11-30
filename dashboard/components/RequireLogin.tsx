"use client";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useRole } from "../lib/useRole";

/** Everything except the login page needs a signed-in user. The server refuses anonymous requests
 *  as well; this just takes a signed-out visitor to the login page instead of a page of errors. */
export function RequireLogin({ children }: { children: ReactNode }) {
  const path = usePathname() ?? "";
  const router = useRouter();
  const role = useRole();
  const onLogin = path === "/login";
  useEffect(() => {
    if (role === "signed-out" && !onLogin) router.replace("/login");
  }, [role, onLogin, router]);
  if (onLogin || role === "admin" || role === "customer") return <>{children}</>;
  return <p className="note" role="status">{role === "loading" ? "Loading…" : "Taking you to the login page…"}</p>;
}
