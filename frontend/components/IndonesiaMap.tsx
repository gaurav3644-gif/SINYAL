"use client";

import { useEffect, useRef, useState } from "react";
import type { FeatureCollection, MapProperty, MapLayers, MapOverlayKind } from "@/lib/types";

type Props = {
  geo: FeatureCollection | null;
  signals?: Record<string, MapProperty>;
  selected?: string;
  provinceMode?: boolean;
  availableProvinces?: string[];
  overlay?: MapLayers | null;
  overlayKind?: MapOverlayKind;
  onSelect: (code: string) => void;
};

export default function IndonesiaMap({ geo, signals = {}, selected, provinceMode = false, availableProvinces = [], overlay, overlayKind = "none", onSelect }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const mapRef = useRef<import("leaflet").Map | null>(null);
  const layerRef = useRef<import("leaflet").GeoJSON | null>(null);
  const overlayRef = useRef<import("leaflet").LayerGroup | null>(null);
  const callbackRef = useRef(onSelect);
  const [ready, setReady] = useState(0);
  callbackRef.current = onSelect;

  useEffect(() => {
    if (!geo || !host.current) return;
    let live = true;
    let mountedMap: import("leaflet").Map | null = null;
    import("leaflet").then(L => {
      if (!live || !host.current) return;
      // Draw the 514 district polygons on one canvas instead of hundreds of SVG paths.
      // Leaflet's canvas renderer still handles polygon clicks and tooltips.
      const map = L.map(host.current, { zoomSnap: 0.25, scrollWheelZoom: false, preferCanvas: true }).setView([-2.5, 118], 5);
      mountedMap = map;
      mapRef.current = map;
      map.attributionControl.addAttribution('Boundaries: geoBoundaries (CC BY 3.0 IGO)');
      const tiles = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
        maxZoom: 12, opacity: 0.65,
        attribution: "Tiles © Esri, HERE, Garmin, © OpenStreetMap contributors",
      }).addTo(map);
      let failures = 0;
      tiles.on("tileerror", () => { if (live && ++failures >= 3 && map.hasLayer(tiles)) map.removeLayer(tiles); });
      const layer = L.geoJSON(geo as GeoJSON.GeoJsonObject, {
        style: () => ({ color: "#929c9c", weight: 0.55, fillColor: "#eef1f0", fillOpacity: 0.8 }),
        onEachFeature(feature, polygon) {
          const code = String(feature.properties?.kode || "");
          polygon.bindTooltip(String(feature.properties?.nama || code), { sticky: true });
          polygon.on("click", () => callbackRef.current(provinceMode ? code.slice(0, 2) : code));
        },
      }).addTo(map);
      layerRef.current = layer;
      overlayRef.current = L.layerGroup().addTo(map);
      setReady(value => value + 1);
      map.fitBounds(layer.getBounds(), { padding: [12, 12] });
    });
    return () => {
      live = false;
      mountedMap?.remove();
      if (mapRef.current === mountedMap) mapRef.current = null;
      layerRef.current = null;
      overlayRef.current = null;
    };
  }, [geo, provinceMode]);

  useEffect(() => {
    const layer = layerRef.current;
    if (!layer) return;
    const available = new Set(availableProvinces);
    layer.eachLayer(item => {
      const polygon = item as import("leaflet").Path & { feature?: GeoJSON.Feature };
      const code = String(polygon.feature?.properties?.kode || "");
      const province = code.slice(0, 2);
      const score = signals[code]?.skor;
      const active = selected === (provinceMode ? province : code);
      const fill = provinceMode
        ? (active ? "#48645e" : available.has(province) ? "#d9e5df" : "#edf1f0")
        : (score === 3 ? "#e11d48" : score === 2 ? "#ff9b3d" : score === 1 ? "#ffe680" : score === 0 ? "#e5edf8" : "#f8fafc");
      polygon.setStyle({ color: active ? "#253a38" : "#939f9f", weight: active ? 2 : 0.6,
        fillColor: fill, fillOpacity: score === null && !provinceMode ? 0.4 : 0.85 });
    });
  }, [signals, selected, provinceMode, availableProvinces, ready]);

  useEffect(() => {
    const map = mapRef.current, polygons = layerRef.current, group = overlayRef.current;
    if (!map || !polygons || !group) return;
    group.clearLayers();
    if (!overlay || overlayKind === "none" || !overlay.layers[overlayKind]?.available) return;
    let live = true;
    import("leaflet").then(L => {
      if (!live || overlayRef.current !== group) return;
      const points = overlay.layers[overlayKind].points;
      polygons.eachLayer(item => {
        const polygon = item as import("leaflet").Polygon & { feature?: GeoJSON.Feature };
        const code = String(polygon.feature?.properties?.kode || "");
        const value = points[code]?.value;
        if (value == null || (overlayKind === "fire" && value === 0)) return;
        const radius = overlayKind === "fire" ? 4 + Math.min(12, Math.sqrt(value) * 1.7)
          : overlayKind === "rainfall" ? 3 + Math.min(9, value / 30)
          : 3 + Math.min(10, Math.sqrt(value / 100000));
        const color = overlayKind === "fire" ? "#b94d29" : overlayKind === "rainfall" ? "#147f92" : "#6a5791";
        L.circleMarker(polygon.getBounds().getCenter(), { radius, color: "#fff", weight: 1.2,
          fillColor: color, fillOpacity: 0.78, interactive: false }).addTo(group);
      });
    });
    return () => { live = false; group.clearLayers(); };
  }, [overlay, overlayKind, ready]);

  return <div className="map-host" ref={host} aria-label="Map of Indonesia"/>;
}
