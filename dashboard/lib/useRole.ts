"use client";
import { useEffect, useState } from "react";

import { apiGet } from "./api";
import { AUTH_EVENT, getToken } from "./auth";
import type { Me } from "./types";

/** "loading" until we know; "signed-out" when there is no token or the server rejects it. */
export type Role = "loading" | "signed-out" | "customer" | "admin";

/** Who is looking, asked of the server (never trusted from the browser). Re-checks on sign-in/out. */
export function useRole(): Role {
  const [role, setRole] = useState<Role>("loading");
  useEffect(() => {
    let live = true;
    const check = () => {
      if (getToken() === null) { setRole("signed-out"); return; }
      setRole("loading");        // a fresh login is not "signed out" while the server confirms it
      apiGet<Me>("/auth/me").then(
        (me) => live && setRole(me.role === "admin" ? "admin" : "customer"),
        () => live && setRole("signed-out"),
      );
    };
    check();
    window.addEventListener(AUTH_EVENT, check);
    return () => { live = false; window.removeEventListener(AUTH_EVENT, check); };
  }, []);
  return role;
}
