import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Nav } from "../components/Nav";
import { RequireLogin } from "../components/RequireLogin";
import "./globals.css";

export const metadata: Metadata = { title: "India equity research" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="shell">
          <Nav />
          <main><RequireLogin>{children}</RequireLogin></main>
        </div>
      </body>
    </html>
  );
}
