import { useEffect, useRef, useState } from "react";
import { renderGoogleButton } from "@/lib/google";
import { useAuth } from "@/context/AuthContext";

/**
 * 로그인 "정문" — 좌측 브랜드 쇼케이스 + 탐지 씬 애니메이션, 우측 Google 로그인 패널.
 * 기능: GIS 공식 버튼(다크 테마)으로 id_token → AuthProvider.login. (Claude Design)
 */

type Flow = { cls: "in" | "out" | "veh"; top: string; dur: number; delay: number };
const LOGIN_FLOWS: Flow[] = [
  { cls: "in", top: "26%", dur: 7.5, delay: 0 },
  { cls: "in", top: "26%", dur: 7.5, delay: 2.6 },
  { cls: "in", top: "26%", dur: 7.5, delay: 5.1 },
  { cls: "in", top: "44%", dur: 9, delay: 1.2 },
  { cls: "in", top: "44%", dur: 9, delay: 5.4 },
  { cls: "out", top: "58%", dur: 8.2, delay: 0.6 },
  { cls: "out", top: "58%", dur: 8.2, delay: 3.4 },
  { cls: "out", top: "58%", dur: 8.2, delay: 6.2 },
  { cls: "veh", top: "76%", dur: 4.8, delay: 0.9 },
  { cls: "veh", top: "76%", dur: 4.8, delay: 3.2 },
];

export default function Login() {
  const { login } = useAuth();
  const btnRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const el = btnRef.current;
    if (!el) return;
    let lastW = -1;
    let raf = 0;

    const onCredential = async (credential: string) => {
      try {
        await login(credential);
      } catch (e) {
        if (active) setError((e as Error).message);
      }
    };

    // GIS 버튼은 고정 px 폭(200~400)만 지원 → 컨테이너 폭에 맞춰 clamp해 렌더.
    // (고정 344px이면 패널이 좁아질 때 카드 밖으로 삐져나옴.) 폭이 실제 바뀔 때만 재렌더.
    const render = () => {
      if (!active || !el) return;
      const w = Math.round(Math.max(200, Math.min(400, el.clientWidth || 344)));
      if (w === lastW) return;
      lastW = w;
      el.innerHTML = ""; // 재렌더 시 중복 버튼 방지
      renderGoogleButton(el, onCredential, { theme: "filled_black", shape: "rectangular", width: w })
        .catch((e) => active && setError((e as Error).message));
    };

    const onResize = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(render);
    };

    render();
    window.addEventListener("resize", onResize);
    return () => {
      active = false;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
    };
  }, [login]);

  return (
    <div className="login scan-bg">
      <div className="login-grid">
        {/* ── 좌: 브랜드 + 탐지 씬 ── */}
        <div className="login-brand">
          <div className="login-mark">
            <span className="mark"><i /></span>
            <span className="login-word">Fluxite</span>
          </div>
          <p className="login-tag">
            교차로의 사람과 차량 흐름을 탐지선 하나로 셉니다.
            <br />군중 유동 분석 · 부지 단위 운영 콘솔
          </p>
          <div className="login-sub">CROWD · TRAFFIC FLOW ANALYTICS</div>

          <div className="login-scene viewport bracketed">
            <span className="bracket tl" /><span className="bracket tr" />
            <span className="bracket bl" /><span className="bracket br" />
            <span className="vp-label">CAM 01 · LIVE</span>
            <span className="vp-fps">fps 12.4</span>
            <span className="lane" style={{ top: "26%" }} />
            <span className="lane" style={{ top: "44%" }} />
            <span className="lane" style={{ top: "58%" }} />
            <span className="lane" style={{ top: "76%" }} />
            {LOGIN_FLOWS.map((f, i) => (
              <span
                key={i}
                className={`fx-dot ${f.cls}`}
                style={{ top: f.top, animationDuration: `${f.dur}s`, animationDelay: `${-f.delay}s` }}
              />
            ))}
            <span className="det-line" />
            <span className="det-line-label">near</span>
            <span className="login-count num">COUNT 1,027 · 24H</span>
          </div>

          <div className="login-meta">
            <span className="live on"><i />PIPELINE · LIVE</span>
            <span className="metaline">유입 2,310 · 유출 2,280 · 차량 OD 312</span>
          </div>
        </div>

        {/* ── 우: 로그인 패널 ── */}
        <div className="card login-panel">
          <div className="metaline" style={{ letterSpacing: ".2em", marginBottom: 10 }}>
            OPERATOR ACCESS
          </div>
          <h2 className="login-panel-title">내부 운영 콘솔 로그인</h2>
          <p className="sec" style={{ fontSize: 13.5, margin: "8px 0 22px", lineHeight: 1.65 }}>
            Google 계정으로 로그인하세요. 외부 가입은 없습니다.
          </p>
          <div ref={btnRef} style={{ display: "flex", justifyContent: "center", minHeight: 44 }} />
          {error && (
            <p className="metaline" style={{ color: "var(--critical)", marginTop: 12, wordBreak: "break-word" }}>
              {error}
            </p>
          )}
          <div className="divider" style={{ margin: "20px 0 14px" }} />
          <p className="metaline" style={{ lineHeight: 1.7 }}>
            .env 에 지정된 마스터·관리자 외의 계정은 권한 없는 뷰어로 시작하며, 마스터가 접근 사이트를 배정합니다.
          </p>
        </div>
      </div>
    </div>
  );
}
