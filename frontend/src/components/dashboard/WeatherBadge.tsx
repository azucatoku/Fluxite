import {
  Sun,
  Cloud,
  CloudSun,
  CloudFog,
  CloudDrizzle,
  CloudRain,
  CloudSnow,
  CloudLightning,
  type LucideIcon,
} from "lucide-react";
import type { WeatherPayload } from "@/types";

// WMO weather code → 아이콘 + 한글 라벨.
function describe(code: number | null | undefined): { Icon: LucideIcon; label: string; clear: boolean } {
  if (code == null) return { Icon: Cloud, label: "—", clear: false };
  if (code === 0) return { Icon: Sun, label: "맑음", clear: true };
  if (code <= 2) return { Icon: CloudSun, label: "구름 조금", clear: true };
  if (code === 3) return { Icon: Cloud, label: "흐림", clear: false };
  if (code <= 48) return { Icon: CloudFog, label: "안개", clear: false };
  if (code <= 57) return { Icon: CloudDrizzle, label: "이슬비", clear: false };
  if (code <= 67) return { Icon: CloudRain, label: "비", clear: false };
  if (code <= 77) return { Icon: CloudSnow, label: "눈", clear: false };
  if (code <= 82) return { Icon: CloudRain, label: "소나기", clear: false };
  if (code <= 86) return { Icon: CloudSnow, label: "눈 소나기", clear: false };
  return { Icon: CloudLightning, label: "뇌우", clear: false };
}

interface Props {
  weather: WeatherPayload | null | undefined;
  className?: string;
}

/** 날씨 칩 — 디자인 chip-mono (모노 라벨, 맑음=앰버 아이콘). */
export function WeatherBadge({ weather, className }: Props) {
  if (!weather) return null;
  const { Icon, label, clear } = describe(weather.weather_code);
  const temp = weather.temperature;
  return (
    <span className={`chip-mono ${className ?? ""}`}>
      <Icon size={14} style={{ color: clear ? "var(--caution)" : "var(--text-secondary)" }} />
      {temp != null && <span>{Math.round(temp)}°</span>} {label}
    </span>
  );
}
