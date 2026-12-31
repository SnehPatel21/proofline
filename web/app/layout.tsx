import "@fontsource-variable/ibm-plex-sans";
import "@fontsource/ibm-plex-serif/400.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./globals.css";
import type { Metadata, Viewport } from "next";
import { Nav } from "@/components/Nav";
import { LICENCE, PYODIDE, REPOSITORY, VITAMINC, VITAMINC_LICENCE } from "@/lib/site";

export const metadata: Metadata = {
  title: { default: "Proofline: does the evidence say so?", template: "%s | Proofline" },
  description: "Proofline checks whether every claim an AI writes and every tool call it makes is backed by the evidence, and shows where it fails.",
};
export const viewport: Viewport = { themeColor: [{ media: "(prefers-color-scheme: light)", color: "#ffffff" }, { media: "(prefers-color-scheme: dark)", color: "#161a21" }] };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <Nav />
        <main id="main" className="wrap">{children}</main>
        <footer className="foot">
          <div className="wrap">
            <span>The people, companies and plants here are invented, except in the claims by other people. Those come from <a href={VITAMINC}>VitaminC</a>, which quotes Wikipedia (<a href={VITAMINC_LICENCE}>CC BY-SA 3.0</a>). Results come from the run files in the repository.</span>
            <span>Built by Sneh Patel. <a href={REPOSITORY}>Source code</a>, <a href={LICENCE}>MIT licence</a>. The checks run in <a href={PYODIDE}>Pyodide</a> (MPL 2.0).</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
