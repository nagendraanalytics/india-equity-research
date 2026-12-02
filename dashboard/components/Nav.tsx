"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { apiPost } from "../lib/api";
import { AUTH_EVENT, clearToken, getToken } from "../lib/auth";

import { FAMILIES } from "../lib/algos";
import { useRole } from "../lib/useRole";

type Item = { href: string; label: string; match?: (p: string) => boolean; sub?: Array<{ href: string; label: string }> };
type Group = { title: string; items: Item[] };

const MARKET: Group = { title: "Market", items: [
  { href: "/today", label: "Today" },
  { href: "/report", label: "Market report" },
  { href: "/overview", label: "Overview", sub: [{ href: "/overview", label: "Market board" }, { href: "/overview/analysis", label: "Full analysis" }] },
  { href: "/sectors", label: "Sectors" },
  { href: "/discover", label: "Discover" },
  { href: "/stocks", label: "Stocks" },
  { href: "/plan", label: "My plan" },
  { href: "/forecast", label: "Forecast" },
  { href: "/signals", label: "Signals" },
  { href: "/watchlist", label: "Watchlist" },
  { href: "/holdings", label: "My holdings" },
  { href: "/learn", label: "Learn" },
] };

/** Operations and engineering menus: shown only to administrators, behind a toggle. */
const ADMIN: Group = { title: "Admin", items: [
  { href: "/console", label: "Agent console", match: (p) => p === "/console" || p.startsWith("/analyst") || p.startsWith("/company") },
  { href: "/fleet", label: "Fleet" },
  { href: "/pipeline", label: "Pipeline" },
  { href: "/sources", label: "Sources" },
  { href: "/algorithms", label: "Algorithms", sub: FAMILIES.map((f) => ({ href: `/algorithms/family/${f.id}`, label: f.label })) },
] };

const inItem = (it: Item, p: string) => (it.match ? it.match(p) : p === it.href || p.startsWith(it.href + "/"));

export function Nav() {
  const path = usePathname() ?? "";
  const [open, setOpen] = useState(false);
  const isAdmin = useRole() === "admin";
  const onAdmin = isAdmin && ADMIN.items.some((it) => inItem(it, path));
  const [adminOpen, setAdminOpen] = useState(onAdmin);
  const showAdmin = adminOpen || onAdmin;
  const close = () => setOpen(false);
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => {
    const sync = () => setSignedIn(getToken() !== null);
    sync();
    window.addEventListener(AUTH_EVENT, sync);
    return () => window.removeEventListener(AUTH_EVENT, sync);
  }, []);
  const logout = async () => {
    try { await apiPost("/auth/logout"); } catch { /* the token is dropped here either way */ }
    clearToken();
  };
  const renderGroup = (g: Group) => (
          <div className="side-group" key={g.title}>
            {g.title ? <p className="side-title">{g.title}</p> : null}
            {g.items.map((it) => {
              const here = inItem(it, path);
              const subCurrent = it.sub?.some((s) => s.href === path || (s.href !== it.href && path.startsWith(s.href + "/")));
              const current = subCurrent ? "true" : here ? "page" : undefined;
              return (
                <div key={it.href}>
                  <Link href={it.href} onClick={close} className="side-link" aria-current={current}>{it.label}</Link>
                  {it.sub && here ? (
                    <div className="side-sub">
                      {it.sub.map((s) => {
                        const on = s.href === path || (s.href !== it.href && path.startsWith(s.href + "/"));
                        return <Link key={s.href} href={s.href} onClick={close} aria-current={on ? "page" : undefined}>{s.label}</Link>;
                      })}
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
  );
  return (
    <aside className={`side${open ? " open" : ""}`}>
      <div className="side-top">
        <strong className="brand">India equity research</strong>
        <button type="button" className="side-btn" aria-expanded={open} aria-controls="side-nav" onClick={() => setOpen(!open)}>Menu</button>
      </div>
      <nav id="side-nav" className="side-nav" aria-label="Main">
        {renderGroup(MARKET)}
        {isAdmin ? (
          <div className="side-group">
            <button type="button" className="side-title side-admin" aria-expanded={showAdmin} onClick={() => setAdminOpen(!showAdmin)}>Admin</button>
            {showAdmin ? renderGroup({ ...ADMIN, title: "" }) : null}
          </div>
        ) : null}
      </nav>
      <div className="side-account">
        {signedIn
          ? <>
              <Link href="/account" onClick={close} className="side-link" aria-current={path === "/account" ? "page" : undefined}>Account</Link>
              <button type="button" className="side-link" onClick={logout}>Log out</button>
            </>
          : <Link href="/login" onClick={close} className="side-link">Log in</Link>}
      </div>
      <p className="side-foot note">Research tool for personal use. Not investment advice.</p>
    </aside>
  );
}
