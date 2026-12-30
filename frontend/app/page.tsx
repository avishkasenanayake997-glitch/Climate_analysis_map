"use client";

import dynamic from "next/dynamic";
import Image from "next/image";
import { useEffect, useState } from "react";
import { Crosshair, Loader2, Search } from "lucide-react";
import { HazardCards } from "@/components/hazard-cards";
import { fetchReport, searchPlaces } from "@/lib/api";
import type { Coords, Place, Report } from "@/lib/types";

const SiteMap = dynamic(() => import("@/components/site-map"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center rounded-2xl bg-mint-100 text-sm text-ink-500">Loading map…</div>,
});

type Result = { coords: Coords; title: string; report: Report; checkedAt: Date };

function parseCoords(lat: string, lon: string): Coords | null {
  if (!lat.trim() || !lon.trim()) return null;
  const la = Number(lat);
  const lo = Number(lon);
  return Math.abs(la) <= 90 && Math.abs(lo) <= 180 ? { lat: la, lon: lo } : null;
}

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong. Try again.");
const dateTime = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export default function ImpactMapPage() {
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [placeName, setPlaceName] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);

  const selected = parseCoords(lat, lon);

  // Search as the user types; skip when the text is just the place they picked.
  useEffect(() => {
    const q = query.trim();
    setSearchError(null);
    if (q.length < 2 || q === placeName) {
      setPlaces(null);
      return;
    }
    const ctrl = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const items = await searchPlaces(q, ctrl.signal);
        if (!ctrl.signal.aborted) setPlaces(items);
      } catch (e) {
        if (ctrl.signal.aborted) return;
        setPlaces(null);
        setSearchError(message(e));
      }
    }, 350);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [query, placeName]);

  function pickOnMap(c: Coords) {
    setLat(String(c.lat));
    setLon(String(c.lon));
    setPlaceName(null);
    setQuery("");
    setError(null);
  }

  function pickPlace(p: Place) {
    setLat(String(Number(p.latitude.toFixed(4))));
    setLon(String(Number(p.longitude.toFixed(4))));
    setPlaceName(p.name);
    setQuery(p.name);
    setPlaces(null);
    setError(null);
  }

  async function check(e: React.FormEvent) {
    e.preventDefault();
    if (running) return;
    if (!selected) {
      setError("Choose a place, or enter a latitude from -90 to 90 and a longitude from -180 to 180.");
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const report = await fetchReport(selected);
      setResult({ coords: selected, title: placeName ?? `${selected.lat}, ${selected.lon}`, report, checkedAt: new Date() });
    } catch (err) {
      setError(message(err));
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="mx-auto max-w-[1120px] px-4 pb-16 sm:px-6">
      <header className="flex items-center gap-2.5 border-b border-ink-200 py-4">
        <Image src="/brand/logo-mark.png" alt="" width={30} height={30} priority />
        <span className="font-display font-bold text-forest-900">IM~pact-A</span>
      </header>

      <main>
        <h1 className="mt-6 font-display text-3xl font-bold tracking-tight text-forest-900">Impact map</h1>
        <p className="mt-1 text-sm text-ink-500">Click the map or search for a place to check its climate risks.</p>

        <div className="mt-6 grid gap-4 lg:grid-cols-[1fr_284px]">
          <div className="h-[380px] lg:h-[467px]">
            <SiteMap selected={selected} onPick={pickOnMap} />
          </div>

          <form onSubmit={check} noValidate className="rounded-2xl bg-forest-900 p-5 text-white">
            <label htmlFor="place" className="mb-2 block text-sm">Location</label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-300" aria-hidden />
              <input
                id="place"
                className="input pl-9"
                placeholder="Search for a place"
                autoComplete="off"
                maxLength={120}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== "Enter" || !places?.length) return;
                  e.preventDefault();
                  pickPlace(places[0]);
                }}
              />
            </div>
            <div aria-live="polite">
              {searchError && <p className="mt-2 text-xs text-amber-300">{searchError}</p>}
              {places?.length === 0 && <p className="mt-2 text-xs text-mint-200">No matches. Try another spelling or enter coordinates.</p>}
            </div>
            {!!places?.length && (
              <ul className="mt-2 max-h-48 overflow-auto rounded-lg bg-forest-800 text-sm">
                {places.map((p) => (
                  <li key={`${p.latitude},${p.longitude}`}>
                    <button type="button" className="w-full px-3 py-2 text-left hover:bg-forest-700 focus-visible:bg-forest-700 focus-visible:outline-none" onClick={() => pickPlace(p)}>
                      {p.name}
                      <span className="block text-xs text-mint-200">{[p.admin1, p.country].filter(Boolean).join(", ")}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <fieldset className="mt-5">
              <legend className="mb-2 text-sm">Coordinates</legend>
              <div className="flex gap-2">
                <input aria-label="Latitude" className="input" placeholder="Latitude" value={lat} onChange={(e) => { setLat(e.target.value); setPlaceName(null); }} />
                <input aria-label="Longitude" className="input" placeholder="Longitude" value={lon} onChange={(e) => { setLon(e.target.value); setPlaceName(null); }} />
              </div>
            </fieldset>

            <button
              type="submit"
              disabled={running}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-amber-500 px-4 py-2 text-sm font-semibold text-forest-950 transition hover:bg-amber-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white disabled:cursor-wait disabled:opacity-70"
            >
              {running ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Crosshair className="h-4 w-4" aria-hidden />}
              {running ? "Checking…" : "Check location"}
            </button>
            {running && <p role="status" className="mt-2 text-xs text-mint-200">Getting live climate data. A new location can take up to a minute.</p>}
            {error && <p role="alert" className="mt-3 text-sm text-amber-300">{error}</p>}
          </form>
        </div>

        {result && (
          <section className="mt-9" aria-labelledby="result-title">
            <h2 id="result-title" className="font-display text-xl font-bold text-forest-900">{result.title}</h2>
            <p className="mb-5 mt-1 text-xs text-ink-500">
              Checked on {dateTime.format(result.checkedAt)}. Location {result.coords.lat}, {result.coords.lon}
            </p>
            <HazardCards report={result.report} />
          </section>
        )}
      </main>
    </div>
  );
}
