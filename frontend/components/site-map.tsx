"use client";

import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import type { Coords } from "@/lib/types";

export default function SiteMap({ selected, onPick }: { selected: Coords | null; onPick: (c: Coords) => void }) {
  const el = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<L.Map | null>(null);
  const pick = useRef(onPick);
  useEffect(() => {
    pick.current = onPick;
  }, [onPick]);

  useEffect(() => {
    if (!el.current) return;
    const m = L.map(el.current, { center: [15, 20], zoom: 2, worldCopyJump: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 18, attribution: "&copy; OpenStreetMap contributors" }).addTo(m);
    m.on("click", (e: L.LeafletMouseEvent) => {
      const p = e.latlng.wrap();
      pick.current({ lat: Number(p.lat.toFixed(4)), lon: Number(p.lng.toFixed(4)) });
    });
    setMap(m);
    return () => {
      m.remove();
      setMap(null);
    };
  }, []);

  const lat = selected?.lat;
  const lon = selected?.lon;
  useEffect(() => {
    if (!map || lat === undefined || lon === undefined) return;
    const marker = L.circleMarker([lat, lon], { radius: 8, color: "#0f2f25", weight: 4, fillColor: "#8fbfa8", fillOpacity: 1 }).addTo(map);
    if (map.getZoom() < 5) map.setView([lat, lon], 6);
    else map.panTo([lat, lon]);
    return () => {
      marker.remove();
    };
  }, [map, lat, lon]);

  return <div ref={el} className="h-full w-full rounded-2xl bg-mint-100" role="application" aria-label="Map. Click to choose a location." />;
}
