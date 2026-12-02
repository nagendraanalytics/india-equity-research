"use client";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { ChartTips } from "./ChartTips";
import { Nav } from "./Nav";
import { RequireLogin } from "./RequireLogin";

/** The page frame: side menu plus content. The login page stands alone, with no menu. */
export function Shell({ children }: { children: ReactNode }) {
  const bare = (usePathname() ?? "") === "/login";
  return (
    <div className={bare ? "shell shell-bare" : "shell"}>
      <ChartTips />
      {bare ? null : <Nav />}
      <main><RequireLogin>{children}</RequireLogin></main>
    </div>
  );
}
