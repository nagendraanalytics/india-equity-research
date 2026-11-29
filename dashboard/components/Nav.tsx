"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { FAMILIES } from "../lib/algos";

type Item = { href: string; label: string; match?: (p: string) => boolean; sub?: Array<{ href: string; label: string }> };
type Group = { title: string; items: Item[] };

const GROUPS: Group[] = [
  { title: "Market", items: [
    { href: "/today", label: "Today" },
    { href: "/overview", label: "Overview", sub: [{ href: "/overview", label: "Market board" }, { href: "/overview/analysis", label: "Full analysis" }] },
    { href: "/sectors", label: "Sectors" },
    { href: "/stocks", label: "Stocks" },
    { href: "/signals", label: "Signals" },
  ] },
  { title: "Analysis", items: [
    { href: "/algorithms", label: "Algorithms", sub: FAMILIES.map((f) => ({ href: `/algorithms/family/${f.id}`, label: f.label })) },
  ] },
  { title: "Operations", items: [
    { href: "/", label: "Agent console", match: (p) => p === "/" || p.startsWith("/analyst") || p.startsWith("/company") },
    { href: "/fleet", label: "Fleet" },
    { href: "/pipeline", label: "Pipeline" },
    { href: "/sources", label: "Sources" },
  ] },
];

const inItem = (it: Item, p: string) => (it.match ? it.match(p) : p === it.href || p.startsWith(it.href + "/"));

export function Nav() {
  const path = usePathname() ?? "";
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <aside className={`side${open ? " open" : ""}`}>
      <div className="side-top">
        <strong className="brand">India equity research</strong>
        <button type="button" className="side-btn" aria-expanded={open} aria-controls="side-nav" onClick={() => setOpen(!open)}>Menu</button>
      </div>
      <nav id="side-nav" className="side-nav" aria-label="Main">
        {GROUPS.map((g) => (
          <div className="side-group" key={g.title}>
            <p className="side-title">{g.title}</p>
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
        ))}
      </nav>
      <p className="side-foot note">Research tool for personal use. Not investment advice.</p>
    </aside>
  );
}
