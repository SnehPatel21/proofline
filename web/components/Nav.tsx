"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGES = [["/", "Results"], ["/evidence/", "Evidence"], ["/compare/", "Compare"], ["/failures/", "Failures"], ["/replay/", "Browser replay"], ["/keel/", "Plant tools"], ["/editor/", "Résumé editor"]] as const;

export function Nav() {
  const here = usePathname();
  return (
    <header className="top">
      <div className="wrap">
        <Link href="/" className="brand">
          <svg width="30" height="16" viewBox="0 0 30 16" fill="none" aria-hidden="true">
            <path d="M5 11.5C12 11.5 18 4.5 25 4.5" stroke="var(--accent)" strokeWidth="2" strokeLinecap="round" />
            <circle cx="4" cy="11.5" r="3" fill="var(--ink)" /><circle cx="26" cy="4.5" r="3" fill="var(--accent)" />
          </svg>
          Proofline
        </Link>
        <nav aria-label="Main">
          {PAGES.map(([href, name]) => (
            <Link key={href} href={href} aria-current={(href === "/" ? here === "/" : here.startsWith(href)) ? "page" : undefined}>{name}</Link>
          ))}
        </nav>
        <Link href="/break/" className="button primary small">Break my AI</Link>
      </div>
    </header>
  );
}
