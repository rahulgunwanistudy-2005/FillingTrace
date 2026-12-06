"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReviewProvider, useReview } from "./ReviewContext";
import { EvidencePane } from "./EvidencePane";
import { shortHash } from "@/lib/format";

const NAV = [
  { href: "/", label: "Review brief" },
  { href: "/rollforward/", label: "Roll-forward" },
  { href: "/comparative/", label: "Comparative" },
  { href: "/evidence/", label: "Evidence & exports" },
];

function Masthead() {
  const path = usePathname();
  const { review, trueReview } = useReview();
  const cc = review?.check_counts;
  const total = review ? review.checks.length : 0;
  return (
    <header className="masthead">
      <div className="masthead-inner">
        <div className="brand">
          <Link href="/" className="wordmark">
            FilingTrace
          </Link>
          <p className="brand-sub">
            Disclosure review · JPMorgan Chase &amp; Co. · consumer, excluding credit card, nonaccrual loans · FY2023–FY2025
          </p>
        </div>
        <div className="mast-meta" aria-label="Review status">
          {cc && (
            <span className={`pill ${cc.fail ? "pill-fail" : ""}`}>
              {cc.pass}/{total} controls pass
            </span>
          )}
          {trueReview && (
            <span className="pill mono" title={`Review digest ${trueReview.digest}`}>
              digest {shortHash(trueReview.digest, 10)}
            </span>
          )}
        </div>
      </div>
      <nav aria-label="Views" className="tabs">
        {NAV.map((n) => {
          const active = n.href === "/" ? path === "/" : path?.startsWith(n.href.replace(/\/$/, ""));
          return (
            <Link key={n.href} href={n.href} aria-current={active ? "page" : undefined} className="tab">
              {n.label}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}

function TestBanner() {
  const { review, scenarioId, setScenario } = useReview();
  if (!scenarioId || !review?.test_mode) return null;
  return (
    <div className="test-banner" role="status">
      <strong>Test mode · TEST DATA</strong>
      <span>{review.scenario?.title}. A controlled mutation of a local excerpt copy; the filings and exports are untouched.</span>
      <button type="button" className="btn btn-on-dark" onClick={() => setScenario(null)}>
        Exit test mode
      </button>
    </div>
  );
}

function LiveRegion() {
  const { announce } = useReview();
  return (
    <div className="sr-only" aria-live="polite" role="status">
      {announce}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <ReviewProvider>
      <a href="#main" className="skip">
        Skip to content
      </a>
      <Masthead />
      <TestBanner />
      <div className="workspace">
        <main id="main" tabIndex={-1}>
          {children}
        </main>
        <EvidencePane />
      </div>
      <footer className="colophon">
        <p>
          FilingTrace is an independent portfolio project by Rahul Gunwani built on publicly filed SEC documents. It is not affiliated with or endorsed by
          JPMorgan Chase &amp; Co. or the SEC. Figures are USD millions as published; nothing here is investment advice.
        </p>
      </footer>
      <LiveRegion />
    </ReviewProvider>
  );
}
