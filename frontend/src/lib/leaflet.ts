// Leaflet 를 CDN(unpkg)에서 필요 시점에 1회 로드. npm 의존성 없이 지도 핀 UI 사용.
// 지도 타일(OSM)은 어차피 온라인 필요 → Leaflet 자체도 CDN 으로 일관.

const LEAFLET_VERSION = "1.9.4";
const CSS_URL = `https://unpkg.com/leaflet@${LEAFLET_VERSION}/dist/leaflet.css`;
const JS_URL = `https://unpkg.com/leaflet@${LEAFLET_VERSION}/dist/leaflet.js`;

// 사용하는 부분만 최소 타입화.
export interface LatLng {
  lat: number;
  lng: number;
}
export interface LeafletMap {
  setView(center: [number, number], zoom: number): LeafletMap;
  on(event: "click", handler: (e: { latlng: LatLng }) => void): void;
  remove(): void;
  invalidateSize(): void;
}
export interface LeafletMarker {
  addTo(map: LeafletMap): LeafletMarker;
  setLatLng(latlng: [number, number]): LeafletMarker;
  getLatLng(): LatLng;
  on(event: "dragend", handler: () => void): void;
}
export interface LeafletStatic {
  map(el: HTMLElement, options?: Record<string, unknown>): LeafletMap;
  tileLayer(url: string, options?: Record<string, unknown>): { addTo(map: LeafletMap): unknown };
  marker(latlng: [number, number], options?: { draggable?: boolean }): LeafletMarker;
}

declare global {
  interface Window {
    L?: LeafletStatic;
  }
}

let loadPromise: Promise<LeafletStatic> | null = null;

export function loadLeaflet(): Promise<LeafletStatic> {
  if (window.L) return Promise.resolve(window.L);
  if (loadPromise) return loadPromise;

  loadPromise = new Promise<LeafletStatic>((resolve, reject) => {
    // CSS (한 번만)
    if (!document.querySelector(`link[data-leaflet]`)) {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = CSS_URL;
      link.setAttribute("data-leaflet", "");
      document.head.appendChild(link);
    }
    const script = document.createElement("script");
    script.src = JS_URL;
    script.async = true;
    script.onload = () => {
      if (window.L) resolve(window.L);
      else reject(new Error("Leaflet 로드 후에도 window.L 없음"));
    };
    script.onerror = () => reject(new Error("Leaflet CDN 로드 실패 (오프라인?)"));
    document.head.appendChild(script);
  });
  return loadPromise;
}
