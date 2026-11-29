import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Nav } from "../components/Nav";
import "./globals.css";

export const metadata: Metadata = { title: "India equity research" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className="shell">
          <Nav />
          <main>{children}</main>
        </div>
      </body>
    </html>
  );
}
