"""
Open-Meteo 날씨 어댑터 — 무료·API 키 불필요·전세계. plain requests (JSON).

교차로 이상감지/예측의 feature 로 쓸 site 위치별 날씨를 받아온다 (요일·시간뿐 아니라
비/기온이 보행·교통량에 큰 영향). 의존성 추가 없음(requests 만).

  - fetch_current        : 현재 날씨 1점 (라이브 적재용)
  - fetch_recent_hourly  : 최근 N일 + 오늘 시간별 (과거 소급 적재용)

주의: Open-Meteo archive-api 는 ERA5 기반이라 ~5일 지연 → 최근 며칠은 forecast API 의
`past_days` 파라미터(reanalysis+forecast 블렌드)가 정확. 그래서 소급도 forecast API 사용.

라이선스: 비상업/오픈소스 무료. https://open-meteo.com/
"""
from __future__ import annotations

import requests
from dataclasses import dataclass
from datetime import datetime

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_VARS = "temperature_2m,precipitation,rain,snowfall,weather_code,relative_humidity_2m,wind_speed_10m,cloud_cover"


@dataclass
class WeatherObs:
    """한 시점의 날씨 관측. timestamp 는 현지(JST/KST) naive — 적재 타임스탬프와 정렬."""
    timestamp: datetime
    temperature: float | None      # °C
    precipitation: float | None    # mm (총 = 비+눈)
    rain: float | None             # mm (비만)
    snowfall: float | None         # cm (눈만)
    weather_code: int | None       # WMO
    humidity: float | None         # %
    wind_speed: float | None       # km/h
    cloud_cover: float | None      # %


def _num(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _code(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def fetch_current(lat: float, lon: float, timezone: str = "auto",
                  timeout: int = 10) -> WeatherObs | None:
    """현재 날씨 1점. 실패하면 None (적재 스킵)."""
    try:
        r = requests.get(FORECAST_URL, params={
            "latitude": lat, "longitude": lon, "current": _VARS, "timezone": timezone,
        }, timeout=timeout)
        r.raise_for_status()
        cur = r.json().get("current") or {}
        if not cur.get("time"):
            return None
        return WeatherObs(
            timestamp=datetime.fromisoformat(cur["time"]),
            temperature=_num(cur.get("temperature_2m")),
            precipitation=_num(cur.get("precipitation")),
            rain=_num(cur.get("rain")),
            snowfall=_num(cur.get("snowfall")),
            weather_code=_code(cur.get("weather_code")),
            humidity=_num(cur.get("relative_humidity_2m")),
            wind_speed=_num(cur.get("wind_speed_10m")),
            cloud_cover=_num(cur.get("cloud_cover")),
        )
    except Exception as e:  # noqa: BLE001 — 날씨 실패가 적재를 막지 않도록
        print(f"[weather] fetch_current 실패 ({lat},{lon}): {e}")
        return None


def fetch_recent_hourly(lat: float, lon: float, timezone: str = "auto",
                        past_days: int = 3, forecast_days: int = 1,
                        timeout: int = 20) -> list[WeatherObs]:
    """최근 past_days 일 + forecast_days 일의 시간별 날씨 (과거 소급 적재용). 실패 시 빈 리스트."""
    try:
        r = requests.get(FORECAST_URL, params={
            "latitude": lat, "longitude": lon, "hourly": _VARS,
            "past_days": past_days, "forecast_days": forecast_days, "timezone": timezone,
        }, timeout=timeout)
        r.raise_for_status()
        h = r.json().get("hourly") or {}
        times = h.get("time") or []

        def col(k):
            return h.get(k) or []

        temp, prec, code = col("temperature_2m"), col("precipitation"), col("weather_code")
        rn, sn = col("rain"), col("snowfall")
        hum, wind, cloud = col("relative_humidity_2m"), col("wind_speed_10m"), col("cloud_cover")
        out: list[WeatherObs] = []
        for i, t in enumerate(times):
            g = lambda arr: arr[i] if i < len(arr) else None  # noqa: E731
            out.append(WeatherObs(
                timestamp=datetime.fromisoformat(t),
                temperature=_num(g(temp)),
                precipitation=_num(g(prec)),
                rain=_num(g(rn)),
                snowfall=_num(g(sn)),
                weather_code=_code(g(code)),
                humidity=_num(g(hum)),
                wind_speed=_num(g(wind)),
                cloud_cover=_num(g(cloud)),
            ))
        return out
    except Exception as e:  # noqa: BLE001
        print(f"[weather] fetch_recent_hourly 실패 ({lat},{lon}): {e}")
        return []


# WMO weather code → 한국어 (주요 코드)
_WMO = {
    0: "맑음", 1: "대체로 맑음", 2: "부분 흐림", 3: "흐림",
    45: "안개", 48: "착빙 안개",
    51: "약한 이슬비", 53: "이슬비", 55: "강한 이슬비",
    56: "약한 어는비", 57: "어는비",
    61: "약한 비", 63: "비", 65: "강한 비",
    66: "약한 어는비", 67: "강한 어는비",
    71: "약한 눈", 73: "눈", 75: "강한 눈", 77: "싸락눈",
    80: "약한 소나기", 81: "소나기", 82: "강한 소나기",
    85: "약한 소낙눈", 86: "소낙눈",
    95: "뇌우", 96: "우박 동반 뇌우", 99: "강한 우박 뇌우",
}


def weather_desc(code: int | None) -> str:
    if code is None:
        return "-"
    return _WMO.get(int(code), f"코드 {code}")


if __name__ == "__main__":
    obs = fetch_current(35.6917, 139.6996, "Asia/Tokyo")
    print("도쿄 신주쿠 현재:", obs, "—", weather_desc(obs.weather_code) if obs else "")
