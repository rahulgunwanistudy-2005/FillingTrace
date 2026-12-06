"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { API } from "@/lib/format";
import type { Fact, Review, ScenarioSummary } from "@/lib/types";

interface Ctx {
  review: Review | null;
  trueReview: Review | null;
  scenarios: ScenarioSummary[];
  scenarioId: string | null;
  setScenario: (id: string | null) => void;
  loading: boolean;
  error: string | null;
  retry: () => void;
  selected: string | null;
  select: (key: string | null) => void;
  fact: (key: string | null | undefined) => Fact | undefined;
  panelOpen: boolean;
  setPanelOpen: (v: boolean) => void;
  announce: string;
}

const ReviewCtx = createContext<Ctx | null>(null);

export function useReview(): Ctx {
  const c = useContext(ReviewCtx);
  if (!c) throw new Error("useReview outside provider");
  return c;
}

async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${path} returned HTTP ${r.status}`);
  return (await r.json()) as T;
}

export function ReviewProvider({ children }: { children: React.ReactNode }) {
  const [trueReview, setTrue] = useState<Review | null>(null);
  const [scenarioReview, setScenarioReview] = useState<Review | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenarioId, setScenarioId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const [announce, setAnnounce] = useState("");
  const [attempt, setAttempt] = useState(0);
  const reqId = useRef(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    Promise.all([getJSON<Review>("/api/review"), getJSON<{ scenarios: ScenarioSummary[] }>("/api/scenarios")])
      .then(([r, s]) => {
        if (!alive) return;
        setTrue(r);
        setScenarios(s.scenarios);
      })
      .catch((e: Error) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [attempt]);

  useEffect(() => {
    const p = new URLSearchParams(window.location.search).get("fact");
    if (p) setSelected(p);
  }, []);

  const setScenario = useCallback((id: string | null) => {
    setScenarioId(id);
    if (!id) {
      setScenarioReview(null);
      setAnnounce("Test mode off. Showing true-source filing data.");
      return;
    }
    const my = ++reqId.current;
    setLoading(true);
    getJSON<Review>(`/api/scenarios/${encodeURIComponent(id)}`)
      .then((r) => {
        if (my !== reqId.current) return;
        setScenarioReview(r);
        setAnnounce(`Test mode on: ${r.scenario?.title}. Data shown is a controlled mutation, not a filing.`);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const review = scenarioId ? scenarioReview : trueReview;

  const byKey = useMemo(() => {
    const m = new Map<string, Fact>();
    review?.facts.forEach((f) => m.set(f.key, f));
    return m;
  }, [review]);

  const fact = useCallback((key: string | null | undefined) => (key ? byKey.get(key) : undefined), [byKey]);

  const select = useCallback(
    (key: string | null) => {
      setSelected(key);
      const url = new URL(window.location.href);
      if (key) url.searchParams.set("fact", key);
      else url.searchParams.delete("fact");
      window.history.replaceState(null, "", url.toString());
      if (key) {
        const f = byKey.get(key);
        if (f) setAnnounce(`Source shown: ${f.label}, ${f.period}, ${f.raw_text || f.status}, page ${f.locator.printed_page}.`);
        if (window.matchMedia("(max-width: 1099px)").matches) setPanelOpen(true);
      }
    },
    [byKey],
  );

  const value: Ctx = {
    review,
    trueReview,
    scenarios,
    scenarioId,
    setScenario,
    loading,
    error,
    retry: () => setAttempt((a) => a + 1),
    selected,
    select,
    fact,
    panelOpen,
    setPanelOpen,
    announce,
  };
  return <ReviewCtx.Provider value={value}>{children}</ReviewCtx.Provider>;
}
