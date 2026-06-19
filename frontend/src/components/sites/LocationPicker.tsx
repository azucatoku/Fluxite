import { useEffect, useRef, useState } from "react";
import { Search, MapPin, Loader2 } from "lucide-react";
import { geocodeSearch, type GeocodeResult } from "@/api/geocoding";
import {
  loadLeaflet,
  type LeafletMap,
  type LeafletMarker,
  type LeafletStatic,
} from "@/lib/leaflet";
import type { SiteLocationPayload } from "@/types";

const OSM_TILE = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
const DEFAULT_CENTER: [number, number] = [35.6917, 139.6996]; // 도쿄 신주쿠 (적재 site 기준)

const round6 = (n: number) => +n.toFixed(6);

interface Props {
  value: SiteLocationPayload | null;
  onChange: (loc: SiteLocationPayload) => void;
}

/**
 * 지명 검색(Open-Meteo geocoding) + Leaflet 지도 드래그 핀으로 정밀 좌표 선택. (Claude Design)
 * 좌표 변경은 모두 onChange 로만 흐르고, 부모 value 가 진실의 원천 — value 효과가 지도/핀 동기화.
 */
export function LocationPicker({ value, onChange }: Props) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<GeocodeResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);

  const mapDivRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const markerRef = useRef<LeafletMarker | null>(null);
  const LRef = useRef<LeafletStatic | null>(null);
  const valueRef = useRef(value);
  valueRef.current = value;
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const emit = (lat: number, lng: number) => {
    const prev = valueRef.current;
    onChangeRef.current({
      latitude: round6(lat),
      longitude: round6(lng),
      label: prev?.label ?? "",
      timezone: prev?.timezone ?? "Asia/Seoul",
    });
  };

  const placeMarker = (lat: number, lng: number) => {
    const L = LRef.current;
    const map = mapRef.current;
    if (!L || !map) return;
    if (markerRef.current) {
      markerRef.current.setLatLng([lat, lng]);
    } else {
      const m = L.marker([lat, lng], { draggable: true }).addTo(map);
      m.on("dragend", () => {
        const p = m.getLatLng();
        emit(p.lat, p.lng);
      });
      markerRef.current = m;
    }
  };

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults([]);
      return;
    }
    setSearching(true);
    const t = setTimeout(() => {
      geocodeSearch(q)
        .then(setResults)
        .catch(() => setResults([]))
        .finally(() => setSearching(false));
    }, 400);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    let disposed = false;
    loadLeaflet()
      .then((L) => {
        if (disposed || !mapDivRef.current || mapRef.current) return;
        LRef.current = L;
        const v = valueRef.current;
        const center: [number, number] = v ? [v.latitude, v.longitude] : DEFAULT_CENTER;
        const map = L.map(mapDivRef.current).setView(center, v ? 13 : 9);
        L.tileLayer(OSM_TILE, { attribution: OSM_ATTR, maxZoom: 19 }).addTo(map);
        mapRef.current = map;
        map.on("click", (e) => emit(e.latlng.lat, e.latlng.lng));
        if (v) placeMarker(v.latitude, v.longitude);
        setTimeout(() => map.invalidateSize(), 100);
      })
      .catch((err) => setMapError(String(err?.message ?? err)));

    return () => {
      disposed = true;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        markerRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!value || !mapRef.current) return;
    mapRef.current.setView([value.latitude, value.longitude], 13);
    placeMarker(value.latitude, value.longitude);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value?.latitude, value?.longitude]);

  const pick = (r: GeocodeResult) => {
    onChangeRef.current({
      latitude: round6(r.latitude),
      longitude: round6(r.longitude),
      label: r.label,
      timezone: r.timezone,
    });
    setResults([]);
    setQuery(r.label);
  };

  return (
    <div className="col" style={{ gap: 8 }}>
      <div style={{ position: "relative" }}>
        <Search size={15} style={{ position: "absolute", left: 11, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)", pointerEvents: "none" }} />
        <input
          className="input"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="지명 검색 (예: 신주쿠, 히로시마, 강남)"
          style={{ paddingLeft: 32 }}
        />
        {searching && (
          <Loader2 size={15} className="animate-spin" style={{ position: "absolute", right: 11, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }} />
        )}
      </div>

      {results.length > 0 && (
        <ul style={{ maxHeight: 168, overflow: "auto", borderRadius: "var(--r-md)", border: "1px solid var(--border)", background: "var(--elevated)", listStyle: "none", margin: 0, padding: 0 }}>
          {results.map((r, i) => (
            <li key={`${r.latitude},${r.longitude},${i}`}>
              <button type="button" className="geo-opt" onClick={() => pick(r)}>
                <MapPin size={14} style={{ flex: "none", color: "var(--text-muted)" }} />
                <span>{r.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <div
        ref={mapDivRef}
        style={{ height: 224, width: "100%", overflow: "hidden", borderRadius: "var(--r-md)", border: "1px solid var(--border)", background: "var(--bg)", minHeight: "14rem" }}
      />

      {mapError ? (
        <p className="metaline" style={{ color: "var(--critical)" }}>지도 로드 실패: {mapError}</p>
      ) : value ? (
        <p className="metaline">
          좌표 {value.latitude.toFixed(4)}, {value.longitude.toFixed(4)} · {value.timezone}
          {value.label ? ` · ${value.label}` : ""} (핀 드래그·지도 클릭으로 미세 조정)
        </p>
      ) : (
        <p className="metaline">지명을 검색하거나 지도를 클릭해 위치를 지정하세요.</p>
      )}
    </div>
  );
}
